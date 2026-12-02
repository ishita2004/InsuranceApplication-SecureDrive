import pytest
from fastapi.testclient import TestClient

from customer_service.config import Settings
from customer_service.main import create_app
from insurance_shared.events import InMemoryEventBus

ADMIN_EMAIL = "admin@insurer.test"
ADMIN_PASSWORD = "AdminPass123"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        environment="test",
        database_url="sqlite:///:memory:",
        bootstrap_admin_email=ADMIN_EMAIL,
        bootstrap_admin_password=ADMIN_PASSWORD,
    )


@pytest.fixture
def bus() -> InMemoryEventBus:
    return InMemoryEventBus()


@pytest.fixture
def app(settings, bus):
    return create_app(settings, bus)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def registration() -> dict:
    return {
        "email": "asha@example.com",
        "password": "StrongPass123",
        "full_name": "Asha Rao",
        "phone": "+919812345678",
        "date_of_birth": "1990-04-01",
        "address": "Pune, Maharashtra",
    }


@pytest.fixture
def login(client):
    def _login(email: str, password: str) -> str:
        response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        return response.json()["access_token"]

    return _login


@pytest.fixture
def admin_credentials() -> tuple[str, str]:
    return ADMIN_EMAIL, ADMIN_PASSWORD
