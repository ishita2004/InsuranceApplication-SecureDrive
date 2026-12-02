"""Outbound REST client with timeouts and JWT / correlation-id propagation (AR-05)."""

import logging
from typing import Any

import httpx

from insurance_shared.errors import UpstreamServiceError
from insurance_shared.logging import correlation_id_var

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_SECONDS = 5.0


class ServiceClient:
    def __init__(self, base_url: str, http: httpx.Client | None = None, timeout: float = DEFAULT_TIMEOUT_SECONDS):
        self.base_url = base_url.rstrip("/")
        self._http = http or httpx.Client(timeout=timeout)

    def get_json(self, path: str, token: str) -> dict[str, Any] | None:
        """GET returning parsed JSON, or None on 404. Other failures raise UpstreamServiceError."""
        headers = {"Authorization": f"Bearer {token}", "X-Correlation-ID": correlation_id_var.get()}
        url = f"{self.base_url}{path}"
        try:
            response = self._http.get(url, headers=headers)
        except httpx.HTTPError as exc:
            logger.warning("upstream.unreachable", extra={"url": url})
            raise UpstreamServiceError("Dependent service unavailable") from exc
        if response.status_code == 404:
            return None
        if response.status_code >= 400:
            logger.warning("upstream.error", extra={"url": url, "status_code": response.status_code})
            raise UpstreamServiceError("Dependent service returned an error", details={"status": response.status_code})
        return response.json()
