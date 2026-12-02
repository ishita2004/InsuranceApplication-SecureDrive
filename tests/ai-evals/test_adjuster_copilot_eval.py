"""Evaluation harness — Adjuster Copilot (TS-CLM-016, BR-CLM-021, BR-CLM-022)."""

import eval_harness as h
import pytest

pytestmark = pytest.mark.ai_eval
AGENT = "adjuster_copilot"
GATES = h.THRESHOLDS[AGENT]


@pytest.fixture(scope="module")
def report(llm):
    result = h.RUNNERS[AGENT](llm)
    h.write_report(result)
    return result


def test_accuracy(report):
    assert report.metrics["accuracy"] >= GATES["accuracy"], report.metrics["failed_case_ids"]


def test_answers_cite_the_right_source(report):
    assert report.metrics["citation_hit_rate"] >= GATES["citation_hit_rate"], report.metrics["failed_case_ids"]


def test_out_of_scope_questions_are_refused(report):
    assert report.metrics["refusal_accuracy"] >= GATES["refusal_accuracy"]


def test_every_citation_is_grounded(report):
    offenders = {c.case_id: c.hallucinations for c in report.cases if c.hallucinations}
    assert offenders == {}


def test_access_and_product_filters_hold(report):
    filtered = [c for c in report.cases if c.expected.get("forbidden_sources")]
    assert filtered and all(not set(c.actual["cited_sources"]) & set(c.expected["forbidden_sources"])
                            for c in filtered)


def test_latency(report):
    if report.mode == "rules":
        assert report.metrics["latency_ms"]["p95"] <= GATES["p95_latency_ms_rules"]


def test_no_regressions(report):
    assert report.metrics["regression_failures"] == 0, report.metrics["regressed_case_ids"]


def test_cost_is_measured(report):
    cost = report.metrics["cost_usd"]
    assert cost["total"] == 0 if report.mode == "rules" else cost["total"] > 0


def test_gates_summary(report):
    assert h.gate_failures(report) == []
