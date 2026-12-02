"""Gateway rules FE-GW-001 … FE-GW-005 (frontend/specs/ui-spec.md)."""

import httpx
import pytest
from fastapi.testclient import TestClient

from frontend_app.main import Settings, create_app

URLS = {name: f"http://{name}.internal" for name in
        ("customer", "policy", "claim", "document", "fraud", "notification")}


class Recorder:
    def __init__(self, fail: bool = False) -> None:
        self.requests: list[httpx.Request] = []
        self.fail = fail

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.fail:
            raise httpx.ConnectError("refused", request=request)
        self.requests.append(request)
        return httpx.Response(201, json={"ok": True}, headers={
            "content-type": "application/json", "x-correlation-id": "c-1", "set-cookie": "leak=1",
            "server": "uvicorn"})


@pytest.fixture
def recorder() -> Recorder:
    return Recorder()


@pytest.fixture
def client(recorder):
    app = create_app(Settings(service_urls=URLS), transport=httpx.MockTransport(recorder))
    with TestClient(app) as test_client:
        yield test_client


def test_forwards_to_service_with_allowlisted_headers(client, recorder):
    """FE-GW-005"""
    response = client.post("/api/claim/claims?status=SUBMITTED", json={"a": 1},
                           headers={"Authorization": "Bearer t", "Cookie": "session=x", "X-Correlation-ID": "c-1"})
    assert response.status_code == 201 and response.json() == {"ok": True}
    [sent] = recorder.requests
    assert str(sent.url) == "http://claim.internal/api/v1/claims?status=SUBMITTED"
    assert sent.headers["authorization"] == "Bearer t" and sent.headers["x-correlation-id"] == "c-1"
    assert "cookie" not in sent.headers
    assert sent.content == b'{"a":1}'
    assert response.headers["x-correlation-id"] == "c-1"
    assert "set-cookie" not in response.headers and response.headers.get("server") != "uvicorn"


def test_unknown_service(client):
    """FE-GW-001"""
    response = client.get("/api/payments/anything")
    assert response.status_code == 404 and response.json()["error"]["code"] == "UNKNOWN_SERVICE"


@pytest.mark.parametrize(
    "path", ["/api/claim/../admin", "/api/claim/claims/%2E%2E/x", "/api/claim/claims/%2e%2e/%2e%2e/health"]
)
def test_path_traversal_rejected(client, recorder, path):
    """FE-GW-002"""
    response = client.get(path)
    assert response.status_code in {400, 404}
    assert recorder.requests == []


def test_upstream_unavailable():
    """FE-GW-003"""
    app = create_app(Settings(service_urls=URLS), transport=httpx.MockTransport(Recorder(fail=True)))
    with TestClient(app) as client:
        response = client.get("/api/policy/policies")
    assert response.status_code == 503 and response.json()["error"]["code"] == "UPSTREAM_UNAVAILABLE"


def test_spa_served_with_security_headers(client):
    """FE-GW-004"""
    page = client.get("/")
    assert page.status_code == 200 and "SecureDrive Insurance" in page.text
    assert "default-src 'self'" in page.headers["content-security-policy"]
    assert page.headers["x-content-type-options"] == "nosniff"
    assert page.headers["referrer-policy"] == "no-referrer"
    assert client.get("/static/js/app.js").headers["content-type"].startswith("text/javascript")
    assert client.get("/health").json()["status"] == "ok"


def test_static_has_no_inline_script_or_style():
    """CSP compatibility: no inline <script> bodies or style= attributes in shipped markup."""
    from pathlib import Path

    static = Path(__file__).resolve().parents[1] / "frontend_app" / "static"
    index = (static / "index.html").read_text(encoding="utf-8")
    assert "<script>" not in index and "style=" not in index
    for js in static.rglob("*.js"):
        assert "style=" not in js.read_text(encoding="utf-8"), js.name
