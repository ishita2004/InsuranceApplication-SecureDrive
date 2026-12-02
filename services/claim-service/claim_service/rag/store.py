"""Knowledge index: source documents, chunks and vectors in a store separate from claim.db (BR-CLM-019/020).

The prototype keeps vectors as JSON in SQLite and ranks by brute-force cosine similarity, which is fine for a few
thousand chunks. Production can swap this class for PostgreSQL + pgvector behind the same methods.
"""

import hashlib
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import JSON, Date, ForeignKey, Integer, String, Text, UniqueConstraint, delete, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from claim_service.rag.chunking import Chunk, KnowledgeScope, ParsedDocument, Product
from claim_service.rag.embeddings import Embedder
from claim_service.rag.passage import RetrievedChunk
from insurance_shared.db import Database, UTCDateTime


class KnowledgeBase(DeclarativeBase):
    pass


class KnowledgeSource(KnowledgeBase):
    __tablename__ = "knowledge_sources"
    __table_args__ = (UniqueConstraint("source_id", "version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    source_id: Mapped[str] = mapped_column(String(80), index=True)
    title: Mapped[str] = mapped_column(String(200))
    version: Mapped[str] = mapped_column(String(40))
    effective_date: Mapped[date] = mapped_column(Date)
    product: Mapped[str] = mapped_column(String(16))
    scope: Mapped[str] = mapped_column(String(16))
    path: Mapped[str] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64))
    content: Mapped[str] = mapped_column(Text)  # original text, kept for citations
    ingested_at: Mapped[datetime] = mapped_column(UTCDateTime)


class KnowledgeChunk(KnowledgeBase):
    __tablename__ = "knowledge_chunks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    source_pk: Mapped[str] = mapped_column(ForeignKey("knowledge_sources.id", ondelete="CASCADE"), index=True)
    ordinal: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(200))
    text: Mapped[str] = mapped_column(Text)
    embedding_model: Mapped[str] = mapped_column(String(64))
    vector: Mapped[dict[str, list[float] | list[int] | int]] = mapped_column(JSON)


@dataclass(frozen=True)
class IngestOutcome:
    source_id: str
    version: str
    status: str  # added | replaced | unchanged
    chunks: int


@dataclass(frozen=True)
class SourceSummary:
    source_id: str
    title: str
    version: str
    effective_date: date
    product: str
    scope: str
    chunks: int


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def encode_vector(vector: list[float]) -> dict[str, list[float] | list[int] | int]:
    """Sparse storage: hashing embeddings are mostly zeros, so only non-zero positions are kept (dense still works)."""
    indices = [i for i, v in enumerate(vector) if v]
    return {"dim": len(vector), "idx": indices, "val": [vector[i] for i in indices]}


def similarity(query: list[float], stored: dict[str, list[float] | list[int] | int]) -> float:
    """Cosine similarity; both vectors are L2-normalised, so it is the dot product over stored non-zeros."""
    if stored["dim"] != len(query):
        return 0.0
    return sum(query[i] * v for i, v in zip(stored["idx"], stored["val"], strict=True))  # type: ignore[arg-type]


def embedding_text(title: str, section: str, text: str) -> str:
    return f"{title}. {section}. {text}"


class KnowledgeIndex:
    def __init__(self, database: Database) -> None:
        self.db = database
        database.create_all(KnowledgeBase.metadata)

    def ingest(self, document: ParsedDocument, chunks: list[Chunk], embedder: Embedder, path: str) -> IngestOutcome:
        meta = document.metadata
        digest = sha256(document.body)
        with self.db.session() as session:
            existing = session.scalars(select(KnowledgeSource).where(
                KnowledgeSource.source_id == meta.source_id, KnowledgeSource.version == meta.version)).first()
            if existing is not None:
                current_model = session.scalars(select(KnowledgeChunk.embedding_model)
                                                .where(KnowledgeChunk.source_pk == existing.id)).first()
                if existing.sha256 == digest and current_model == embedder.model_id:
                    count = len(session.scalars(select(KnowledgeChunk.id)
                                                .where(KnowledgeChunk.source_pk == existing.id)).all())
                    return IngestOutcome(meta.source_id, meta.version, "unchanged", count)
                session.execute(delete(KnowledgeChunk).where(KnowledgeChunk.source_pk == existing.id))
                source, status = existing, "replaced"
            else:
                source = KnowledgeSource(source_id=meta.source_id, version=meta.version)
                session.add(source)
                status = "added"
            source.title, source.effective_date = meta.title, meta.effective_date
            source.product, source.scope = meta.product.value, meta.scope.value
            source.path, source.sha256, source.content = path, digest, document.body
            source.ingested_at = datetime.now(UTC)
            session.flush()
            session.add_all(KnowledgeChunk(
                source_pk=source.id, ordinal=c.ordinal, section=c.section, text=c.text,
                embedding_model=embedder.model_id,
                vector=encode_vector(embedder.embed(embedding_text(meta.title, c.section, c.text))),
            ) for c in chunks)
        return IngestOutcome(meta.source_id, meta.version, status, len(chunks))

    def _current_sources(self, session, scopes: Iterable[KnowledgeScope], product: Product | None,
                         today: date) -> dict[str, KnowledgeSource]:
        """BR-CLM-020: per source_id, the newest version already in effect, within the caller's scopes."""
        query = select(KnowledgeSource).where(
            KnowledgeSource.effective_date <= today, KnowledgeSource.scope.in_([s.value for s in scopes]))
        if product is not None and product != Product.ALL:
            query = query.where(KnowledgeSource.product.in_([Product.ALL.value, product.value]))
        current: dict[str, KnowledgeSource] = {}
        for source in session.scalars(query):
            best = current.get(source.source_id)
            if best is None or (source.effective_date, source.ingested_at) > (best.effective_date, best.ingested_at):
                current[source.source_id] = source
        return {s.id: s for s in current.values()}

    def search(self, query_vector: list[float], *, embedding_model: str, scopes: Iterable[KnowledgeScope],
               product: Product | None, today: date, top_k: int) -> list[RetrievedChunk]:
        with self.db.session() as session:
            sources = self._current_sources(session, scopes, product, today)
            if not sources:
                return []
            rows = session.scalars(select(KnowledgeChunk).where(
                KnowledgeChunk.source_pk.in_(list(sources)), KnowledgeChunk.embedding_model == embedding_model))
            scored = []
            for chunk in rows:
                source = sources[chunk.source_pk]
                scored.append(RetrievedChunk(
                    chunk_id=chunk.id, source_id=source.source_id, title=source.title, section=chunk.section,
                    version=source.version, effective_date=source.effective_date, text=chunk.text,
                    score=round(similarity(query_vector, chunk.vector), 4),
                ))
        scored.sort(key=lambda c: (-c.score, c.source_id, c.chunk_id))
        return scored[:top_k]

    def sources(self) -> list[SourceSummary]:
        with self.db.session() as session:
            result = []
            for source in session.scalars(select(KnowledgeSource).order_by(KnowledgeSource.source_id,
                                                                           KnowledgeSource.effective_date)):
                count = len(session.scalars(select(KnowledgeChunk.id)
                                            .where(KnowledgeChunk.source_pk == source.id)).all())
                result.append(SourceSummary(source.source_id, source.title, source.version, source.effective_date,
                                            source.product, source.scope, count))
            return result
