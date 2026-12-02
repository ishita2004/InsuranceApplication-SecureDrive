import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from claim_service import application
from claim_service.config import Settings
from claim_service.domain.submission import PolicySnapshot
from claim_service.main import create_app
from insurance_shared.errors import UpstreamServiceError
from insurance_shared.events import Event, InMemoryEventBus
from insurance_shared.security import Role
from insurance_shared.testing import auth_header, make_token


class FakePolicyGateway:
    """Stands in for policy-service (AR-05 adapter) — tests never hit the network."""

    def __init__(self) -> None:
        self.policies: dict[str, PolicySnapshot] = {}
        self.down = False

    def add(self, customer_id: str, status: str = "ACTIVE", sum_insured: str = "600000",
            start_offset_days: int = -100) -> str:
        policy_id = str(uuid.uuid4())
        start = application.today() + timedelta(days=start_offset_days)
        self.policies[policy_id] = PolicySnapshot(
            policy_id=policy_id, policy_number="POL-2026-TEST0001", customer_id=customer_id, status=status,
            sum_insured=Decimal(sum_insured), start_date=start, end_date=start + timedelta(days=364),
        )
        return policy_id

    def get_policy(self, policy_id: str, token: str) -> PolicySnapshot | None:
        if self.down:
            raise UpstreamServiceError("Dependent service unavailable")
        return self.policies.get(policy_id)


@pytest.fixture
def policies() -> FakePolicyGateway:
    return FakePolicyGateway()


@pytest.fixture
def bus() -> InMemoryEventBus:
    return InMemoryEventBus()


@pytest.fixture
def settings() -> Settings:
    return Settings(environment="test", database_url="sqlite:///:memory:")


@pytest.fixture
def app(settings, bus, policies):
    return create_app(settings, bus, policy_client=policies)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def customer_id() -> str:
    return str(uuid.uuid4())


@pytest.fixture
def customer_headers(customer_id):
    return auth_header(make_token(Role.CUSTOMER, subject=customer_id))


@pytest.fixture
def adjuster_headers():
    return auth_header(make_token(Role.ADJUSTER))


@pytest.fixture
def policy_id(policies, customer_id) -> str:
    return policies.add(customer_id)


@pytest.fixture
def claim_body(policy_id) -> dict:
    return {
        "policy_id": policy_id,
        "incident_date": (application.today() - timedelta(days=2)).isoformat(),
        "incident_location": "FC Road, Pune",
        "description": "My car was rear-ended by a truck at a signal, bumper and boot are badly dented.",
        "claimed_amount": "30000.00",
    }


@pytest.fixture
def submit(client, customer_headers):
    def _submit(body: dict, expected: int = 201) -> dict:
        response = client.post("/api/v1/claims", json=body, headers=customer_headers)
        assert response.status_code == expected, response.text
        return response.json()

    return _submit


@pytest.fixture
def publish(bus):
    def _publish(event_type: str, payload: dict, event_id: str | None = None) -> Event:
        event = Event(event_type=event_type, payload=payload, producer="test", event_id=event_id or str(uuid.uuid4()))
        bus.publish(event)
        return event

    return _publish
