"""API contract tests: the running apps' OpenAPI must match contracts/services.json (derived from specs/api-spec.md).

Fails on: missing endpoints, undocumented endpoints (AR-08), wrong success status, missing auth (SEC-04),
removed response fields (breaking change), missing /health or /ready (AR-11).
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI

from claim_service.config import Settings as ClaimSettings
from claim_service.main import create_app as claim_app
from customer_service.config import Settings as CustomerSettings
from customer_service.main import create_app as customer_app
from document_service.config import Settings as DocumentSettings
from document_service.main import create_app as document_app
from fraud_service.config import Settings as FraudSettings
from fraud_service.main import create_app as fraud_app
from notification_service.config import Settings as NotificationSettings
from notification_service.main import create_app as notification_app
from policy_service.config import Settings as PolicySettings
from policy_service.main import create_app as policy_app

pytestmark = pytest.mark.contract
MEM = "sqlite:///:memory:"
CONTRACTS = json.loads((Path(__file__).parent / "contracts" / "services.json").read_text(encoding="utf-8"))
OPS = {"get", "post", "put", "patch", "delete"}

FACTORIES: dict[str, Callable[[Path], FastAPI]] = {
    "customer-service": lambda _: customer_app(CustomerSettings(database_url=MEM)),
    "policy-service": lambda _: policy_app(PolicySettings(database_url=MEM)),
    "claim-service": lambda _: claim_app(ClaimSettings(database_url=MEM)),
    "document-service": lambda tmp: document_app(DocumentSettings(database_url=MEM, storage_root=str(tmp))),
    "fraud-service": lambda _: fraud_app(FraudSettings(database_url=MEM)),
    "notification-service": lambda _: notification_app(NotificationSettings(database_url=MEM)),
}


@pytest.fixture(params=list(FACTORIES))
def service(request, tmp_path) -> tuple[str, dict[str, Any]]:
    return request.param, FACTORIES[request.param](tmp_path).openapi()


def _resolve(schema: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    if "$ref" in schema:
        return _resolve(spec["components"]["schemas"][schema["$ref"].split("/")[-1]], spec)
    if schema.get("type") == "array":
        return _resolve(schema["items"], spec)
    return schema


def _operations(spec: dict[str, Any]) -> set[tuple[str, str]]:
    return {(method.upper(), path) for path, item in spec["paths"].items() for method in item if method in OPS}


def test_every_contracted_endpoint_exists_with_status_and_auth(service):
    name, spec = service
    for endpoint in CONTRACTS[name]:
        operation = spec["paths"].get(endpoint["path"], {}).get(endpoint["method"].lower())
        assert operation is not None, f"{name}: missing {endpoint['method']} {endpoint['path']}"
        assert str(endpoint["status"]) in operation["responses"], f"{name}: {endpoint['path']} status changed"
        assert bool(operation.get("security")) == endpoint["auth"], f"{name}: auth mismatch on {endpoint['path']}"


def test_no_undocumented_endpoints(service):
    """AR-08: nothing is exposed that the spec does not define."""
    name, spec = service
    contracted = {(e["method"], e["path"]) for e in CONTRACTS[name]}
    ops = {("GET", "/health"), ("GET", "/ready")}
    assert _operations(spec) - ops == contracted


def test_response_fields_are_not_removed(service):
    name, spec = service
    for endpoint in CONTRACTS[name]:
        if not endpoint["response_fields"]:
            continue
        response = spec["paths"][endpoint["path"]][endpoint["method"].lower()]["responses"][str(endpoint["status"])]
        schema = _resolve(response["content"]["application/json"]["schema"], spec)
        missing = set(endpoint["response_fields"]) - set(schema.get("properties", {}))
        assert not missing, f"{name} {endpoint['path']}: breaking change, removed {missing}"


def test_health_endpoints_present(service):
    """AR-11"""
    _, spec = service
    assert {("GET", "/health"), ("GET", "/ready")} <= _operations(spec)


def test_write_models_forbid_unknown_fields(service):
    """SEC-05: request bodies reject unknown properties (prevents mass assignment)."""
    name, spec = service
    for path, item in spec["paths"].items():
        for method, operation in item.items():
            body = operation.get("requestBody", {}).get("content", {}).get("application/json")
            if method in OPS and body:
                schema = _resolve(body["schema"], spec)
                assert schema.get("additionalProperties") is False, f"{name} {method.upper()} {path}"
