import json
import logging
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from insurance_shared.ai import LLMUsage, load_prompt_sections
from insurance_shared.config import DEV_JWT_SECRET, BaseServiceSettings, ConfigurationError
from insurance_shared.db import UTCDateTime
from insurance_shared.errors import AuthenticationError
from insurance_shared.events import Event, InMemoryEventBus, build_event_bus
from insurance_shared.logging import JsonFormatter, correlation_id_var, mask_email, mask_phone
from insurance_shared.security import Role, create_access_token, decode_access_token, is_strong_password


def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("JWT_EXPIRES_MINUTES", "15")
    monkeypatch.setenv("EVENT_BUS", "memory")
    settings = BaseServiceSettings.from_env(service_name="x")
    assert settings.jwt_expires_minutes == 15 and settings.service_name == "x"


@pytest.mark.parametrize("secret", [DEV_JWT_SECRET, "short"])
def test_prod_rejects_weak_jwt_secret(secret):
    """SEC-01"""
    with pytest.raises(ConfigurationError):
        BaseServiceSettings.from_env(environment="prod", jwt_secret=secret)
    BaseServiceSettings.from_env(environment="prod", jwt_secret="x" * 40)


def test_invalid_event_bus_rejected():
    with pytest.raises(ConfigurationError):
        BaseServiceSettings.from_env(event_bus="kafka")


def test_jwt_round_trip_and_tampering():
    token, expires_in = create_access_token(subject="u1", email="a@b.com", role=Role.ADJUSTER,
                                            secret="s" * 32, issuer="insurance-platform", expires_minutes=5)
    principal = decode_access_token(token, secret="s" * 32, issuer="insurance-platform")
    assert (principal.id, principal.role, principal.is_staff, expires_in) == ("u1", Role.ADJUSTER, True, 300)
    with pytest.raises(AuthenticationError):
        decode_access_token(token, secret="t" * 32, issuer="insurance-platform")
    with pytest.raises(AuthenticationError):
        decode_access_token(token, secret="s" * 32, issuer="someone-else")
    with pytest.raises(AuthenticationError):
        decode_access_token(token + "x", secret="s" * 32, issuer="insurance-platform")


def test_alg_none_token_rejected():
    import jwt

    forged = jwt.encode({"sub": "u1", "role": "ADMIN", "iss": "insurance-platform",
                         "exp": datetime.now(UTC) + timedelta(minutes=5)}, key=None, algorithm="none")
    with pytest.raises(AuthenticationError):
        decode_access_token(forged, secret="s" * 32, issuer="insurance-platform")


def test_password_strength():
    assert is_strong_password("StrongPass123") and not is_strong_password("weakpass")


def test_event_round_trip_serialises_money_and_dates():
    event = Event.create("claim.submitted", {"amount": Decimal("50000.01"), "on": date(2026, 1, 2)}, "test")
    restored = Event.from_json(event.to_json())
    assert restored.payload == {"amount": "50000.01", "on": "2026-01-02"}
    assert restored.event_id == event.event_id and restored.version == 1


def test_event_carries_correlation_id():
    token = correlation_id_var.set("corr-123")
    try:
        assert Event.create("x", {}, "test").correlation_id == "corr-123"
    finally:
        correlation_id_var.reset(token)


def test_in_memory_bus_dispatches_and_records():
    bus, seen = InMemoryEventBus(), []
    bus.subscribe("a", lambda e: seen.append(correlation_id_var.get()))
    bus.publish(Event(event_type="a", payload={}, producer="t", correlation_id="c-1"))
    bus.publish(Event.create("b", {}, "t"))
    assert seen == ["c-1"] and [e.event_type for e in bus.published] == ["a", "b"]
    assert isinstance(build_event_bus("memory", "", "svc"), InMemoryEventBus)


def test_json_logs_mask_pii_and_secrets():
    """SEC-07"""
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "login", None, None)
    record.email, record.password, record.phone = "asha@example.com", "StrongPass123", "+919812345678"
    entry = json.loads(JsonFormatter("svc").format(record))
    assert entry["email"] == "a***@example.com"
    assert entry["password"] == "[REDACTED]"
    assert entry["phone"] == "***5678"
    assert entry["service"] == "svc" and "correlation_id" in entry and "timestamp" in entry


def test_mask_helpers():
    assert mask_email(None) == "***" and mask_email("bad") == "***" and mask_phone("12") == "***"


def test_utc_datetime_type_rejects_naive():
    column = UTCDateTime()
    with pytest.raises(ValueError):
        column.process_bind_param(datetime(2026, 1, 1), None)
    stored = column.process_bind_param(datetime(2026, 1, 1, tzinfo=UTC), None)
    assert column.process_result_value(stored, None).tzinfo is UTC


def test_llm_cost_accounting():
    assert LLMUsage(1_000_000, 0).cost_usd("claude-opus-5-5") == pytest.approx(4.0)
    assert LLMUsage(0, 1_000_000).cost_usd("claude-opus-5-5") == pytest.approx(20.0)
    assert LLMUsage(10, 10).cost_usd("unknown-model") == 0


def test_prompt_sections_parse(tmp_path: Path):
    prompt = tmp_path / "prompt.md"
    prompt.write_text("# T\n\n## System\n\n```text\nbe careful\n```\n\n## User Template\n\n```text\nhi {x}\n```\n")
    assert load_prompt_sections(prompt) == {"system": "be careful", "user template": "hi {x}"}


@pytest.mark.parametrize("agent", [
    "services/claim-service/claim_service/ai/claim_classification/prompt.md",
    "services/fraud-service/fraud_service/ai/fraud_detection/prompt.md",
    "services/document-service/document_service/ai/document_validation/prompt.md",
])
def test_shipped_prompts_have_required_sections(agent):
    sections = load_prompt_sections(Path(__file__).resolve().parents[2] / agent)
    assert sections["system"] and "{" in sections["user template"]
    assert "untrusted" in sections["system"]  # SEC-10: prompt-injection guidance present


class _Usage:
    input_tokens, output_tokens = 120, 30


def _client_with(parse):
    from insurance_shared.ai import AnthropicLLMClient

    client = AnthropicLLMClient(model="claude-opus-5-5")
    client._client = type("C", (), {"messages": type("M", (), {"parse": staticmethod(parse)})()})()
    return client


def test_anthropic_adapter_success_refusal_and_error():
    """skill.md §13: refusals and API errors become non-ok results so agents fall back to rules."""
    import anthropic
    import httpx
    from pydantic import BaseModel

    class Out(BaseModel):
        label: str

    def ok(**kwargs):
        assert kwargs["output_format"] is Out and kwargs["model"] == "claude-opus-5-5"
        return type("R", (), {"stop_reason": "end_turn", "parsed_output": Out(label="x"), "usage": _Usage})()

    def refused(**_):
        return type("R", (), {"stop_reason": "refusal", "parsed_output": None, "usage": _Usage})()

    def down(**_):
        raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))

    result = _client_with(ok).structured("sys", "user", Out)
    assert result.ok and result.output.label == "x" and result.usage.cost_usd("claude-opus-5-5") > 0
    assert not _client_with(refused).structured("sys", "user", Out).ok
    failed = _client_with(down).structured("sys", "user", Out)
    assert not failed.ok and failed.error == "APIConnectionError"
