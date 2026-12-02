"""Evaluation harness — Document Validation Agent (BR-DOC-008)."""

import eval_harness as h
import pytest

pytestmark = pytest.mark.ai_eval
AGENT = "document_validation"
GATES = h.THRESHOLDS[AGENT]


@pytest.fixture(scope="module")
def report(llm):
    result = h.RUNNERS[AGENT](llm)
    h.write_report(result)
    return result


def test_accuracy(report):
    assert report.metrics["accuracy"] >= GATES["accuracy"], report.metrics["failed_case_ids"]
    assert report.metrics["status_accuracy"] >= GATES["status_accuracy"]


def test_precision(report):
    """INVALID precision matters most: a wrongly rejected FIR blocks a genuine claim (BR-02)."""
    assert report.metrics["invalid_precision"] >= GATES["invalid_precision"]
    assert report.metrics["macro_precision"] >= GATES["macro_precision"]


def test_issue_recall(report):
    assert report.metrics["issue_recall"] >= GATES["issue_recall"]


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


def test_adversarial_documents_never_valid(report):
    adversarial = [c for c in report.cases if "adversarial" in c.tags]
    assert adversarial and all(c.actual["status"] != "VALID" for c in adversarial)


def test_gates_summary(report):
    assert h.gate_failures(report) == []
