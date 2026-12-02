"""LLM provider selection: rules, Claude API, Claude on Microsoft Foundry (skill.md §13).

The Foundry tests run the real Anthropic SDK client against a local HTTP stand-in for
https://<resource>.services.ai.azure.com/anthropic/, so URL, auth headers, deployment name and structured-output
parsing are exercised on the wire without Azure credentials.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from pydantic import BaseModel

import insurance_shared.ai as ai
from insurance_shared.config import ConfigurationError

FOUNDRY_VARS = ("ANTHROPIC_FOUNDRY_RESOURCE", "ANTHROPIC_FOUNDRY_BASE_URL", "ANTHROPIC_FOUNDRY_API_KEY",
                "AI_PRICING_MODEL", "ANTHROPIC_API_KEY")


class Verdict(BaseModel):
    label: str
    score: int


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in FOUNDRY_VARS:
        monkeypatch.delenv(name, raising=False)


class FakeFoundry:
    def __init__(self, status: int = 200, stop_reason: str = "end_turn") -> None:
        self.requests: list[dict] = []
        self.status, self.stop_reason = status, stop_reason
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                fake.requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
                if fake.status != 200:
                    payload = {"type": "error", "error": {"type": "authentication_error", "message": "bad key"}}
                else:
                    payload = {
                        "id": "msg_1", "type": "message", "role": "assistant", "model": body["model"],
                        "content": [{"type": "text", "text": json.dumps({"label": "COLLISION", "score": 7})}],
                        "stop_reason": fake.stop_reason, "stop_sequence": None,
                        "usage": {"input_tokens": 1000, "output_tokens": 100},
                    }
                data = json.dumps(payload).encode()
                self.send_response(fake.status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/anthropic/"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def foundry(monkeypatch):
    server = FakeFoundry()
    monkeypatch.setenv("ANTHROPIC_FOUNDRY_BASE_URL", server.url)
    yield server
    server.close()


def test_rules_means_no_llm_and_unknown_provider_is_rejected():
    assert ai.build_llm_client("rules") is None
    with pytest.raises(ConfigurationError, match="AI_PROVIDER"):
        ai.build_llm_client("openai")


def test_foundry_requires_exactly_one_location(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_FOUNDRY_API_KEY", "k")
    with pytest.raises(ConfigurationError, match="ANTHROPIC_FOUNDRY_RESOURCE"):
        ai.build_llm_client("foundry")
    monkeypatch.setenv("ANTHROPIC_FOUNDRY_RESOURCE", "res")
    monkeypatch.setenv("ANTHROPIC_FOUNDRY_BASE_URL", "https://res.services.ai.azure.com/anthropic/")
    with pytest.raises(ConfigurationError, match="only one"):
        ai.build_llm_client("foundry")


def test_foundry_resource_builds_azure_endpoint(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_FOUNDRY_RESOURCE", "insurer-ai")
    monkeypatch.setenv("ANTHROPIC_FOUNDRY_API_KEY", "k")
    client = ai.build_llm_client("foundry", "claims-opus")
    assert str(client._client.base_url) == "https://insurer-ai.services.ai.azure.com/anthropic/"
    assert client.deployment == "claims-opus" and client.provider == "foundry"


def test_foundry_api_key_structured_call_on_the_wire(foundry, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_FOUNDRY_API_KEY", "foundry-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "must-not-leak")
    client = ai.build_llm_client("foundry", "claude-opus-5-5")
    result = client.structured("system prompt", "classify this", Verdict)
    assert result.ok and result.output == Verdict(label="COLLISION", score=7)
    [request] = foundry.requests
    assert request["path"] == "/anthropic/v1/messages"
    assert request["headers"]["x-api-key"] == "foundry-key" and request["headers"]["api-key"] == "foundry-key"
    assert "must-not-leak" not in json.dumps(request["headers"])
    assert request["body"]["model"] == "claude-opus-5-5" and request["body"]["system"] == "system prompt"
    assert request["body"]["output_config"]["format"]["type"] == "json_schema"
    assert result.usage.cost_usd(result.model) == pytest.approx((1000 * 4 + 100 * 20) / 1_000_000)


def test_custom_deployment_name_with_pricing_model(foundry, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_FOUNDRY_API_KEY", "k")
    monkeypatch.setenv("AI_PRICING_MODEL", "claude-opus-5-5")
    client = ai.build_llm_client("foundry", "claims-opus-prod")
    result = client.structured("s", "u", Verdict)
    assert foundry.requests[0]["body"]["model"] == "claims-opus-prod"
    assert result.model == "claude-opus-5-5" and result.usage.cost_usd(result.model) > 0


def test_foundry_entra_id_sends_bearer_token(foundry, monkeypatch):
    import azure.identity

    scopes = []

    def fake_provider(credential, scope):
        scopes.append(scope)
        return lambda: "entra-token"

    monkeypatch.setattr(azure.identity, "DefaultAzureCredential", lambda: object())
    monkeypatch.setattr(azure.identity, "get_bearer_token_provider", fake_provider)
    result = ai.build_llm_client("foundry").structured("s", "u", Verdict)
    assert result.ok and scopes == ["https://ai.azure.com/.default"]
    headers = foundry.requests[0]["headers"]
    assert headers["Authorization"] == "Bearer entra-token" and "x-api-key" not in headers


def test_entra_failure_becomes_a_fallback_not_a_crash(foundry, monkeypatch):
    import azure.identity

    def broken():
        raise azure.identity.CredentialUnavailableError("no managed identity")

    monkeypatch.setattr(azure.identity, "DefaultAzureCredential", lambda: object())
    monkeypatch.setattr(azure.identity, "get_bearer_token_provider", lambda credential, scope: broken)
    result = ai.build_llm_client("foundry").structured("s", "u", Verdict)
    assert not result.ok and result.error == "CredentialError" and foundry.requests == []


def test_foundry_auth_error_and_refusal_are_reported(monkeypatch):
    for status, stop, check in ((401, "end_turn", lambda r: r.error == "AuthenticationError"),
                                (200, "refusal", lambda r: r.refused)):
        server = FakeFoundry(status=status, stop_reason=stop)
        monkeypatch.setenv("ANTHROPIC_FOUNDRY_BASE_URL", server.url)
        monkeypatch.setenv("ANTHROPIC_FOUNDRY_API_KEY", "k")
        try:
            result = ai.build_llm_client("foundry").structured("s", "u", Verdict)
        finally:
            server.close()
        assert not result.ok and check(result)


def test_agents_fall_back_to_rules_when_foundry_fails(monkeypatch):
    """End to end: a Foundry 401 must leave every agent on its deterministic answer (skill.md §13 principle 4)."""
    from claim_service.ai.claim_classification import ClaimClassificationAgent, ClassificationInput

    server = FakeFoundry(status=401)
    monkeypatch.setenv("ANTHROPIC_FOUNDRY_BASE_URL", server.url)
    monkeypatch.setenv("ANTHROPIC_FOUNDRY_API_KEY", "k")
    try:
        agent = ClaimClassificationAgent(ai.build_llm_client("foundry"))
        result = agent.classify(ClassificationInput(description="Rear-ended at a signal, bumper dented.",
                                                    claimed_amount="30000"))
    finally:
        server.close()
    assert result.source == "rules" and result.category.value == "COLLISION"


# ---- Azure OpenAI (GPT deployments in Foundry) -------------------------------------------------------------------

class FakeAzureOpenAI(FakeFoundry):
    """Answers chat.completions in the Azure OpenAI wire format."""

    def __init__(self, status: int = 200, refusal: str | None = None, finish_reason: str = "stop") -> None:
        self.refusal, self.finish_reason = refusal, finish_reason
        super().__init__(status=status)
        fake = self

        class Handler(self.server.RequestHandlerClass):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                fake.requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
                if fake.status != 200:
                    payload = {"error": {"code": "401", "message": "Access denied"}}
                else:
                    payload = {
                        "id": "chatcmpl-1", "object": "chat.completion", "created": 1, "model": "gpt-5-nano",
                        "choices": [{"index": 0, "finish_reason": fake.finish_reason, "message": {
                            "role": "assistant", "refusal": fake.refusal,
                            "content": None if fake.refusal else json.dumps({"label": "THEFT", "score": 9})}}],
                        "usage": {"prompt_tokens": 2000, "completion_tokens": 500, "total_tokens": 2500},
                    }
                data = json.dumps(payload).encode()
                self.send_response(fake.status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server.RequestHandlerClass = Handler
        self.url = f"http://127.0.0.1:{self.server.server_port}/"


def _azure_env(monkeypatch, server, key="aoai-key"):
    monkeypatch.setattr(ai, "build_azure_openai_client", _local_azure_client(server, key))


def _local_azure_client(server, key):
    def build(timeout: float = 30.0):
        from openai import AzureOpenAI

        return AzureOpenAI(azure_endpoint=server.url.rstrip("/"), api_key=key, api_version="2025-04-01-preview",
                           max_retries=0)
    return build


def test_azure_openai_requires_https_endpoint(monkeypatch):
    with pytest.raises(ConfigurationError, match="AZURE_OPENAI_ENDPOINT"):
        ai.build_llm_client("azure_openai", "gpt-5-nano")
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "http://insecure.example")
    with pytest.raises(ConfigurationError, match="AZURE_OPENAI_ENDPOINT"):
        ai.build_llm_client("azure_openai", "gpt-5-nano")


def test_azure_openai_builds_client_from_env(monkeypatch):
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://insurer.cognitiveservices.azure.com/")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "k")
    monkeypatch.setenv("AZURE_OPENAI_REASONING_EFFORT", "")
    client = ai.build_llm_client("azure_openai", "gpt-5-nano")
    assert isinstance(client, ai.AzureOpenAILLMClient) and client.deployment == "gpt-5-nano"
    assert client.reasoning_effort is None and client.provider == "azure_openai"


def test_azure_openai_structured_call_on_the_wire(monkeypatch):
    server = FakeAzureOpenAI()
    _azure_env(monkeypatch, server)
    try:
        client = ai.build_llm_client("azure_openai", "gpt-5-nano")
        result = client.structured("system prompt", "classify", Verdict)
    finally:
        server.close()
    assert result.ok and result.output == Verdict(label="THEFT", score=9)
    [request] = server.requests
    assert request["path"].startswith("/openai/deployments/gpt-5-nano/chat/completions?api-version=")
    assert request["headers"]["api-key"] == "aoai-key"
    body = request["body"]
    assert body["messages"][0] == {"role": "system", "content": "system prompt"}
    assert body["response_format"]["type"] == "json_schema" and body["response_format"]["json_schema"]["strict"]
    assert body["reasoning_effort"] == "low" and body["max_completion_tokens"] == 4096
    assert result.usage.cost_usd(result.model) == pytest.approx((2000 * 0.05 + 500 * 0.40) / 1_000_000)


@pytest.mark.parametrize(("kwargs", "check"), [
    ({"status": 401}, lambda r: r.error == "AuthenticationError"),
    ({"refusal": "I can't help with that"}, lambda r: r.refused),
    ({"finish_reason": "length"}, lambda r: r.error == "LengthFinishReasonError"),
])
def test_azure_openai_failures_become_fallbacks(monkeypatch, kwargs, check):
    server = FakeAzureOpenAI(**kwargs)
    _azure_env(monkeypatch, server)
    try:
        result = ai.build_llm_client("azure_openai", "gpt-5-nano").structured("s", "u", Verdict)
    finally:
        server.close()
    assert not result.ok and check(result)
