"""Builds a FastAPI app with the platform's standard middleware, error envelope and health endpoints."""

import logging
import time
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from insurance_shared.config import BaseServiceSettings
from insurance_shared.errors import DomainError
from insurance_shared.logging import configure_logging, correlation_id_var

logger = logging.getLogger("insurance_shared.http")

CORRELATION_HEADER = "X-Correlation-ID"


def error_body(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {
        "error": {"code": code, "message": message, "details": details or {}},
        "correlation_id": correlation_id_var.get(),
    }


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error(_: Request, exc: DomainError) -> JSONResponse:
        if exc.status_code >= 500:
            logger.error("domain.error", extra={"code": exc.code})
        else:
            logger.info("domain.rejected", extra={"code": exc.code, "status_code": exc.status_code})
        return JSONResponse(error_body(exc.code, exc.message, exc.details), status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Never echo the offending input back (it may contain a password) — only location and message.
        errors = [{"loc": list(e.get("loc", [])), "msg": e.get("msg"), "type": e.get("type")} for e in exc.errors()]
        return JSONResponse(error_body("VALIDATION_ERROR", "Request validation failed", {"errors": errors}), 422)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 401: "UNAUTHENTICATED"}.get(exc.status_code, "HTTP_ERROR")
        return JSONResponse(error_body(code, str(exc.detail)), status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def unexpected_error(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled.error")
        return JSONResponse(error_body("INTERNAL_ERROR", "An unexpected error occurred"), status_code=500)


def create_base_app(
    settings: BaseServiceSettings,
    *,
    title: str,
    description: str,
    on_startup: Callable[[], None] | None = None,
    on_shutdown: Callable[[], None] | None = None,
) -> FastAPI:
    configure_logging(settings.service_name, settings.log_level)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if on_startup:
            on_startup()
        logger.info("service.started", extra={"environment": settings.environment})
        yield
        if on_shutdown:
            on_shutdown()
        logger.info("service.stopped")

    app = FastAPI(title=title, description=description, version="1.0.0", lifespan=lifespan)
    app.state.settings = settings
    install_exception_handlers(app)

    @app.middleware("http")
    async def correlation_and_access_log(request: Request, call_next: Callable[..., Any]) -> Any:
        incoming = request.headers.get(CORRELATION_HEADER, "")
        correlation_id = incoming if 0 < len(incoming) <= 64 else str(uuid.uuid4())
        token = correlation_id_var.set(correlation_id)
        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers[CORRELATION_HEADER] = correlation_id
            return response
        finally:
            logger.info(
                "http.request",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                },
            )
            correlation_id_var.reset(token)

    @app.get("/health", tags=["ops"])
    def health() -> dict[str, str]:
        return {"status": "ok", "service": settings.service_name}

    @app.get("/ready", tags=["ops"])
    def ready() -> JSONResponse:
        db = getattr(app.state, "db", None)
        try:
            if db is not None:
                db.ping()
        except Exception:
            logger.warning("readiness.db_unavailable")
            return JSONResponse({"status": "unavailable", "service": settings.service_name}, status_code=503)
        return JSONResponse({"status": "ready", "service": settings.service_name})

    return app
