"""Azure integrations wired through the real services (skill.md §8, §13).

- document-service with STORAGE_BACKEND=azure_blob: upload, download, outage (BR-DOC-012)
- claim-service copilot: knowledge published to and ingested from Blob, answers from GPT on Foundry (azure_openai) and
  Claude on Foundry (foundry), including the grounding guard and fallbacks (BR-CLM-019, BR-CLM-021, BR-CLM-022)

Azure itself is replaced by in-memory / local-HTTP fakes from insurance_shared.testing; the platform code under test
(storage backend, ingestion, LLM clients, SDK wire format) is the production code.
"""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from anthropic import AnthropicFoundry
from azure.core.exceptions import ServiceRequestError
from fastapi.testclient import TestClient
from openai import AzureOpenAI

from claim_service.config import Settings as ClaimSettings
from claim_service.main import create_app as claim_app
from claim_service.models import Claim
from claim_service.rag.blob_source import BlobKnowledgeSource
from claim_service.rag.ingest import approved_files, ingest_blob, local_files
from document_service.clients import ClaimSnapshot
from document_service.config import Settings as DocumentSettings
from document_service.main import create_app as document_app
from document_service.storage import AzureBlobStorage
from insurance_shared.ai import AnthropicLLMClient, AzureOpenAILLMClient
from insurance_shared.events import InMemoryEventBus
from insurance_shared.security import Role
from insurance_shared.testing import FakeBlobContainer, FakeLLMServer, auth_header, make_pdf, make_token

pytestmark = pytest.mark.integration
REPO = Path(__file__).resolve().parents[2]
ASK = "/api/v1/assistant/ask"
STAFF = auth_header(make_token(Role.ADJUSTER))


# ---------------------------------------------------------------- document-service on Blob

class Claims:
    def __init__(self, customer_id: str, claim_id: str) -> None:
        self.claim = ClaimSnapshot(claim_id, customer_id, "SUBMITTED", "FIR/123/2026", Decimal("75000"))

    def get_claim(self, claim_id: str, token: str):
        return self.claim if claim_id == self.claim.claim_id else None


def document_client(container: FakeBlobContainer, customer: str, claim_id: str) -> TestClient:
    settings = DocumentSettings(environment="test", database_url="sqlite:///:memory:", storage_backend="azure_blob",
                                azure_storage_connection_string="UseDevelopmentStorage=true")
    return TestClient(document_app(settings, InMemoryEventBus(), claim_client=Claims(customer, claim_id),
                                   storage=AzureBlobStorage(container)))


def test_documents_round_trip_through_blob():
    container = FakeBlobContainer("claim-documents")
    customer, claim_id = "cust-1", "claim-1"
    headers = auth_header(make_token(Role.CUSTOMER, subject=customer))
    content = make_pdf(["FIRST INFORMATION REPORT", "FIR No: FIR/123/2026", "Police Station: Shivajinagar"])
    with document_client(container, customer, claim_id) as client:
        assert container.created == 1  # container ensured at start-up
        up = client.post(f"/api/v1/claims/{claim_id}/documents", headers=headers, data={"doc_type": "FIR"},
                         files={"file": ("fir copy.pdf", content, "application/pdf")})
        assert up.status_code == 201, up.text
        doc = up.json()
        [(name, (stored, settings))] = container.blobs.items()
        assert name == f"{claim_id}/{doc['id']}.pdf" and stored == content
        assert settings.content_type == "application/pdf" and settings.content_disposition == "attachment"
        down = client.get(f"/api/v1/documents/{doc['id']}/content", headers=headers)
        assert down.status_code == 200 and down.content == content
        assert down.headers["content-disposition"] == 'attachment; filename="fir_copy.pdf"'
        assert down.headers["x-content-type-options"] == "nosniff"
        container.blobs.clear()
        missing = client.get(f"/api/v1/documents/{doc['id']}/content", headers=headers)
        assert missing.status_code == 404 and missing.json()["error"]["code"] == "DOCUMENT_CONTENT_NOT_FOUND"


def test_blob_outage_returns_503_and_records_nothing():
    container = FakeBlobContainer("claim-documents", fail=ServiceRequestError("connection refused"))
    headers = auth_header(make_token(Role.CUSTOMER, subject="cust-2"))
    with document_client(container, "cust-2", "claim-2") as client:
        r = client.post("/api/v1/claims/claim-2/documents", headers=headers, data={"doc_type": "PHOTO"},
                        files={"file": ("x.pdf", make_pdf(["photo"]), "application/pdf")})
        assert r.status_code == 503 and r.json()["error"]["code"] == "STORAGE_UNAVAILABLE"
        assert client.get("/api/v1/claims/claim-2/documents", headers=headers).json() == []


# ---------------------------------------------------------------- copilot: Blob knowledge + Foundry models

@pytest.fixture
def knowledge_container() -> FakeBlobContainer:
    container = FakeBlobContainer("knowledge")
    approved, _ = approved_files(local_files(REPO / "knowledge"))
    BlobKnowledgeSource(container).publish(approved, {".md", ".txt"})
    return container


def copilot_client(llm, knowledge_container: FakeBlobContainer) -> TestClient:
    app = claim_app(ClaimSettings(environment="test", database_url="sqlite:///:memory:"), InMemoryEventBus(), llm=llm)
    report = ingest_blob(BlobKnowledgeSource(knowledge_container), app.state.knowledge, app.state.embedder)
    assert len(report.outcomes) >= 6 and report.skipped == []
    return TestClient(app)


def gpt(server: FakeLLMServer) -> AzureOpenAILLMClient:
    return AzureOpenAILLMClient("gpt-5-nano", AzureOpenAI(azure_endpoint=server.url, api_key="k",
                                                          api_version="2025-04-01-preview", max_retries=0))


def claude(server: FakeLLMServer) -> AnthropicLLMClient:
    return AnthropicLLMClient("claude-opus-5-5", client=AnthropicFoundry(base_url=server.url, api_key="k",
                                                                         max_retries=0), provider="foundry")


@pytest.mark.parametrize("provider", ["azure_openai", "foundry"])
def test_copilot_answers_from_blob_knowledge_with_foundry_models(provider, knowledge_container):
    kind = "azure_openai" if provider == "azure_openai" else "anthropic"
    server = FakeLLMServer(kind, {"supported": True, "answer": "Above ₹50,000 an FIR is mandatory [P1].",
                                  "citations": ["P1"]})
    llm = gpt(server) if provider == "azure_openai" else claude(server)
    try:
        with copilot_client(llm, knowledge_container) as client:
            answer = client.post(ASK, json={"question": "Does a claim above ₹50,000 need an FIR?"}, headers=STAFF)
            off_topic = client.post(ASK, json={"question": "What is the capital of France?"}, headers=STAFF)
    finally:
        server.close()
    body = answer.json()
    assert answer.status_code == 200 and body["source"] == "llm" and body["answer"].endswith("[1].")
    assert [c["source_id"] for c in body["citations"]] == ["fir-requirements"]
    assert off_topic.json()["supported"] is False
    assert len(server.requests) == 1  # BR-CLM-021: the off-topic question never reached the model
    prompt = server.requests[0]["body"]
    sent = prompt["messages"][-1]["content"]
    assert '<passage id="P1"' in sent and "FIR" in sent


@pytest.mark.parametrize(("server_kwargs", "payload"), [
    ({}, {"supported": True, "answer": "Trust me [P9].", "citations": ["P9"]}),  # citation never retrieved
    ({"status": 401}, {}),                                                         # auth failure
    ({"refusal": True}, {}),                                                       # model refusal
    ({"truncated": True}, {"supported": True, "answer": "cut", "citations": []}),  # hit token limit
])
def test_copilot_falls_back_to_cited_quote_when_gpt_misbehaves(server_kwargs, payload, knowledge_container):
    server = FakeLLMServer("azure_openai", payload, **server_kwargs)
    try:
        with copilot_client(gpt(server), knowledge_container) as client:
            r = client.post(ASK, json={"question": "Does a claim above ₹50,000 need an FIR?"}, headers=STAFF)
    finally:
        server.close()
    body = r.json()
    assert r.status_code == 200 and body["source"] == "rules" and body["supported"] is True
    assert body["citations"] and all(c["source_id"] for c in body["citations"])


def test_claim_context_sent_to_model_has_no_severity_or_fraud_data(knowledge_container):
    server = FakeLLMServer("azure_openai", {"supported": True, "answer": "Check the FIR [P1].", "citations": ["P1"]})
    try:
        with copilot_client(gpt(server), knowledge_container) as client:
            with client.app.state.db.session() as session:
                claim = Claim(claim_number="CLM-2026-TEST0001", customer_id="c", policy_id="p",
                              policy_number="POL-1", sum_insured=Decimal("600000"),
                              incident_date=date(2026, 11, 1), incident_location="Pune",
                              description="Secret customer narrative with phone 9876543210", status="IN_REVIEW",
                              claimed_amount=Decimal("300000"), fir_number="FIR/1/2026", category="THEFT",
                              severity="HIGH", classification_confidence=0.9, classification_source="rules",
                              fraud_review_required=True, fraud_score=82, fraud_risk_level="HIGH",
                              fraud_signals=["NEW_POLICY"], has_fir_document=True)
                session.add(claim)
                session.flush()
                claim_id = claim.id
            r = client.post(ASK, json={"question": "What must I check before approving this claim?",
                                       "claim_id": claim_id}, headers=STAFF)
    finally:
        server.close()
    assert r.status_code == 200, r.text
    sent = server.requests[0]["body"]["messages"][-1]["content"]
    assert "claimed_amount_inr: 300000" in sent and "fir_document_uploaded: yes" in sent
    for leaked in ("HIGH", "82", "NEW_POLICY", "9876543210", "Secret customer narrative"):
        assert leaked not in sent.split("<passage")[0], leaked
