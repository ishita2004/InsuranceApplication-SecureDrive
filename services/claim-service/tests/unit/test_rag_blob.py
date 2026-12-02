"""TS-CLM-017 — copilot knowledge from Azure Blob Storage (BR-CLM-019)."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from claim_service.rag.blob_source import BlobKnowledgeSource, build_knowledge_source
from claim_service.rag.embeddings import HashingEmbedder
from claim_service.rag.ingest import approved_files, ingest_blob, local_files, main
from claim_service.rag.store import KnowledgeIndex
from insurance_shared.config import ConfigurationError
from insurance_shared.db import Database

REPO = Path(__file__).resolve().parents[4]
AZURITE = ("DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;AccountKey="
           "Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;"
           "BlobEndpoint=http://127.0.0.1:10000/devstoreaccount1;")


class FakeContainer:
    container_name = "knowledge"

    def __init__(self) -> None:
        self.blobs: dict[str, tuple[bytes, str]] = {}

    def list_blobs(self):
        return [SimpleNamespace(name=n, size=len(d)) for n, (d, _) in self.blobs.items()]

    def download_blob(self, name):
        return SimpleNamespace(readall=lambda: self.blobs[name][0])

    def upload_blob(self, name, data, overwrite, content_settings):
        assert overwrite is True
        self.blobs[name] = (data, content_settings.content_type)


@pytest.fixture
def index():
    knowledge = KnowledgeIndex(Database("sqlite:///:memory:"))
    yield knowledge
    knowledge.db.engine.dispose()


def test_publish_only_approved_documents_then_ingest_from_blob(index):
    container = FakeContainer()
    source = BlobKnowledgeSource(container)
    approved, rejected = approved_files(local_files(REPO / "knowledge"))
    source.publish(approved, {".md", ".txt"})
    assert "README.md" not in container.blobs and ("README.md", "missing front matter") in rejected
    assert container.blobs["fir-requirements.md"][1] == "text/markdown; charset=utf-8"

    report = ingest_blob(source, index, HashingEmbedder())
    assert len(report.outcomes) == len(approved) >= 6 and report.skipped == []
    with index.db.session() as session:
        from sqlalchemy import select

        from claim_service.rag.store import KnowledgeSource
        paths = set(session.scalars(select(KnowledgeSource.path)))
    assert "blob://knowledge/fir-requirements.md" in paths
    assert {o.status for o in ingest_blob(source, index, HashingEmbedder()).outcomes} == {"unchanged"}


def test_blob_skips_unsupported_and_unapproved(index):
    container = FakeContainer()
    container.blobs["scan.pdf"] = (b"%PDF-1.4", "application/pdf")
    container.blobs["draft.md"] = (b"---\nsource_id: x\n---\nbody", "text/markdown")
    report = ingest_blob(BlobKnowledgeSource(container), index, HashingEmbedder())
    assert report.outcomes == [] and {n for n, _ in report.skipped} == {"scan.pdf", "draft.md"}


def test_knowledge_source_configuration():
    with pytest.raises(ConfigurationError, match="AZURE_STORAGE"):
        build_knowledge_source({})
    with pytest.raises(ConfigurationError, match="customer-upload"):
        build_knowledge_source({"AZURE_STORAGE_CONNECTION_STRING": AZURITE, "KNOWLEDGE_CONTAINER": "claim-documents"})
    source = build_knowledge_source({"AZURE_STORAGE_CONNECTION_STRING": AZURITE})
    assert source.container_name == "knowledge"
    entra = build_knowledge_source({"AZURE_STORAGE_ACCOUNT_URL": "https://acct.blob.core.windows.net",
                                    "KNOWLEDGE_CONTAINER": "policies"})
    assert entra.container.url.startswith("https://acct.blob.core.windows.net/policies")


def test_cli_requires_exactly_one_source():
    with pytest.raises(SystemExit):
        main([])
    with pytest.raises(SystemExit):
        main(["knowledge", "--from-blob"])
