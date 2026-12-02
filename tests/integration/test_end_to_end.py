"""Cross-service flows with all six real services.

One InMemoryEventBus stands in for RabbitMQ; claim→policy and document→claim calls go through the real REST
adapters (TestClient is an httpx.Client), so JWT forwarding, ownership and error mapping are exercised end to end.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from claim_service.clients import PolicyServiceClient
from claim_service.config import Settings as ClaimSettings
from claim_service.main import create_app as create_claim_app
from customer_service.config import Settings as CustomerSettings
from customer_service.main import create_app as create_customer_app
from document_service.clients import ClaimServiceClient
from document_service.config import Settings as DocumentSettings
from document_service.main import create_app as create_document_app
from fraud_service.config import Settings as FraudSettings
from fraud_service.main import create_app as create_fraud_app
from insurance_shared.events import InMemoryEventBus
from insurance_shared.testing import auth_header, make_pdf
from notification_service.config import Settings as NotificationSettings
from notification_service.main import create_app as create_notification_app
from policy_service.config import Settings as PolicySettings
from policy_service.main import create_app as create_policy_app

pytestmark = pytest.mark.integration
MEMORY_DB = "sqlite:///:memory:"
EVENT_CONTRACT = json.loads(
    (Path(__file__).resolve().parents[1] / "api-contract" / "contracts" / "events.json").read_text(encoding="utf-8")
)


class Platform:
    def __init__(self, tmp_path: Path) -> None:
        self.bus = InMemoryEventBus()
        self.customer = TestClient(create_customer_app(CustomerSettings(
            database_url=MEMORY_DB, bootstrap_admin_email="admin@insurer.test",
            bootstrap_admin_password="AdminPass123"), self.bus))
        self.policy = TestClient(create_policy_app(PolicySettings(database_url=MEMORY_DB), self.bus))
        self.claim = TestClient(create_claim_app(
            ClaimSettings(database_url=MEMORY_DB), self.bus,
            policy_client=PolicyServiceClient("http://testserver", http=self.policy)))
        self.document = TestClient(create_document_app(
            DocumentSettings(database_url=MEMORY_DB, storage_root=str(tmp_path / "storage")), self.bus,
            claim_client=ClaimServiceClient("http://testserver", http=self.claim)))
        self.fraud = TestClient(create_fraud_app(FraudSettings(database_url=MEMORY_DB), self.bus))
        self.notification = TestClient(create_notification_app(
            NotificationSettings(database_url=MEMORY_DB), self.bus))

    def login(self, email: str, password: str) -> dict[str, str]:
        response = self.customer.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        return auth_header(response.json()["access_token"])

    def register_customer(self, email: str) -> dict[str, str]:
        body = {"email": email, "password": "StrongPass123", "full_name": "Asha Rao", "phone": "+919812345678",
                "date_of_birth": "1990-04-01"}
        assert self.customer.post("/api/v1/auth/register", json=body).status_code == 201
        return self.login(email, "StrongPass123")

    def adjuster(self) -> dict[str, str]:
        admin = self.login("admin@insurer.test", "AdminPass123")
        staff = {"email": "ravi@insurer.test", "password": "AdjusterPass1", "full_name": "Ravi Adjuster",
                 "phone": "9876543210", "role": "ADJUSTER"}
        assert self.customer.post("/api/v1/admin/staff", json=staff, headers=admin).status_code == 201
        return self.login("ravi@insurer.test", "AdjusterPass1")

    def buy_policy(self, headers: dict[str, str], registration: str) -> dict:
        body = {"vehicle": {"registration_number": registration, "make": "Hyundai", "model": "Creta", "year": 2024,
                            "vehicle_type": "CAR"}, "coverage_type": "COMPREHENSIVE", "sum_insured": "600000"}
        response = self.policy.post("/api/v1/policies", json=body, headers=headers)
        assert response.status_code == 201, response.text
        return response.json()

    def submit_claim(self, headers: dict[str, str], policy_id: str, amount: str, **extra) -> TestClient:
        body = {"policy_id": policy_id, "incident_date": datetime.now(UTC).date().isoformat(),
                "incident_location": "Baner Road, Pune", "claimed_amount": amount, "fir_number": "FIR/77/2026",
                "description": "Collided with a tanker at the junction; front end and radiator destroyed."}
        body.update(extra)
        return self.claim.post("/api/v1/claims", json=body, headers=headers)

    def transition(self, headers: dict[str, str], claim_id: str, to_status: str, reason: str | None = None):
        return self.claim.post(f"/api/v1/claims/{claim_id}/transition",
                               json={"to_status": to_status, "reason": reason}, headers=headers)


@pytest.fixture
def platform(tmp_path) -> Platform:
    return Platform(tmp_path)


def test_happy_path_claim_to_settlement(platform):
    """FR-01…FR-14: register → buy → claim → fraud scored → FIR uploaded → approved → closed → notified."""
    customer = platform.register_customer("asha@example.com")
    adjuster = platform.adjuster()
    policy = platform.buy_policy(customer, "MH12AB1234")

    response = platform.submit_claim(customer, policy["id"], "150000", )
    assert response.status_code == 201, response.text
    claim = response.json()
    assert claim["classification"]["category"] == "COLLISION"
    assert claim["fraud"] is None  # BR-CLM-017: never shown to the claimant

    # fraud-service consumed claim.submitted and claim-service consumed fraud.assessed
    assert platform.claim.get(f"/api/v1/claims/{claim['id']}", headers=customer).json()["fraud"] is None
    claim = platform.claim.get(f"/api/v1/claims/{claim['id']}", headers=adjuster).json()
    assert claim["fraud"]["review_required"] is True  # BR-04: ≥ ₹1,00,000
    assert claim["fraud"]["risk_level"] == "MEDIUM" and "VERY_EARLY_CLAIM" in claim["fraud"]["signals"]
    assessment = platform.fraud.get(f"/api/v1/fraud/assessments/{claim['id']}", headers=adjuster).json()
    assert assessment["score"] == claim["fraud"]["score"]

    platform.transition(adjuster, claim["id"], "IN_REVIEW")
    blocked = platform.transition(adjuster, claim["id"], "APPROVED")
    assert blocked.status_code == 422 and blocked.json()["error"]["code"] == "FIR_DOCUMENT_REQUIRED"  # BR-02

    fir = make_pdf(["FIRST INFORMATION REPORT", "FIR No: FIR/77/2026", "Police Station: Baner, Pune"])
    upload = platform.document.post(f"/api/v1/claims/{claim['id']}/documents", data={"doc_type": "FIR"},
                                    files={"file": ("fir.pdf", fir, "application/pdf")}, headers=customer)
    assert upload.status_code == 201 and upload.json()["validation"]["status"] == "VALID"

    assert platform.transition(adjuster, claim["id"], "APPROVED").json()["status"] == "APPROVED"
    assert platform.transition(adjuster, claim["id"], "CLOSED").json()["status"] == "CLOSED"
    history = platform.claim.get(f"/api/v1/claims/{claim['id']}/history", headers=customer).json()
    assert [h["to_status"] for h in history] == ["SUBMITTED", "IN_REVIEW", "APPROVED", "CLOSED"]

    late_upload = platform.document.post(f"/api/v1/claims/{claim['id']}/documents", data={"doc_type": "PHOTO"},
                                         files={"file": ("p.jpg", b"\xff\xd8\xff" + bytes(5000), "image/jpeg")},
                                         headers=customer)
    assert late_upload.json()["error"]["code"] == "CLAIM_CLOSED"

    subjects = {n["subject"] for n in platform.notification.get("/api/v1/notifications", headers=customer).json()}
    number = claim["claim_number"]
    assert {"Welcome to SecureDrive Insurance, Asha Rao", f"Policy {policy['policy_number']} is now active",
            f"Claim {number} received", "Document received for your claim",
            f"Claim {number} is now approved", f"Claim {number} is now closed"} <= subjects
    assert not any("Fraud" in s for s in subjects)  # BR-NOT-003


def test_high_fraud_risk_blocks_approval_and_alerts_staff(platform):
    """BR-04 / BR-CLM-012 / BR-NOT-003"""
    customer = platform.register_customer("vikram@example.com")
    adjuster = platform.adjuster()
    policy = platform.buy_policy(customer, "KA01MN4321")

    claim = platform.submit_claim(customer, policy["id"], "500000").json()
    claim = platform.claim.get(f"/api/v1/claims/{claim['id']}", headers=adjuster).json()
    assert claim["fraud"]["risk_level"] == "HIGH"

    fir = make_pdf(["FIRST INFORMATION REPORT", "FIR/77/2026"])
    platform.document.post(f"/api/v1/claims/{claim['id']}/documents", data={"doc_type": "FIR"},
                           files={"file": ("fir.pdf", fir, "application/pdf")}, headers=customer)
    platform.transition(adjuster, claim["id"], "IN_REVIEW")
    blocked = platform.transition(adjuster, claim["id"], "APPROVED")
    assert blocked.status_code == 422 and blocked.json()["error"]["code"] == "FRAUD_RISK_HIGH"
    assert platform.transition(adjuster, claim["id"], "REJECTED", "SIU investigation").status_code == 200

    alerts = platform.notification.get("/api/v1/notifications", headers=adjuster).json()
    assert [a["channel"] for a in alerts if a["recipient_id"] == "fraud-team"] == ["STAFF_ALERT"]


def test_claims_require_active_policy_across_services(platform):
    """BR-01 / BR-03 enforced through the real policy-service."""
    customer = platform.register_customer("meera@example.com")
    policy = platform.buy_policy(customer, "DL3CAB4321")
    cancel = platform.policy.post(f"/api/v1/policies/{policy['id']}/cancel", json={"reason": "Sold vehicle"},
                                  headers=customer)
    assert cancel.status_code == 200

    response = platform.submit_claim(customer, policy["id"], "20000")
    assert response.status_code == 422 and response.json()["error"]["code"] == "POLICY_NOT_ACTIVE"
    renew = platform.policy.post(f"/api/v1/policies/{policy['id']}/renew", headers=customer)
    assert renew.json()["error"]["code"] == "POLICY_CANCELLED_NOT_RENEWABLE"

    other = platform.register_customer("intruder@example.com")
    foreign = platform.submit_claim(other, policy["id"], "20000")
    assert foreign.status_code == 404 and foreign.json()["error"]["code"] == "POLICY_NOT_FOUND"


def test_correlation_id_flows_through_http_and_events(platform):
    """skill.md §11: one correlation id across claim-service, fraud-service and the events they emit."""
    customer = platform.register_customer("corr@example.com")
    policy = platform.buy_policy(customer, "TN09XY0001")
    response = platform.claim.post("/api/v1/claims", headers={**customer, "X-Correlation-ID": "e2e-corr-42"}, json={
        "policy_id": policy["id"], "incident_date": datetime.now(UTC).date().isoformat(),
        "incident_location": "Chennai", "claimed_amount": "20000",
        "description": "Scraped the left door against a pillar in the parking garage."})
    assert response.headers["X-Correlation-ID"] == "e2e-corr-42"
    for event_type in ("claim.submitted", "fraud.assessed"):
        assert platform.bus.of_type(event_type)[-1].correlation_id == "e2e-corr-42"


def test_published_events_match_event_contract(platform):
    """AR-07: every event emitted in a full flow carries the envelope and the contracted payload keys."""
    test_happy_path_claim_to_settlement(platform)
    seen = {e.event_type for e in platform.bus.published}
    assert {"customer.registered", "policy.purchased", "claim.submitted", "fraud.assessed", "document.uploaded",
            "claim.status_changed"} <= seen
    for event in platform.bus.published:
        contract = EVENT_CONTRACT[event.event_type]
        assert event.version == contract["version"]
        missing = set(contract["required_payload"]) - set(event.payload)
        assert not missing, f"{event.event_type} missing {missing}"
        assert event.producer == contract["producer"]
