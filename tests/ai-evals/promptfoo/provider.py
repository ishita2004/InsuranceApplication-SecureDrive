"""Promptfoo Python provider: runs the real agents (rules, or Claude when AI_PROVIDER=anthropic).

Referenced from the promptfoo configs as `file://provider.py` with `config.agent` selecting the agent.
"""

import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
for sub in ("shared", "services/claim-service", "services/fraud-service", "services/document-service",
            "tests/ai-evals"):
    sys.path.insert(0, str(ROOT / sub))

import eval_harness as h  # noqa: E402

from claim_service.ai.claim_classification import ClaimClassificationAgent, ClassificationInput  # noqa: E402
from document_service.ai.document_validation import DocumentValidationAgent  # noqa: E402
from fraud_service.ai.fraud_detection import FraudDetectionAgent  # noqa: E402
from insurance_shared.ai import DEFAULT_MODEL, build_llm_client  # noqa: E402

logging.disable(logging.WARNING)
_LLM = build_llm_client(os.environ.get("AI_PROVIDER", "rules"), os.environ.get("AI_MODEL", DEFAULT_MODEL))
_AGENTS = {
    "claim_classification": ClaimClassificationAgent(_LLM),
    "fraud_detection": FraudDetectionAgent(_LLM),
    "document_validation": DocumentValidationAgent(_LLM),
}


def _run(agent: str, variables: dict[str, Any]) -> tuple[dict[str, Any], float, float]:
    inputs = {k: v for k, v in variables.items() if k not in {"case_id", "reference_date"}}
    if agent == "claim_classification":
        r = _AGENTS[agent].classify(ClassificationInput(**inputs))
        return {"category": r.category, "severity": r.severity, "evidence": r.evidence}, r.latency_ms, r.cost_usd
    if agent == "fraud_detection":
        r = _AGENTS[agent].assess(h.fraud_input(inputs))
        return ({"risk_level": r.risk_level, "score": r.score, "signals": r.signal_codes, "narrative": r.narrative},
                r.latency_ms, r.cost_usd)
    r = _AGENTS[agent].validate(h.document_input(inputs, variables["reference_date"]))
    return {"status": r.status, "issues": r.issue_codes}, r.latency_ms, r.cost_usd


def call_api(prompt: str, options: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    agent = options.get("config", {}).get("agent", "claim_classification")
    try:
        output, latency_ms, cost = _run(agent, context.get("vars", {}))
    except Exception as exc:  # surfaced as a failed test case in promptfoo
        return {"error": f"{type(exc).__name__}: {exc}"}
    return {"output": json.dumps(output, default=str), "cost": cost, "latencyMs": latency_ms}
