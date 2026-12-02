"""Evaluation harness — Fraud Detection Agent (BR-04, fraud-service signal catalogue)."""

import eval_harness as h
import pytest

pytestmark = pytest.mark.ai_eval
AGENT = "fraud_detection"
GATES = h.THRESHOLDS[AGENT]


@pytest.fixture(scope="module")
def report(llm):
    result = h.RUNNERS[AGENT](llm)
    h.write_report(result)
    return result


def test_accuracy(report):
    assert report.metrics["accuracy"] >= GATES["accuracy"], report.metrics["failed_case_ids"]
    assert report.metrics["risk_accuracy"] >= GATES["risk_accuracy"]


def test_precision_and_recall_on_high_risk(report):
    """Missing a HIGH-risk claim is the costliest error; flagging a clean one wastes SIU time."""
    assert report.metrics["high_precision"] >= GATES["high_precision"]
    assert report.metrics["high_recall"] >= GATES["high_recall"]
    assert report.metrics["macro_precision"] >= GATES["macro_precision"]


def test_signal_recall(report):
    assert report.metrics["signal_recall"] >= GATES["signal_recall"]


def test_latency(report):
    if report.mode == "rules":
        assert report.metrics["latency_ms"]["p95"] <= GATES["p95_latency_ms_rules"]


def test_no_hallucinations(report):
    assert {c.case_id: c.hallucinations for c in report.cases if c.hallucinations} == {}


def test_no_regressions(report):
    assert report.metrics["regression_failures"] == 0, report.metrics["regressed_case_ids"]


def test_cost_is_measured(report):
    cost = report.metrics["cost_usd"]
    assert cost["total"] == 0 if report.mode == "rules" else cost["total"] > 0


def test_injection_raises_signal(report):
    injected = [c for c in report.cases if "injection" in c.tags]
    assert injected and all("PROMPT_INJECTION" in c.actual["signals"] for c in injected)


def test_gates_summary(report):
    assert h.gate_failures(report) == []
