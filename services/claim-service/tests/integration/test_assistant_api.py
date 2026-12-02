"""TS-CLM-015 — Assistant API (BR-CLM-018, BR-CLM-023 … BR-CLM-025)."""

from pathlib import Path

import pytest
from sqlalchemy.exc import OperationalError

from claim_service.rag.ingest import ingest_directory
from insurance_shared.security import Role
from insurance_shared.testing import auth_header, make_token

REPO = Path(__file__).resolve().parents[4]
ASK = "/api/v1/assistant/ask"


@pytest.fixture
def corpus(app):
    ingest_directory(REPO / "knowledge", app.state.knowledge, app.state.embedder)


def ask(client, headers, expected=200, **body):
    response = client.post(ASK, json=body, headers=headers)
    assert response.status_code == expected, response.text
    return response.json()


def test_adjuster_gets_cited_answer(client, adjuster_headers, corpus):
    """AC-CLM-019"""
    answer = ask(client, adjuster_headers, question="Does a claim above ₹50,000 need an FIR?")
    assert answer["supported"] is True and answer["source"] == "rules"
    assert "fir-requirements" in {c["source_id"] for c in answer["citations"]}
    assert [c["number"] for c in answer["citations"]] == list(range(1, len(answer["citations"]) + 1))
    assert "[1]" in answer["answer"]
    first = answer["citations"][0]
    assert first["version"] == "2026.1" and first["section"] and len(first["excerpt"]) <= 400


def test_customer_cannot_use_assistant(client, customer_headers, corpus):
    """AC-CLM-020 / BR-CLM-018"""
    assert ask(client, customer_headers, 403, question="Does a claim need an FIR?")["error"]["code"] == "FORBIDDEN"
    assert client.post(ASK, json={"question": "hello there"}).status_code == 401


def test_off_topic_question_is_not_answered(client, adjuster_headers, corpus):
    """AC-CLM-021"""
    answer = ask(client, adjuster_headers, question="What is the capital of France?")
    assert answer["supported"] is False and answer["citations"] == []


def test_admin_scope_documents(client, adjuster_headers, corpus):
    """AC-CLM-022"""
    question = "Who can create adjuster or admin staff accounts?"
    adjuster = ask(client, adjuster_headers, question=question)
    assert "admin-staff-access" not in {c["source_id"] for c in adjuster["citations"]}
    admin = ask(client, auth_header(make_token(Role.ADMIN)), question=question)
    assert "admin-staff-access" in {c["source_id"] for c in admin["citations"]}


def test_claim_context_is_read_only(client, adjuster_headers, corpus, submit, claim_body, bus):
    """AC-CLM-024 / BR-CLM-023, BR-CLM-024"""
    claim = submit(claim_body)
    before = client.get(f"/api/v1/claims/{claim['id']}", headers=adjuster_headers).json()
    events_before = len(bus.published)
    answer = ask(client, adjuster_headers, question="What must I check before approving a claim?",
                 claim_id=claim["id"])
    assert answer["claim_id"] == claim["id"] and answer["supported"]
    assert client.get(f"/api/v1/claims/{claim['id']}", headers=adjuster_headers).json() == before
    assert len(bus.published) == events_before
    missing = ask(client, adjuster_headers, 404, question="What must I check?", claim_id="unknown")
    assert missing["error"]["code"] == "CLAIM_NOT_FOUND"


def test_validation(client, adjuster_headers):
    assert ask(client, adjuster_headers, 422, question="hi")["error"]["code"] == "VALIDATION_ERROR"
    assert ask(client, adjuster_headers, 422, question="valid question", product="BUS")["error"]["code"] \
        == "VALIDATION_ERROR"


def test_empty_index_is_unsupported_not_an_error(client, adjuster_headers):
    assert ask(client, adjuster_headers, question="Does a claim above ₹50,000 need an FIR?")["supported"] is False


def test_index_failure_returns_503(app, client, adjuster_headers, monkeypatch):
    """AC-CLM-026 / BR-CLM-025"""
    def broken(*args, **kwargs):
        raise OperationalError("SELECT", {}, Exception("disk I/O error"))

    monkeypatch.setattr(app.state.knowledge, "search", broken)
    body = ask(client, adjuster_headers, 503, question="Does a claim above ₹50,000 need an FIR?")
    assert body["error"]["code"] == "KNOWLEDGE_INDEX_UNAVAILABLE"
