"""TS-CLM-011 … TS-CLM-013 — parsing, chunking, ingestion and filtered retrieval (BR-CLM-019 … BR-CLM-021)."""

from datetime import date
from pathlib import Path

import pytest

from claim_service.rag.chunking import (
    MAX_CHUNK_CHARS,
    InvalidKnowledgeDocument,
    KnowledgeScope,
    Product,
    chunk_document,
    parse_document,
)
from claim_service.rag.embeddings import HashingEmbedder, cosine, tokens
from claim_service.rag.ingest import ingest_directory, main
from claim_service.rag.retriever import Retriever
from claim_service.rag.store import KnowledgeIndex
from insurance_shared.db import Database
from insurance_shared.security import Role

REPO = Path(__file__).resolve().parents[4]
TODAY = date(2026, 12, 2)


def doc(source_id="fir-guide", version="1", effective="2026-01-01", product="ALL", scope="STAFF", approved="true",
        body=None) -> str:
    body = body or (
        "# Title\n\n## When an FIR is mandatory\nAn FIR is mandatory for any claim above ₹50,000. "
        "The FIR number must be given at submission.\n\n## Photographs\nAsk for photos of the damaged parts and "
        "the registration plate so the estimate can be compared with the damage.\n"
    )
    return (f"---\nsource_id: {source_id}\ntitle: FIR Guide\nversion: {version}\neffective_date: {effective}\n"
            f"product: {product}\nscope: {scope}\napproved: {approved}\n---\n{body}")


@pytest.fixture
def index():
    knowledge = KnowledgeIndex(Database("sqlite:///:memory:"))
    yield knowledge
    knowledge.db.engine.dispose()


@pytest.fixture
def embedder() -> HashingEmbedder:
    return HashingEmbedder()


def ingest_text(index, embedder, text, path="doc.md"):
    parsed = parse_document(text)
    return index.ingest(parsed, chunk_document(parsed), embedder, path)


# ---- parsing and chunking (TS-CLM-011) ----

def test_parse_reads_front_matter():
    parsed = parse_document(doc(product="two_wheeler", scope="admin"))
    meta = parsed.metadata
    assert (meta.source_id, meta.version, meta.effective_date) == ("fir-guide", "1", date(2026, 1, 1))
    assert meta.product == Product.TWO_WHEELER and meta.scope == KnowledgeScope.ADMIN


@pytest.mark.parametrize(("text", "reason"), [
    ("no front matter at all", "missing front matter"),
    (doc(approved="false"), "not approved"),
    (doc(scope="PUBLIC"), "invalid front-matter value"),
    (doc(effective="yesterday"), "invalid front-matter value"),
    (doc(source_id="Bad Id!"), "source_id"),
    (doc().replace("version: 1\n", ""), "missing front-matter keys: version"),
    (doc(body="tiny"), "no content"),
])
def test_parse_rejects_unapproved_or_malformed(text, reason):
    with pytest.raises(InvalidKnowledgeDocument, match=reason):
        parse_document(text)


def test_chunk_never_crosses_sections():
    chunks = chunk_document(parse_document(doc()))
    assert [c.section for c in chunks] == ["When an FIR is mandatory", "Photographs"]
    assert "photos" not in chunks[0].text and "FIR" not in chunks[1].text
    assert [c.ordinal for c in chunks] == [0, 1]


def test_chunk_splits_long_sections_under_limit():
    sentence = "The adjuster checks the repair estimate against the photographs of the damage. "
    chunks = chunk_document(parse_document(doc(body="## Long\n" + sentence * 40)))
    assert len(chunks) > 1 and all(len(c.text) <= MAX_CHUNK_CHARS for c in chunks)
    assert {c.section for c in chunks} == {"Long"}


def test_tokens_stem_word_forms():
    assert len(set(tokens("approve approved approval"))) == 1
    assert "the" not in tokens("the claim")


def test_embedder_is_deterministic_and_normalised(embedder):
    a, b = embedder.embed("FIR mandatory above 50,000"), embedder.embed("FIR mandatory above 50,000")
    assert a == b and abs(cosine(a, a) - 1.0) < 1e-9
    assert embedder.embed("") == [0.0] * embedder.dimensions


# ---- ingestion (TS-CLM-012) ----

def test_ingest_is_idempotent_and_replaces_changed_content(index, embedder):
    assert ingest_text(index, embedder, doc()).status == "added"
    assert ingest_text(index, embedder, doc()).status == "unchanged"
    changed = doc(body="## Changed\nAn FIR is needed above ₹50,000 and must be uploaded before approval.")
    outcome = ingest_text(index, embedder, changed)
    assert (outcome.status, outcome.chunks) == ("replaced", 1)
    [summary] = index.sources()
    assert summary.chunks == 1


def test_ingest_directory_skips_unapproved_and_unsupported(tmp_path, index, embedder):
    (tmp_path / "ok.md").write_text(doc(), encoding="utf-8")
    (tmp_path / "draft.md").write_text(doc(source_id="draft", approved="false"), encoding="utf-8")
    (tmp_path / "scan.pdf").write_bytes(b"%PDF-1.4")
    report = ingest_directory(tmp_path, index, embedder)
    assert [o.source_id for o in report.outcomes] == ["fir-guide"]
    assert dict(report.skipped) == {"draft.md": "not approved", "scan.pdf": "unsupported file type .pdf"}


def test_ingest_cli(tmp_path, capsys):
    (tmp_path / "ok.md").write_text(doc(), encoding="utf-8")
    url = f"sqlite:///{(tmp_path / 'k.db').as_posix()}"
    assert main([str(tmp_path), "--database-url", url]) == 0
    assert "added      fir-guide v1 (2 chunks)" in capsys.readouterr().out
    assert main([str(tmp_path / "missing"), "--database-url", url]) == 2


def test_ingest_sample_corpus(index, embedder):
    report = ingest_directory(REPO / "knowledge", index, embedder)
    assert len(report.outcomes) >= 6 and report.chunks > 20
    assert report.skipped == [("README.md", "missing front matter")]


# ---- retrieval (TS-CLM-013) ----

def retrieve(index, embedder, question, role=Role.ADJUSTER, product=None, today=TODAY, min_score=0.12):
    return Retriever(index, embedder, min_score=min_score).retrieve(question, role=role, product=product, today=today)


def test_retrieval_finds_relevant_section(index, embedder):
    ingest_text(index, embedder, doc())
    result = retrieve(index, embedder, "Is an FIR mandatory for a claim above 50,000?")
    assert result.supported and result.passages[0].section == "When an FIR is mandatory"


def test_retrieval_below_threshold_is_unsupported(index, embedder):
    ingest_text(index, embedder, doc())
    result = retrieve(index, embedder, "What is the capital of France?")
    assert not result.supported and result.passages == []


def test_retrieval_scope_by_role(index, embedder):
    ingest_text(index, embedder, doc(source_id="admin-guide", scope="ADMIN"))
    question = "Is an FIR mandatory above 50,000?"
    assert retrieve(index, embedder, question, role=Role.ADJUSTER).passages == []
    assert retrieve(index, embedder, question, role=Role.ADMIN).supported
    assert retrieve(index, embedder, question, role=Role.CUSTOMER).passages == []


def test_retrieval_product_filter(index, embedder):
    ingest_text(index, embedder, doc(source_id="bike-guide", product="TWO_WHEELER"))
    question = "Is an FIR mandatory above 50,000?"
    assert retrieve(index, embedder, question, product=Product.CAR).passages == []
    assert retrieve(index, embedder, question, product=Product.TWO_WHEELER).supported
    assert retrieve(index, embedder, question, product=None).supported


def test_retrieval_uses_newest_effective_version(index, embedder):
    ingest_text(index, embedder, doc(version="2026.1", effective="2026-01-01"))
    ingest_text(index, embedder, doc(version="2027.1", effective="2027-01-01"))
    question = "Is an FIR mandatory above 50,000?"
    assert {p.version for p in retrieve(index, embedder, question).passages} == {"2026.1"}
    later = retrieve(index, embedder, question, today=date(2027, 1, 1))
    assert {p.version for p in later.passages} == {"2027.1"}


def test_retrieval_ignores_future_only_documents(index, embedder):
    ingest_text(index, embedder, doc(effective="2030-01-01"))
    assert retrieve(index, embedder, "Is an FIR mandatory above 50,000?").passages == []


def test_retrieval_ignores_vectors_from_another_model(index, embedder):
    ingest_text(index, embedder, doc())
    other = HashingEmbedder(dimensions=4096)
    other.model_id = "some-other-model"
    result = Retriever(index, other).retrieve("FIR mandatory", role=Role.ADJUSTER, product=None, today=TODAY)
    assert result.passages == []
