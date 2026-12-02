"""Enforces context/architecture-rules.md and the SDD folder contract with static analysis."""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SERVICES = {
    "customer-service": "customer_service", "policy-service": "policy_service", "claim-service": "claim_service",
    "document-service": "document_service", "fraud-service": "fraud_service",
    "notification-service": "notification_service",
}
SPEC_FILES = {"api-spec.md", "business-rules.md", "acceptance-criteria.md", "test-scenarios.md", "database-schema.md"}


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.add(node.module.split(".")[0])
    return modules


def source_files(service: str) -> list[Path]:
    return list((ROOT / "services" / service / SERVICES[service]).rglob("*.py"))


@pytest.mark.parametrize("service", SERVICES)
def test_ar01_no_cross_service_imports(service):
    others = set(SERVICES.values()) - {SERVICES[service]}
    offenders = {str(p.relative_to(ROOT)): imported_modules(p) & others for p in source_files(service)}
    assert {k: v for k, v in offenders.items() if v} == {}


@pytest.mark.parametrize("service", SERVICES)
def test_ar02_domain_is_framework_free(service):
    domain_files = [p for p in source_files(service) if "domain" in p.parts]
    offenders = {str(p.relative_to(ROOT)): imported_modules(p) & {"fastapi", "sqlalchemy", "starlette"}
                 for p in domain_files}
    assert {k: v for k, v in offenders.items() if v} == {}


def test_ar03_shared_kernel_never_imports_services():
    for path in (ROOT / "shared" / "insurance_shared").rglob("*.py"):
        assert not imported_modules(path) & set(SERVICES.values()), path


@pytest.mark.parametrize("service", SERVICES)
def test_sdd_specs_exist_for_every_service(service):
    """SDD: no service without its specification set."""
    specs = {p.name for p in (ROOT / "services" / service / "specs").glob("*.md")}
    assert specs >= SPEC_FILES


@pytest.mark.parametrize("service", SERVICES)
def test_ar12_independently_deployable(service):
    base = ROOT / "services" / service
    dockerfile = (base / "Dockerfile").read_text(encoding="utf-8")
    assert (base / "requirements.txt").exists()
    assert "USER app" in dockerfile and "HEALTHCHECK" in dockerfile  # SEC-09 non-root, health probe
    assert f"{SERVICES[service]}.main:create_app" in dockerfile


@pytest.mark.parametrize("agent_dir", [
    "services/claim-service/claim_service/ai/claim_classification",
    "services/fraud-service/fraud_service/ai/fraud_detection",
    "services/document-service/document_service/ai/document_validation",
    "services/claim-service/claim_service/ai/adjuster_copilot",
])
def test_ai_agents_ship_required_artifacts(agent_dir):
    """Phase 7: agent.md, prompt.md, evaluation-dataset.json per AI component."""
    names = {p.name for p in (ROOT / agent_dir).iterdir()}
    assert {"agent.md", "prompt.md", "evaluation-dataset.json", "agent.py"} <= names


def test_copilot_agent_layer_has_no_persistence_or_http():
    """skill.md §4.4: ai/<agent>/ must not depend on persistence or HTTP routes."""
    agent_dir = ROOT / "services/claim-service/claim_service/ai/adjuster_copilot"
    for path in agent_dir.rglob("*.py"):
        assert not imported_modules(path) & {"sqlalchemy", "fastapi", "httpx", "pika"}, path
        text = path.read_text(encoding="utf-8")
        assert "claim_service.rag.store" not in text and "claim_service.repository" not in text, path


def test_knowledge_index_kept_out_of_shared_kernel():
    """skill.md §13: no retrieval logic or vector-store dependency in insurance_shared."""
    for path in (ROOT / "shared" / "insurance_shared").rglob("*.py"):
        text = path.read_text(encoding="utf-8").lower()
        assert "knowledge" not in text and "vector" not in text, path
