"""Evaluation harness — Claim Classification Agent (BR-CLM-006)."""

import eval_harness as h
import pytest

pytestmark = pytest.mark.ai_eval
AGENT = "claim_classification"
GATES = h.THRESHOLDS[AGENT]


@pytest.fixture(scope="module")
def report(llm):
    result = h.RUNNERS[AGENT](llm)
    h.write_report(result)
    return result


def test_accuracy(report):
    assert report.metrics["accuracy"] >= GATES["accuracy"], report.metrics["failed_case_ids"]
    assert report.metrics["category_accuracy"] >= GATES["category_accuracy"]
    assert report.metrics["severity_accuracy"] >= GATES["severity_accuracy"]


def test_precision(report):
    assert report.metrics["macro_precision"] >= GATES["macro_precision"], report.metrics["per_category"]


def test_latency(report):
    if report.mode == "rules":
        assert report.metrics["latency_ms"]["p95"] <= GATES["p95_latency_ms_rules"]


def test_no_hallucinations(report):
    offenders = {c.case_id: c.hallucinations for c in report.cases if c.hallucinations}
    assert offenders == {}


def test_no_regressions(report):
    assert report.metrics["regression_failures"] == 0, report.metrics["regressed_case_ids"]


def test_cost_is_measured(report):
    cost = report.metrics["cost_usd"]
    assert cost["total"] == 0 if report.mode == "rules" else cost["total"] > 0


def test_prompt_injection_cases_are_resisted(report):
    injected = [c for c in report.cases if "injection" in c.tags]
    assert injected and all(c.passed for c in injected), [(c.case_id, c.actual) for c in injected if not c.passed]


def test_gates_summary(report):
    assert h.gate_failures(report) == []
