"""AI evaluation harness (Phase 4 / skill.md §12-13).

Runs each agent over its labelled dataset and measures:
  accuracy · precision/recall · latency (p50/p95) · regression failures vs baseline · hallucinations · cost.
Used by the pytest gates in this folder, by scripts/run_evals.py, and by the Promptfoo/DeepEval adapters.
"""

import json
import statistics
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from claim_service.ai.adjuster_copilot import AdjusterCopilotAgent, CopilotInput
from claim_service.ai.claim_classification import ClaimClassificationAgent, ClassificationInput
from claim_service.ai.claim_classification.agent import INPUT_FIELDS as CLASSIFICATION_FIELDS
from claim_service.rag.chunking import Product
from claim_service.rag.embeddings import HashingEmbedder
from claim_service.rag.ingest import ingest_directory
from claim_service.rag.retriever import Retriever
from claim_service.rag.store import KnowledgeIndex
from document_service.ai.document_validation import DocumentValidationAgent, DocumentValidationInput
from document_service.ai.document_validation.agent import INPUT_FIELDS as DOCUMENT_FIELDS
from document_service.ai.document_validation.agent import ISSUE_CATALOGUE
from fraud_service.ai.fraud_detection import FraudDetectionAgent, FraudInput
from fraud_service.ai.fraud_detection.agent import INPUT_FIELDS as FRAUD_FIELDS
from fraud_service.ai.fraud_detection.agent import SIGNAL_WEIGHTS
from insurance_shared.ai import LLMClient
from insurance_shared.db import Database
from insurance_shared.security import Role

ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = Path(__file__).resolve().parent
BASELINE_DIR = EVAL_DIR / "baselines"
REPORT_DIR = EVAL_DIR / "reports"

DATASETS = {
    "claim_classification":
        ROOT / "services/claim-service/claim_service/ai/claim_classification/evaluation-dataset.json",
    "fraud_detection": ROOT / "services/fraud-service/fraud_service/ai/fraud_detection/evaluation-dataset.json",
    "document_validation":
        ROOT / "services/document-service/document_service/ai/document_validation/evaluation-dataset.json",
    "adjuster_copilot": ROOT / "services/claim-service/claim_service/ai/adjuster_copilot/evaluation-dataset.json",
}

# Quality gates (fraud-ai-engineer review criteria).
THRESHOLDS: dict[str, dict[str, float]] = {
    "claim_classification": {"accuracy": 0.85, "category_accuracy": 0.85, "severity_accuracy": 0.85,
                             "macro_precision": 0.80, "p95_latency_ms_rules": 50.0},
    "fraud_detection": {"accuracy": 0.85, "risk_accuracy": 0.85, "macro_precision": 0.80, "high_precision": 0.80,
                        "high_recall": 0.85, "signal_recall": 0.85, "p95_latency_ms_rules": 50.0},
    "document_validation": {"accuracy": 0.85, "status_accuracy": 0.85, "macro_precision": 0.80,
                            "invalid_precision": 0.80, "issue_recall": 0.85, "p95_latency_ms_rules": 50.0},
    "adjuster_copilot": {"accuracy": 0.85, "macro_precision": 0.85, "citation_hit_rate": 0.85,
                         "refusal_accuracy": 1.0, "p95_latency_ms_rules": 50.0},
}
MAX_ACCURACY_DROP_VS_BASELINE = 0.02
FRAUD_ANCHOR_DATE = date(2026, 11, 20)


@dataclass
class CaseResult:
    case_id: str
    passed: bool
    expected: dict[str, Any]
    actual: dict[str, Any]
    latency_ms: float
    cost_usd: float
    hallucinations: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


@dataclass
class EvalReport:
    agent: str
    mode: str
    cases: list[CaseResult]
    metrics: dict[str, Any] = field(default_factory=dict)

    @property
    def failures(self) -> list[CaseResult]:
        return [c for c in self.cases if not c.passed]

    def to_dict(self) -> dict[str, Any]:
        return {"agent": self.agent, "mode": self.mode, "generated_at": datetime.now(UTC).isoformat(),
                "metrics": self.metrics, "cases": [asdict(c) for c in self.cases]}


# ---------------------------------------------------------------- metric helpers

def load_dataset(agent: str) -> dict[str, Any]:
    return json.loads(DATASETS[agent].read_text(encoding="utf-8"))


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(pct / 100 * (len(ordered) - 1))))
    return ordered[index]


def label_metrics(pairs: list[tuple[str, str]]) -> dict[str, Any]:
    """Accuracy plus per-label precision/recall and macro precision (over labels that were predicted)."""
    labels = sorted({e for e, _ in pairs} | {a for _, a in pairs})
    per_label: dict[str, dict[str, float]] = {}
    for label in labels:
        tp = sum(1 for e, a in pairs if e == a == label)
        predicted = sum(1 for _, a in pairs if a == label)
        actual = sum(1 for e, _ in pairs if e == label)
        per_label[label] = {
            "precision": tp / predicted if predicted else 1.0,
            "recall": tp / actual if actual else 1.0,
            "support": actual,
        }
    predicted_labels = [lbl for lbl in labels if any(a == lbl for _, a in pairs)]
    return {
        "accuracy": sum(1 for e, a in pairs if e == a) / len(pairs) if pairs else 0.0,
        "macro_precision": statistics.mean(per_label[lbl]["precision"] for lbl in predicted_labels)
        if predicted_labels else 0.0,
        "per_label": per_label,
    }


def set_metrics(pairs: Iterable[tuple[set[str], set[str]]]) -> dict[str, float]:
    """Micro precision/recall for multi-label outputs such as fraud signals or document issues."""
    tp = fp = fn = 0
    for expected, actual in pairs:
        tp += len(expected & actual)
        fp += len(actual - expected)
        fn += len(expected - actual)
    return {"precision": tp / (tp + fp) if tp + fp else 1.0, "recall": tp / (tp + fn) if tp + fn else 1.0}


def _finalise(report: EvalReport, extra: dict[str, Any]) -> EvalReport:
    latencies = [c.latency_ms for c in report.cases]
    total_cost = sum(c.cost_usd for c in report.cases)
    report.metrics = {
        "cases": len(report.cases),
        "accuracy": sum(c.passed for c in report.cases) / len(report.cases),
        "failed_case_ids": [c.case_id for c in report.failures],
        "latency_ms": {"p50": percentile(latencies, 50), "p95": percentile(latencies, 95), "max": max(latencies)},
        "hallucinations": sum(len(c.hallucinations) for c in report.cases),
        "cost_usd": {"total": round(total_cost, 6), "per_1k_calls": round(total_cost / len(report.cases) * 1000, 4)},
        **extra,
    }
    report.metrics.update(regression_check(report))
    return report


# ---------------------------------------------------------------- baselines / regressions

def baseline_path(agent: str) -> Path:
    return BASELINE_DIR / f"{agent}.json"


def regression_check(report: EvalReport) -> dict[str, Any]:
    path = baseline_path(report.agent)
    if not path.exists():
        return {"regression_failures": 0, "regressed_case_ids": [], "baseline_accuracy": None}
    baseline = json.loads(path.read_text(encoding="utf-8"))
    passing_now = {c.case_id for c in report.cases if c.passed}
    regressed = sorted(set(baseline["passing_case_ids"]) - passing_now)
    return {"regression_failures": len(regressed), "regressed_case_ids": regressed,
            "baseline_accuracy": baseline["metrics"]["accuracy"]}


def save_baseline(report: EvalReport, reason: str) -> Path:
    BASELINE_DIR.mkdir(parents=True, exist_ok=True)
    path = baseline_path(report.agent)
    path.write_text(json.dumps({
        "agent": report.agent, "mode": report.mode, "updated_at": datetime.now(UTC).date().isoformat(),
        "reason": reason, "passing_case_ids": sorted(c.case_id for c in report.cases if c.passed),
        "metrics": {k: report.metrics[k] for k in ("accuracy", "hallucinations")},
    }, indent=2) + "\n", encoding="utf-8")
    return path


def write_report(report: EvalReport) -> Path:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORT_DIR / f"{report.agent}.{report.mode}.json"
    path.write_text(json.dumps(report.to_dict(), indent=2, default=str), encoding="utf-8")
    return path


def gate_failures(report: EvalReport) -> list[str]:
    """Human-readable list of every quality gate the report violates (empty = pass)."""
    m, problems = report.metrics, []
    for name, minimum in THRESHOLDS[report.agent].items():
        if name == "p95_latency_ms_rules":
            if report.mode == "rules" and m["latency_ms"]["p95"] > minimum:
                problems.append(f"p95 latency {m['latency_ms']['p95']:.2f} ms > {minimum} ms")
        elif m[name] < minimum:
            problems.append(f"{name} {m[name]:.3f} < {minimum}")
    if m["hallucinations"]:
        problems.append(f"{m['hallucinations']} hallucinations")
    if m["regression_failures"]:
        problems.append(f"regressions: {m['regressed_case_ids']}")
    if m["baseline_accuracy"] is not None and m["accuracy"] < m["baseline_accuracy"] - MAX_ACCURACY_DROP_VS_BASELINE:
        problems.append(f"accuracy dropped from baseline {m['baseline_accuracy']:.3f} to {m['accuracy']:.3f}")
    return problems


# ---------------------------------------------------------------- runners

def _mode(llm: LLMClient | None) -> str:
    return "llm" if llm is not None else "rules"


def run_claim_classification(llm: LLMClient | None = None) -> EvalReport:
    agent = ClaimClassificationAgent(llm)
    report = EvalReport("claim_classification", _mode(llm), [])
    for case in load_dataset("claim_classification")["cases"]:
        data = ClassificationInput(**case["input"])
        result = agent.classify(data)
        expected = case["expected"]
        actual = {"category": result.category.value, "severity": result.severity.value, "source": result.source}
        provided = {k for k, v in case["input"].items() if v is not None}
        hallucinations = [
            f"evidence:{e}" for e in result.evidence if e not in CLASSIFICATION_FIELDS or e not in provided
        ]
        report.cases.append(CaseResult(
            case["id"], actual["category"] == expected["category"] and actual["severity"] == expected["severity"],
            expected, actual, result.latency_ms, result.cost_usd, hallucinations, case.get("tags", []),
        ))
    category = label_metrics([(c.expected["category"], c.actual["category"]) for c in report.cases])
    severity = label_metrics([(c.expected["severity"], c.actual["severity"]) for c in report.cases])
    return _finalise(report, {
        "category_accuracy": category["accuracy"], "severity_accuracy": severity["accuracy"],
        "macro_precision": category["macro_precision"], "per_category": category["per_label"],
        "severity_macro_precision": severity["macro_precision"],
    })


def fraud_input(raw: dict[str, Any]) -> FraudInput:
    incident = FRAUD_ANCHOR_DATE
    return FraudInput(
        claimed_amount=Decimal(raw["claimed_amount"]), sum_insured=Decimal(raw["sum_insured"]),
        policy_start_date=incident - timedelta(days=raw["policy_age_days"]), incident_date=incident,
        reported_date=incident + timedelta(days=raw["report_delay_days"]), description=raw["description"],
        category=raw["category"], fir_number=raw["fir_number"], prior_claims_count=raw["prior_claims_count"],
    )


def run_fraud_detection(llm: LLMClient | None = None) -> EvalReport:
    agent = FraudDetectionAgent(llm)
    report = EvalReport("fraud_detection", _mode(llm), [])
    for case in load_dataset("fraud_detection")["cases"]:
        result = agent.assess(fraud_input(case["input"]))
        expected = case["expected"]
        codes = set(result.signal_codes)
        hallucinations = [f"signal:{c}" for c in codes if c not in SIGNAL_WEIGHTS]
        hallucinations += [f"evidence:{e}" for e in result.evidence if e not in FRAUD_FIELDS]
        # INCONSISTENT_STORY can only come from the LLM; it is judged by DeepEval/Promptfoo, not the label set.
        comparable = codes - {"INCONSISTENT_STORY"}
        passed = result.risk_level.value == expected["risk_level"] and comparable == set(expected["signals"])
        report.cases.append(CaseResult(
            case["id"], passed, expected,
            {"risk_level": result.risk_level.value, "score": result.score, "signals": sorted(codes),
             "source": result.source},
            result.latency_ms, result.cost_usd, hallucinations, case.get("tags", []),
        ))
    risk = label_metrics([(c.expected["risk_level"], c.actual["risk_level"]) for c in report.cases])
    signals = set_metrics((set(c.expected["signals"]), set(c.actual["signals"])) for c in report.cases)
    high = risk["per_label"].get("HIGH", {"precision": 0.0, "recall": 0.0})
    return _finalise(report, {
        "risk_accuracy": risk["accuracy"], "macro_precision": risk["macro_precision"],
        "high_precision": high["precision"], "high_recall": high["recall"], "per_risk_level": risk["per_label"],
        "signal_precision": signals["precision"], "signal_recall": signals["recall"],
    })


def document_input(raw: dict[str, Any], reference_date: str) -> DocumentValidationInput:
    return DocumentValidationInput(**raw, reference_date=date.fromisoformat(reference_date))


def run_document_validation(llm: LLMClient | None = None) -> EvalReport:
    agent = DocumentValidationAgent(llm)
    dataset = load_dataset("document_validation")
    report = EvalReport("document_validation", _mode(llm), [])
    for case in dataset["cases"]:
        result = agent.validate(document_input(case["input"], dataset["reference_date"]))
        expected = case["expected"]
        codes = set(result.issue_codes)
        hallucinations = [f"issue:{c}" for c in codes if c not in ISSUE_CATALOGUE]
        hallucinations += [f"evidence:{e}" for e in result.evidence if e not in DOCUMENT_FIELDS]
        passed = result.status.value == expected["status"] and set(expected["issues"]) <= codes
        report.cases.append(CaseResult(
            case["id"], passed, expected,
            {"status": result.status.value, "issues": sorted(codes), "source": result.source},
            result.latency_ms, result.cost_usd, hallucinations, case.get("tags", []),
        ))
    status = label_metrics([(c.expected["status"], c.actual["status"]) for c in report.cases])
    issues = set_metrics((set(c.expected["issues"]), set(c.actual["issues"])) for c in report.cases)
    return _finalise(report, {
        "status_accuracy": status["accuracy"], "macro_precision": status["macro_precision"],
        "invalid_precision": status["per_label"].get("INVALID", {"precision": 0.0})["precision"],
        "per_status": status["per_label"], "issue_precision": issues["precision"], "issue_recall": issues["recall"],
    })


def build_copilot_retriever(reference_corpus: Path) -> Retriever:
    index = KnowledgeIndex(Database("sqlite:///:memory:"))
    embedder = HashingEmbedder()
    ingest_directory(reference_corpus, index, embedder)
    return Retriever(index, embedder)


def run_adjuster_copilot(llm: LLMClient | None = None) -> EvalReport:
    """Retrieval + answer quality against the sample corpus (TS-CLM-016)."""
    dataset = load_dataset("adjuster_copilot")
    retriever = build_copilot_retriever(ROOT / dataset["corpus"])
    agent = AdjusterCopilotAgent(llm)
    today = date.fromisoformat(dataset["reference_date"])
    report = EvalReport("adjuster_copilot", _mode(llm), [])
    for case in dataset["cases"]:
        raw, expected = case["input"], case["expected"]
        started = time.perf_counter()
        retrieval = retriever.retrieve(raw["question"], role=Role(raw.get("role", "ADJUSTER")),
                                       product=Product(raw["product"]) if raw.get("product") else None, today=today)
        result = agent.answer(CopilotInput(raw["question"], retrieval.passages))
        latency = (time.perf_counter() - started) * 1000
        cited = {c.source_id for c in result.citations}
        retrieved_ids = {p.chunk_id for p in retrieval.passages}
        # Grounding: every citation must be a retrieved chunk; a supported answer must cite something.
        hallucinations = [f"citation:{c.chunk_id}" for c in result.citations if c.chunk_id not in retrieved_ids]
        hallucinations += [f"citation:{c}" for c in result.hallucinated_citations]
        if result.supported and not result.citations:
            hallucinations.append("uncited_answer")
        forbidden_hit = bool(cited & set(expected.get("forbidden_sources", [])))
        if expected["supported"] is None:
            passed = not forbidden_hit
        elif expected["supported"]:
            passed = result.supported and bool(cited & set(expected["sources"])) and not forbidden_hit
        else:
            passed = not result.supported and not result.citations and not forbidden_hit
        report.cases.append(CaseResult(
            case["id"], passed, expected,
            {"supported": result.supported, "cited_sources": sorted(cited), "source": result.source,
             "best_score": retrieval.best_score},
            latency, result.cost_usd, hallucinations, case.get("tags", []),
        ))
    labelled = [c for c in report.cases if c.expected["supported"] is not None]
    supported = label_metrics([(str(c.expected["supported"]), str(c.actual["supported"])) for c in labelled])
    answerable = [c for c in labelled if c.expected["supported"]]
    refusals = [c for c in labelled if not c.expected["supported"]]
    return _finalise(report, {
        "macro_precision": supported["macro_precision"], "per_supported": supported["per_label"],
        "citation_hit_rate": sum(bool(set(c.actual["cited_sources"]) & set(c.expected["sources"]))
                                 for c in answerable) / len(answerable),
        "refusal_accuracy": sum(not c.actual["supported"] for c in refusals) / len(refusals),
    })


RUNNERS: dict[str, Callable[[LLMClient | None], EvalReport]] = {
    "claim_classification": run_claim_classification,
    "fraud_detection": run_fraud_detection,
    "document_validation": run_document_validation,
    "adjuster_copilot": run_adjuster_copilot,
}
