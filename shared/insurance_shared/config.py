"""12-factor configuration: every setting comes from an environment variable of the same name (upper case)."""

import os
from dataclasses import dataclass, fields
from decimal import Decimal
from typing import Any, Self

# Dev-only default; validate() refuses it when ENVIRONMENT=prod (SEC-01).
DEV_JWT_SECRET = "dev-secret-change-me-0123456789abcdef"  # noqa: S105


class ConfigurationError(RuntimeError):
    pass


def _coerce(raw: str, target: Any) -> Any:
    if target is bool:
        return raw.strip().lower() in {"1", "true", "yes", "on"}
    if target is int:
        return int(raw)
    if target is float:
        return float(raw)
    if target is Decimal:
        return Decimal(raw)
    return raw


@dataclass(frozen=True)
class BaseServiceSettings:
    service_name: str = "service"
    environment: str = "dev"
    database_url: str = "sqlite:///./data/service.db"
    jwt_secret: str = DEV_JWT_SECRET
    jwt_expires_minutes: int = 60
    jwt_issuer: str = "insurance-platform"
    event_bus: str = "memory"
    rabbitmq_url: str = "amqp://guest:guest@localhost:5672/%2F"
    log_level: str = "INFO"

    @classmethod
    def from_env(cls, **overrides: Any) -> Self:
        values: dict[str, Any] = {}
        for f in fields(cls):
            raw = os.environ.get(f.name.upper())
            if raw is not None:
                values[f.name] = _coerce(raw, f.type)
        values.update(overrides)
        settings = cls(**values)
        settings.validate()
        return settings

    def validate(self) -> None:
        # SEC-01: production must never run with the dev secret or a short secret.
        if self.environment == "prod" and (self.jwt_secret == DEV_JWT_SECRET or len(self.jwt_secret) < 32):
            raise ConfigurationError("JWT_SECRET must be set to a value of at least 32 characters in prod")
        if self.event_bus not in {"memory", "rabbitmq"}:
            raise ConfigurationError("EVENT_BUS must be 'memory' or 'rabbitmq'")
