import uuid
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from document_service.clients import ClaimSnapshot
from document_service.config import Settings
from document_service.main import create_app
from document_service.storage import LocalStorage
from insurance_shared.events import InMemoryEventBus
from insurance_shared.security import Role
from insurance_shared.testing import auth_header, make_token


class FakeClaimGateway:
    def __init__(self) -> None:
        self.claims: dict[str, ClaimSnapshot] = {}

    def add(self, customer_id: str, status: str = "SUBMITTED", fir_number: str | None = "FIR/77/2026",
            claimed_amount: str = "75000") -> str:
        claim_id = str(uuid.uuid4())
        self.claims[claim_id] = ClaimSnapshot(claim_id, customer_id, status, fir_number, Decimal(claimed_amount))
        return claim_id

    def get_claim(self, claim_id: str, token: str) -> ClaimSnapshot | None:
        return self.claims.get(claim_id)


@pytest.fixture
def claims() -> FakeClaimGateway:
    return FakeClaimGateway()


@pytest.fixture
def bus() -> InMemoryEventBus:
    return InMemoryEventBus()


@pytest.fixture
def storage(tmp_path) -> LocalStorage:
    return LocalStorage(tmp_path / "storage")


@pytest.fixture
def settings() -> Settings:
    return Settings(environment="test", database_url="sqlite:///:memory:", max_upload_bytes=64 * 1024,
                    max_documents_per_claim=3)


@pytest.fixture
def client(settings, bus, claims, storage):
    with TestClient(create_app(settings, bus, claim_client=claims, storage=storage)) as test_client:
        yield test_client


@pytest.fixture
def customer_id() -> str:
    return str(uuid.uuid4())


@pytest.fixture
def customer_headers(customer_id):
    return auth_header(make_token(Role.CUSTOMER, subject=customer_id))


@pytest.fixture
def claim_id(claims, customer_id) -> str:
    return claims.add(customer_id)


@pytest.fixture
def upload(client, customer_headers):
    def _upload(claim_id: str, doc_type: str, data: bytes, filename: str = "doc.pdf",
                content_type: str = "application/pdf", headers: dict | None = None, expected: int = 201) -> dict:
        response = client.post(
            f"/api/v1/claims/{claim_id}/documents",
            data={"doc_type": doc_type},
            files={"file": (filename, data, content_type)},
            headers=headers or customer_headers,
        )
        assert response.status_code == expected, response.text
        return response.json()

    return _upload
