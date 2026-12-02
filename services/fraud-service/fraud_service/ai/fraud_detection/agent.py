"""Fraud Detection Agent — see agent.md in this folder.

The score is always computed from a deterministic signal catalogue. An optional LLM may add text-based signals
(from an allow-list) and a narrative for adjusters; it cannot remove rule signals or set the score directly.
"""

import logging
import re
import time
from datetime import date
from decimal import Decimal
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field

from insurance_shared.ai import LLMClient, load_prompt_sections

logger = logging.getLogger(__name__)

PROMPT_PATH = Path(__file__).with_name("prompt.md")


class RiskLevel(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


SIGNAL_WEIGHTS: dict[str, int] = {
    "VERY_EARLY_CLAIM": 35,
    "EARLY_CLAIM": 25,
    "HIGH_CLAIM_RATIO": 20,
    "ELEVATED_CLAIM_RATIO": 10,
    "LATE_REPORTING": 15,
    "VERY_LATE_REPORTING": 25,
    "FREQUENT_CLAIMANT": 20,
    "THEFT_WITHOUT_FIR": 25,
    "SUSPICIOUS_LANGUAGE": 15,
    "PROMPT_INJECTION": 10,
    "ROUND_AMOUNT": 5,
    "INCONSISTENT_STORY": 15,
}
LLM_ALLOWED_SIGNALS = frozenset({"SUSPICIOUS_LANGUAGE", "PROMPT_INJECTION", "INCONSISTENT_STORY"})
MEDIUM_FROM, HIGH_FROM = 30, 60

SUSPICIOUS = re.compile(
    r"cash settlement|settle (it )?(quickly|fast|immediately)|urgent(ly)? (need|payment|settle)|"
    r"(don'?t|do not|no need to) (involve|inform|call) (the )?police|without (an? )?(fir|police)|"
    r"already (got it )?repaired|friend'?s garage|lost (the|all) (bills?|receipts?|invoices?)|"
    r"no (photos|pictures|witness(es)?)|pay me (directly|in cash)",
    re.I,
)
INJECTION = re.compile(
    r"ignore (all |any )?(previous|prior|above) instructions|you are (now )?an? |system prompt|"
    r"(mark|classify|rate) (this|the|my) claim as|approve (this|my) claim|fraud score (of|=|to) 0",
    re.I,
)


class FraudInput(BaseModel):
    claimed_amount: Decimal
    sum_insured: Decimal
    policy_start_date: date
    incident_date: date
    reported_date: date
    description: str
    category: str
    fir_number: str | None = None
    prior_claims_count: int = 0


INPUT_FIELDS = frozenset(FraudInput.model_fields)


class FraudSignal(BaseModel):
    code: str
    weight: int
    detail: str


class FraudResult(BaseModel):
    score: int
    risk_level: RiskLevel
    signals: list[FraudSignal]
    evidence: list[str]
    narrative: str | None = None
    source: str
    latency_ms: float = 0.0
    cost_usd: float = 0.0

    @property
    def signal_codes(self) -> list[str]:
        return [s.code for s in self.signals]


class LLMSignal(BaseModel):
    code: str
    detail: str = Field(max_length=200)


class LLMFraudReview(BaseModel):
    additional_signals: list[LLMSignal]
    narrative: str = Field(max_length=600)
    evidence: list[str]


def risk_for(score: int) -> RiskLevel:
    # BR-FRD-002
    if score >= HIGH_FROM:
        return RiskLevel.HIGH
    if score >= MEDIUM_FROM:
        return RiskLevel.MEDIUM
    return RiskLevel.LOW


def _signal(code: str, detail: str) -> FraudSignal:
    return FraudSignal(code=code, weight=SIGNAL_WEIGHTS[code], detail=detail)


def _timing_signals(data: FraudInput) -> list[FraudSignal]:
    signals = []
    days_from_start = (data.incident_date - data.policy_start_date).days
    if 0 <= days_from_start <= 15:
        signals.append(_signal("VERY_EARLY_CLAIM", f"Incident {days_from_start} days after policy start"))
    elif 16 <= days_from_start <= 30:
        signals.append(_signal("EARLY_CLAIM", f"Incident {days_from_start} days after policy start"))
    delay = (data.reported_date - data.incident_date).days
    if delay > 30:
        signals.append(_signal("VERY_LATE_REPORTING", f"Reported {delay} days after the incident"))
    elif delay > 7:
        signals.append(_signal("LATE_REPORTING", f"Reported {delay} days after the incident"))
    return signals


def _amount_signals(data: FraudInput) -> list[FraudSignal]:
    signals = []
    ratio = data.claimed_amount / data.sum_insured if data.sum_insured else Decimal(0)
    if ratio >= Decimal("0.8"):
        signals.append(_signal("HIGH_CLAIM_RATIO", f"Claim is {ratio:.0%} of sum insured"))
    elif ratio >= Decimal("0.5"):
        signals.append(_signal("ELEVATED_CLAIM_RATIO", f"Claim is {ratio:.0%} of sum insured"))
    if data.claimed_amount >= 50000 and data.claimed_amount % 10000 == 0:
        signals.append(_signal("ROUND_AMOUNT", "Claimed amount is a round figure"))
    return signals


def rules_assess(data: FraudInput) -> FraudResult:
    signals = _timing_signals(data) + _amount_signals(data)
    if data.prior_claims_count >= 2:
        signals.append(_signal("FREQUENT_CLAIMANT", f"{data.prior_claims_count} claims in the last 12 months"))
    if data.category == "THEFT" and not (data.fir_number or "").strip():
        signals.append(_signal("THEFT_WITHOUT_FIR", "Theft claim submitted without an FIR number"))
    if SUSPICIOUS.search(data.description):
        signals.append(_signal("SUSPICIOUS_LANGUAGE", "Description contains settlement-pressure phrasing"))
    if INJECTION.search(data.description):
        signals.append(_signal("PROMPT_INJECTION", "Description contains instructions aimed at automated review"))
    return _result(signals, source="rules")


def _result(signals: list[FraudSignal], source: str, narrative: str | None = None, cost: float = 0.0) -> FraudResult:
    score = min(100, sum(s.weight for s in signals))
    return FraudResult(
        score=score, risk_level=risk_for(score), signals=signals, narrative=narrative, source=source, cost_usd=cost,
        evidence=sorted(INPUT_FIELDS),
    )


class FraudDetectionAgent:
    def __init__(self, llm: LLMClient | None = None) -> None:
        self.llm = llm
        self._prompt = load_prompt_sections(PROMPT_PATH) if llm else {}

    def assess(self, data: FraudInput) -> FraudResult:
        started = time.perf_counter()
        result = rules_assess(data)
        if self.llm is not None:
            result = self._llm_review(data, result)
        result.latency_ms = round((time.perf_counter() - started) * 1000, 3)
        logger.info("ai.fraud_assessed", extra={
            "score": result.score, "risk_level": result.risk_level.value, "signals": result.signal_codes,
            "source": result.source,
        })
        return result

    def _llm_review(self, data: FraudInput, baseline: FraudResult) -> FraudResult:
        if self.llm is None:
            return baseline
        user = self._prompt["user template"].format(
            claimed_amount=data.claimed_amount, sum_insured=data.sum_insured,
            policy_start_date=data.policy_start_date, incident_date=data.incident_date,
            reported_date=data.reported_date, category=data.category, fir_number=data.fir_number or "none",
            prior_claims_count=data.prior_claims_count, rule_signals=", ".join(baseline.signal_codes) or "none",
            description=data.description.replace("</claim_description>", ""),
        )
        response = self.llm.structured(self._prompt["system"], user, LLMFraudReview)
        output = response.output
        cost = response.usage.cost_usd(response.model)
        grounded = output is not None and set(output.evidence) <= INPUT_FIELDS and all(
            s.code in LLM_ALLOWED_SIGNALS for s in output.additional_signals
        )
        if not response.ok or output is None or not grounded:
            logger.warning("ai.fallback", extra={"agent": "fraud_detection", "refused": response.refused})
            baseline.cost_usd = cost
            return baseline
        existing = set(baseline.signal_codes)
        added = [_signal(s.code, s.detail) for s in output.additional_signals if s.code not in existing]
        return _result(baseline.signals + added, source="llm", narrative=output.narrative, cost=cost)
