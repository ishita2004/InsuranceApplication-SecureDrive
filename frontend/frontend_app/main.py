"""Serves the SPA and a same-origin gateway to the six services (frontend/specs/ui-spec.md).

Run: uvicorn --factory frontend_app.main:create_app --port 8000
"""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

STATIC = Path(__file__).with_name("static")
SERVICES = ("customer", "policy", "claim", "document", "fraud", "notification")
DEFAULT_PORTS = dict(zip(SERVICES, range(8001, 8007), strict=True))
REQUEST_HEADERS = ("authorization", "content-type", "x-correlation-id")
RESPONSE_HEADERS = ("content-type", "content-disposition", "x-correlation-id", "x-content-type-options")
SECURITY_HEADERS = {  # FE-GW-004
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


@dataclass(frozen=True)
class Settings:
    service_urls: dict[str, str] = field(default_factory=lambda: {
        name: os.environ.get(f"{name.upper()}_SERVICE_URL", f"http://127.0.0.1:{port}")
        for name, port in DEFAULT_PORTS.items()
    })
    timeout_seconds: float = 15.0


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message, "details": {}}, "correlation_id": None},
                        status_code=status)


def create_app(settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        await app.state.http.aclose()

    app = FastAPI(title="securedrive-frontend", docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.http = httpx.AsyncClient(timeout=settings.timeout_seconds, transport=transport)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            # Revalidate on every load (ETag makes it cheap) so browsers never keep stale app code after an update.
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "frontend"}

    @app.api_route("/api/{service}/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    async def gateway(service: str, path: str, request: Request) -> Response:
        base = settings.service_urls.get(service)
        if base is None:
            return _error(404, "UNKNOWN_SERVICE", f"Unknown service '{service}'")  # FE-GW-001
        if any(part in {"..", "."} for part in path.split("/")):
            return _error(400, "INVALID_PATH", "Invalid path")  # FE-GW-002
        headers = {k: v for k, v in request.headers.items() if k.lower() in REQUEST_HEADERS}  # FE-GW-005
        try:
            upstream = await app.state.http.request(
                request.method, f"{base}/api/v1/{path}", params=request.query_params,
                content=await request.body(), headers=headers,
            )
        except httpx.HTTPError:
            return _error(503, "UPSTREAM_UNAVAILABLE", f"The {service} service is unavailable")  # FE-GW-003
        passthrough = {k: v for k, v in upstream.headers.items() if k.lower() in RESPONSE_HEADERS}
        return Response(upstream.content, status_code=upstream.status_code, headers=passthrough)

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
