"""Outbound REST adapters (AR-05)."""

from datetime import date
from decimal import Decimal
from typing import Protocol

import httpx

from claim_service.domain.submission import PolicySnapshot
from insurance_shared.http import ServiceClient


class PolicyGateway(Protocol):
    def get_policy(self, policy_id: str, token: str) -> PolicySnapshot | None: ...


class PolicyServiceClient:
    def __init__(self, base_url: str, http: httpx.Client | None = None) -> None:
        self._client = ServiceClient(base_url, http)

    def get_policy(self, policy_id: str, token: str) -> PolicySnapshot | None:
        data = self._client.get_json(f"/api/v1/policies/{policy_id}", token)
        if data is None:
            return None
        return PolicySnapshot(
            policy_id=data["id"], policy_number=data["policy_number"], customer_id=data["customer_id"],
            status=data["status"], sum_insured=Decimal(str(data["sum_insured"])),
            start_date=date.fromisoformat(data["start_date"]), end_date=date.fromisoformat(data["end_date"]),
        )
