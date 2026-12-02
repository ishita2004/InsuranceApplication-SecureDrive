"""Operator-run ingestion of approved knowledge documents (BR-CLM-019).

    # from a local folder
    python -m claim_service.rag.ingest knowledge/ --database-url sqlite:///./data/local/knowledge.db
    # from the Azure Blob container holding approved sources (KNOWLEDGE_CONTAINER, default "knowledge")
    python -m claim_service.rag.ingest --from-blob --database-url sqlite:///./data/local/knowledge.db
    # publish a local folder of approved documents to that container (then ingest --from-blob)
    python -m claim_service.rag.ingest --publish knowledge/

Only `.md` / `.txt` files with `approved: true` front matter are indexed; everything else is reported as skipped.
Re-running is idempotent: unchanged documents are left alone, edited ones are re-chunked and re-embedded.
The knowledge container must hold approved sources only — customer uploads live in a different container.
"""

import argparse
import logging
import os
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from claim_service.rag.blob_source import BlobKnowledgeSource, KnowledgeFile, build_knowledge_source
from claim_service.rag.chunking import InvalidKnowledgeDocument, chunk_document, parse_document
from claim_service.rag.embeddings import Embedder, HashingEmbedder
from claim_service.rag.store import IngestOutcome, KnowledgeIndex
from insurance_shared.db import Database

logger = logging.getLogger(__name__)

SUPPORTED_SUFFIXES = {".md", ".txt"}
MAX_FILE_BYTES = 2 * 1024 * 1024


@dataclass
class IngestReport:
    outcomes: list[IngestOutcome] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)

    @property
    def chunks(self) -> int:
        return sum(o.chunks for o in self.outcomes)


def local_files(directory: Path) -> Iterator[KnowledgeFile]:
    if not directory.is_dir():
        raise FileNotFoundError(f"knowledge directory not found: {directory}")
    for path in sorted(directory.rglob("*")):
        if path.is_file() and not path.is_symlink():
            yield KnowledgeFile(path.relative_to(directory).as_posix(), path.stat().st_size, path.read_bytes)


def ingest_files(files: Iterable[KnowledgeFile], index: KnowledgeIndex, embedder: Embedder,
                 location: str = "") -> IngestReport:
    """Parses, chunks, embeds and indexes each approved file. `location` prefixes the stored path (e.g. blob://…)."""
    report = IngestReport()
    for file in files:
        suffix = Path(file.name).suffix.lower()
        if suffix not in SUPPORTED_SUFFIXES:
            report.skipped.append((file.name, f"unsupported file type {suffix or '(none)'}"))
            continue
        if file.size > MAX_FILE_BYTES:
            report.skipped.append((file.name, "file larger than 2 MB"))
            continue
        try:
            document = parse_document(file.read().decode("utf-8"))
        except (InvalidKnowledgeDocument, UnicodeDecodeError) as exc:
            report.skipped.append((file.name, str(exc)))
            continue
        chunks = chunk_document(document)
        if not chunks:
            report.skipped.append((file.name, "no indexable text"))
            continue
        outcome = index.ingest(document, chunks, embedder, f"{location}{file.name}")
        report.outcomes.append(outcome)
        logger.info("knowledge.ingested", extra={"source_id": outcome.source_id, "version": outcome.version,
                                                 "status": outcome.status, "chunks": outcome.chunks})
    return report


def approved_files(files: Iterable[KnowledgeFile]) -> tuple[list[KnowledgeFile], list[tuple[str, str]]]:
    """Only documents that would be indexed are published: supported type, size limit, approved front matter."""
    approved: list[KnowledgeFile] = []
    rejected: list[tuple[str, str]] = []
    for file in files:
        if Path(file.name).suffix.lower() not in SUPPORTED_SUFFIXES or file.size > MAX_FILE_BYTES:
            rejected.append((file.name, "unsupported type or larger than 2 MB"))
            continue
        try:
            parse_document(file.read().decode("utf-8"))
        except (InvalidKnowledgeDocument, UnicodeDecodeError) as exc:
            rejected.append((file.name, str(exc)))
            continue
        approved.append(file)
    return approved, rejected


def ingest_directory(directory: Path, index: KnowledgeIndex, embedder: Embedder) -> IngestReport:
    return ingest_files(local_files(directory), index, embedder)


def ingest_blob(source: BlobKnowledgeSource, index: KnowledgeIndex, embedder: Embedder) -> IngestReport:
    return ingest_files(source.files(), index, embedder, location=f"blob://{source.container_name}/")


def _print_report(report: IngestReport) -> None:
    for o in report.outcomes:
        print(f"{o.status:<10} {o.source_id} v{o.version} ({o.chunks} chunks)")
    for name, reason in report.skipped:
        print(f"{'skipped':<10} {name}: {reason}")
    print(f"{len(report.outcomes)} documents, {report.chunks} chunks, {len(report.skipped)} skipped")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest approved knowledge documents for the adjuster copilot.")
    parser.add_argument("directory", type=Path, nargs="?", help="local folder of approved documents")
    parser.add_argument("--from-blob", action="store_true", help="read from the Azure Blob knowledge container")
    parser.add_argument("--publish", type=Path, metavar="FOLDER",
                        help="upload a local folder's .md/.txt files to the knowledge container and exit")
    parser.add_argument("--database-url", default=os.environ.get("KNOWLEDGE_DATABASE_URL",
                                                                 "sqlite:///./data/knowledge.db"))
    args = parser.parse_args(argv)
    if sum(bool(x) for x in (args.directory, args.from_blob, args.publish)) != 1:
        parser.error("give exactly one of: DIRECTORY, --from-blob, --publish FOLDER")

    if args.publish:
        try:
            approved, rejected = approved_files(local_files(args.publish))
        except FileNotFoundError as exc:
            print(exc, file=sys.stderr)
            return 2
        for name, status in build_knowledge_source(os.environ).publish(approved, SUPPORTED_SUFFIXES):
            print(f"{status:<10} {name}")
        for name, reason in rejected:
            print(f"{'not sent':<10} {name}: {reason}")
        return 0

    index = KnowledgeIndex(Database(args.database_url))
    try:
        if args.from_blob:
            report = ingest_blob(build_knowledge_source(os.environ), index, HashingEmbedder())
        else:
            report = ingest_directory(args.directory, index, HashingEmbedder())
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 2
    finally:
        index.db.engine.dispose()
    _print_report(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
