import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from fraud_service.config import Settings
from fraud_service.main import create_app
from insurance_shared.events import Event, InMemoryEventBus
from insurance_shared.security import Role
from insurance_shared.testing import auth_header, make_token


@pytest.fixture
def bus() -> InMemoryEventBus:
    return InMemoryEventBus()


@pytest.fixture
def client(bus):
    with TestClient(create_app(Settings(environment="test", database_url="sqlite:///:memory:"), bus)) as test_client:
        yield test_client


@pytest.fixture
def adjuster_headers():
    return auth_header(make_token(Role.ADJUSTER))


@pytest.fixture
def claim_payload():
    def _payload(policy_age_days: int = 200, report_delay_days: int = 1, amount: str = "30000.00",
                 sum_insured: str = "600000.00", category: str = "COLLISION", fir: str | None = None,
                 prior: int = 0, description: str = "Rear-ended at a signal, bumper damaged.") -> dict:
        reported = datetime.now(UTC)
        incident = reported.date() - timedelta(days=report_delay_days)
        return {
            "claim_id": str(uuid.uuid4()), "claim_number": "CLM-2026-TEST", "customer_id": str(uuid.uuid4()),
            "policy_id": str(uuid.uuid4()), "claimed_amount": amount, "sum_insured": sum_insured,
            "policy_start_date": (incident - timedelta(days=policy_age_days)).isoformat(),
            "incident_date": incident.isoformat(), "reported_at": reported.isoformat(), "description": description,
            "category": category, "severity": "MEDIUM", "fir_number": fir, "prior_claims_count": prior,
            "fraud_review_required": False,
        }

    return _payload


@pytest.fixture
def submit_event(bus):
    def _submit(payload: dict, event_id: str | None = None) -> None:
        bus.publish(Event(event_type="claim.submitted", payload=payload, producer="claim-service",
                          event_id=event_id or str(uuid.uuid4())))

    return _submit
