import uuid

import pytest
from fastapi.testclient import TestClient

from insurance_shared.events import Event, InMemoryEventBus
from insurance_shared.security import Role
from insurance_shared.testing import auth_header, make_token
from notification_service.config import Settings
from notification_service.main import create_app


class RecordingSender:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []
        self.fail = False

    def send(self, to: str, subject: str, body: str) -> None:
        if self.fail:
            raise ConnectionError("smtp down")
        self.sent.append((to, subject))


@pytest.fixture
def bus() -> InMemoryEventBus:
    return InMemoryEventBus()


@pytest.fixture
def sender() -> RecordingSender:
    return RecordingSender()


@pytest.fixture
def client(bus, sender):
    app = create_app(Settings(environment="test", database_url="sqlite:///:memory:"), bus, sender)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def customer_id() -> str:
    return str(uuid.uuid4())


@pytest.fixture
def customer_headers(customer_id):
    return auth_header(make_token(Role.CUSTOMER, subject=customer_id))


@pytest.fixture
def emit(bus):
    def _emit(event_type: str, payload: dict, event_id: str | None = None) -> None:
        bus.publish(Event(event_type=event_type, payload=payload, producer="test",
                          event_id=event_id or str(uuid.uuid4())))

    return _emit
