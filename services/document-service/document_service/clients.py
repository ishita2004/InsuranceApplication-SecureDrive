"""Outbound REST adapter to claim-service (AR-05)."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

import httpx

from insurance_shared.http import ServiceClient


@dataclass(frozen=True)
class ClaimSnapshot:
    claim_id: str
    customer_id: str
    status: str
    fir_number: str | None
    claimed_amount: Decimal


class ClaimGateway(Protocol):
    def get_claim(self, claim_id: str, token: str) -> ClaimSnapshot | None: ...


class ClaimServiceClient:
    def __init__(self, base_url: str, http: httpx.Client | None = None) -> None:
        self._client = ServiceClient(base_url, http)

    def get_claim(self, claim_id: str, token: str) -> ClaimSnapshot | None:
        data = self._client.get_json(f"/api/v1/claims/{claim_id}", token)
        if data is None:
            return None
        return ClaimSnapshot(
            claim_id=data["id"], customer_id=data["customer_id"], status=data["status"],
            fir_number=data.get("fir_number"), claimed_amount=Decimal(str(data["claimed_amount"])),
        )
