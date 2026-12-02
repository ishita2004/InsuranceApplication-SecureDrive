"""Latency budgets from skill.md §3 (in-process, SQLite): CRUD p95 < 200 ms, AI rules engines p95 < 50 ms.

These catch algorithmic regressions (e.g. an N+1 query or a catastrophic regex) in CI. Real load testing against
the docker-compose stack uses locustfile.py in this folder.
"""

import statistics
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import eval_harness as h
import pytest
from fastapi.testclient import TestClient

from claim_service.ai.claim_classification import ClaimClassificationAgent, ClassificationInput
from claim_service.config import Settings as ClaimSettings
from claim_service.domain.submission import PolicySnapshot
from claim_service.main import create_app as create_claim_app
from document_service.ai.document_validation import DocumentValidationAgent
from fraud_service.ai.fraud_detection import FraudDetectionAgent
from insurance_shared.events import InMemoryEventBus
from insurance_shared.security import Role
from insurance_shared.testing import auth_header, make_token
from policy_service.config import Settings as PolicySettings
from policy_service.main import create_app as create_policy_app

pytestmark = pytest.mark.performance
CRUD_P95_MS = 200.0
AGENT_P95_MS = 50.0
ITERATIONS = 60


def p95(fn: Callable[[], object], iterations: int = ITERATIONS) -> float:
    fn()  # warm-up
    samples = []
    for _ in range(iterations):
        started = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - started) * 1000)
    return statistics.quantiles(samples, n=20)[18]


def test_ai_agents_meet_latency_budget():
    classifier, fraud, validator = ClaimClassificationAgent(), FraudDetectionAgent(), DocumentValidationAgent()
    long_text = "Rear-ended at the signal by a speeding truck. " * 40  # ~2 KB, the max description size
    assert p95(lambda: classifier.classify(ClassificationInput(description=long_text, claimed_amount=Decimal(1))))\
        < AGENT_P95_MS
    fraud_case = h.fraud_input(h.load_dataset("fraud_detection")["cases"][6]["input"])
    assert p95(lambda: fraud.assess(fraud_case)) < AGENT_P95_MS
    dataset = h.load_dataset("document_validation")
    doc_case = h.document_input(dataset["cases"][0]["input"], dataset["reference_date"])
    assert p95(lambda: validator.validate(doc_case)) < AGENT_P95_MS


class _Policies:
    def __init__(self, customer_id: str) -> None:
        today = datetime.now(UTC).date()
        self.snapshot = PolicySnapshot("p-1", "POL-1", customer_id, "ACTIVE", Decimal("600000"),
                                       today - timedelta(days=100), today + timedelta(days=265))

    def get_policy(self, policy_id: str, token: str) -> PolicySnapshot:
        return self.snapshot


def test_claim_endpoints_meet_latency_budget():
    customer_id = str(uuid.uuid4())
    headers = auth_header(make_token(Role.CUSTOMER, subject=customer_id))
    client = TestClient(create_claim_app(ClaimSettings(database_url="sqlite:///:memory:"), InMemoryEventBus(),
                                         policy_client=_Policies(customer_id)))
    body = {"policy_id": "p-1", "incident_date": datetime.now(UTC).date().isoformat(), "incident_location": "Pune",
            "description": "Rear-ended at a signal, bumper and boot damaged.", "claimed_amount": "30000"}
    claim_id = client.post("/api/v1/claims", json=body, headers=headers).json()["id"]

    assert p95(lambda: client.post("/api/v1/claims", json=body, headers=headers)) < CRUD_P95_MS
    assert p95(lambda: client.get(f"/api/v1/claims/{claim_id}", headers=headers)) < CRUD_P95_MS
    assert p95(lambda: client.get("/api/v1/claims", headers=headers)) < CRUD_P95_MS


def test_policy_quote_and_health_meet_latency_budget():
    client = TestClient(create_policy_app(PolicySettings(database_url="sqlite:///:memory:"), InMemoryEventBus()))
    headers = auth_header(make_token(Role.CUSTOMER))
    body = {"vehicle": {"registration_number": "MH12AB1234", "make": "Maruti", "model": "Swift", "year": 2022,
                        "vehicle_type": "CAR"}, "coverage_type": "COMPREHENSIVE", "sum_insured": "600000"}
    assert p95(lambda: client.post("/api/v1/policies/quote", json=body, headers=headers)) < CRUD_P95_MS
    assert p95(lambda: client.get("/health")) < 50.0
