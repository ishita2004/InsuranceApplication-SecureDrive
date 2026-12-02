import uuid

import pytest
from fastapi.testclient import TestClient

from insurance_shared.events import InMemoryEventBus
from insurance_shared.security import Role
from insurance_shared.testing import auth_header, make_token
from policy_service.config import Settings
from policy_service.main import create_app


@pytest.fixture
def bus() -> InMemoryEventBus:
    return InMemoryEventBus()


@pytest.fixture
def app(bus):
    return create_app(Settings(environment="test", database_url="sqlite:///:memory:"), bus)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def customer_id() -> str:
    return str(uuid.uuid4())


@pytest.fixture
def customer_headers(customer_id) -> dict[str, str]:
    return auth_header(make_token(Role.CUSTOMER, subject=customer_id))


@pytest.fixture
def other_customer_headers() -> dict[str, str]:
    return auth_header(make_token(Role.CUSTOMER))


@pytest.fixture
def adjuster_headers() -> dict[str, str]:
    return auth_header(make_token(Role.ADJUSTER))


@pytest.fixture
def admin_headers() -> dict[str, str]:
    return auth_header(make_token(Role.ADMIN))


@pytest.fixture
def purchase_body() -> dict:
    return {
        "vehicle": {"registration_number": "mh 12 ab 1234", "make": "Maruti", "model": "Swift",
                    "year": 2024, "vehicle_type": "CAR"},
        "coverage_type": "COMPREHENSIVE",
        "sum_insured": "600000",
    }
