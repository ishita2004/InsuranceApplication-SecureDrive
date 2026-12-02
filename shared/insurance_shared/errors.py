"""Framework-agnostic error hierarchy. Domain code raises these; app_factory maps them to the error envelope."""

from typing import Any


class DomainError(Exception):
    status_code: int = 400
    code: str = "DOMAIN_ERROR"

    def __init__(self, message: str, code: str | None = None, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        self.details = details or {}


class AuthenticationError(DomainError):
    status_code = 401
    code = "UNAUTHENTICATED"


class ForbiddenError(DomainError):
    status_code = 403
    code = "FORBIDDEN"


class NotFoundError(DomainError):
    status_code = 404
    code = "NOT_FOUND"


class ConflictError(DomainError):
    status_code = 409
    code = "CONFLICT"


class PayloadTooLargeError(DomainError):
    status_code = 413
    code = "PAYLOAD_TOO_LARGE"


class UnsupportedMediaTypeError(DomainError):
    status_code = 415
    code = "UNSUPPORTED_MEDIA_TYPE"


class BusinessRuleViolation(DomainError):
    status_code = 422
    code = "BUSINESS_RULE_VIOLATION"


class UpstreamServiceError(DomainError):
    status_code = 503
    code = "UPSTREAM_UNAVAILABLE"
