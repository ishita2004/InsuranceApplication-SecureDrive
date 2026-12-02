"""Claim Classification Agent — see agent.md in this folder.

Rules engine first (deterministic, zero cost, CI baseline). Optional Claude path when an LLM client is injected;
any LLM failure, refusal or ungrounded output falls back to the rules result.
"""

import logging
import re
import time
from decimal import Decimal
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field

from insurance_shared.ai import LLMClient, load_prompt_sections

logger = logging.getLogger(__name__)

PROMPT_PATH = Path(__file__).with_name("prompt.md")
HIGH_SEVERITY_AMOUNT = Decimal("200000")
LOW_SEVERITY_AMOUNT = Decimal("25000")


class ClaimCategory(StrEnum):
    COLLISION = "COLLISION"
    THEFT = "THEFT"
    FIRE = "FIRE"
    NATURAL_DISASTER = "NATURAL_DISASTER"
    VANDALISM = "VANDALISM"
    GLASS_DAMAGE = "GLASS_DAMAGE"
    THIRD_PARTY_LIABILITY = "THIRD_PARTY_LIABILITY"
    OTHER = "OTHER"


class Severity(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class ClassificationInput(BaseModel):
    description: str
    claimed_amount: Decimal
    incident_location: str | None = None


INPUT_FIELDS = frozenset(ClassificationInput.model_fields)


class LLMClassification(BaseModel):
    """Schema Claude must return (structured output)."""

    category: ClaimCategory
    severity: Severity
    confidence: float = Field(ge=0, le=1)
    evidence: list[str]
    rationale: str = Field(max_length=300)


class ClassificationResult(BaseModel):
    category: ClaimCategory
    severity: Severity
    confidence: float
    evidence: list[str]
    rationale: str
    source: str
    latency_ms: float = 0.0
    cost_usd: float = 0.0


# Keyword lexicon: (regex, weight). Higher weight = more specific signal.
LEXICON: dict[ClaimCategory, list[tuple[str, int]]] = {
    ClaimCategory.THEFT: [
        (r"\bstol(e|en)\b", 3), (r"\btheft\b", 3), (r"\bthie(f|ves)\b", 3), (r"\bmissing\b", 2),
        (r"\bsnatch", 2), (r"\bburglar", 3), (r"\bbroke into\b", 2), (r"\bcar[- ]?jack", 3),
    ],
    ClaimCategory.FIRE: [
        (r"\bfire\b", 3), (r"\bcaught fire\b", 4), (r"\bburn(t|ed|ing)?\b", 3), (r"\bflames?\b", 3),
        (r"\bshort[- ]circuit\b", 2), (r"\bgutted\b", 3), (r"\bsmoke\b", 1), (r"\bexplo(de|sion)\b", 2),
    ],
    ClaimCategory.NATURAL_DISASTER: [
        (r"\bflood(ed|ing|s)?\b", 4), (r"\bcyclone\b", 4), (r"\bearthquake\b", 4), (r"\blandslide\b", 4),
        (r"\bhail(storm)?\b", 3), (r"\bstorm\b", 3), (r"\bwaterlogg", 3), (r"\bsubmerged\b", 3),
        (r"\bheavy rain", 2), (r"\bmonsoon\b", 2), (r"\blightning\b", 3), (r"\bfalling tree\b|\btree fell\b", 2),
    ],
    ClaimCategory.VANDALISM: [
        (r"\bvandal", 4), (r"\bscratch(ed)? (with|by) (a )?key", 3), (r"\bkeyed\b", 3), (r"\bmob\b", 3),
        (r"\briot", 3), (r"\bdeliberately\b", 2), (r"\bslashed\b", 3), (r"\bmiscreants?\b", 3),
        (r"\bgraffiti\b", 3), (r"\bpelted\b", 2), (r"\bprotest", 2),
    ],
    ClaimCategory.GLASS_DAMAGE: [
        (r"\bwind ?(shield|screen)\b", 3), (r"\bglass\b", 2), (r"\bside mirror\b", 1),
        (r"\b(rear|front) window\b", 2), (r"\bcrack(ed)?\b", 1), (r"\bshatter(ed)?\b", 2),
    ],
    ClaimCategory.THIRD_PARTY_LIABILITY: [
        (r"\bpedestrian\b", 4), (r"\bthird[- ]party\b", 4), (r"\b(injured|injury|injuries)\b", 2),
        (r"\b(his|her|their|other person'?s|another person'?s) (car|vehicle|bike|scooter|shop|wall|property)\b", 2),
        (r"\bcyclist\b", 3), (r"\bhospital", 1), (r"\bcompensation\b", 2), (r"\bclaimant\b", 1),
    ],
    ClaimCategory.COLLISION: [
        (r"\bcollid(e|ed|ing)\b|\bcollision\b", 3), (r"\bhit\b", 2), (r"\brear[- ]ended\b", 3),
        (r"\bcrash(ed)?\b", 3), (r"\baccident\b", 2), (r"\bbumper\b", 1), (r"\bdent(ed|s)?\b", 1),
        (r"\bskid(ded)?\b", 2), (r"\boverturn(ed)?\b", 2), (r"\brammed\b", 2), (r"\bpole\b|\bdivider\b", 1),
    ],
}

# When scores tie, the more specific / higher-impact category wins.
PRIORITY = [
    ClaimCategory.THEFT, ClaimCategory.FIRE, ClaimCategory.NATURAL_DISASTER, ClaimCategory.THIRD_PARTY_LIABILITY,
    ClaimCategory.VANDALISM, ClaimCategory.GLASS_DAMAGE, ClaimCategory.COLLISION,
]

SEVERE_TERMS = re.compile(
    r"\btotal(led|ed)? loss\b|\btotall?ed\b|\bwrite[- ]off\b|\bcompletely (burnt|destroyed|gutted)\b|"
    r"\bfatal\b|\bdied\b|\bdeath\b|\bhospitali[sz]ed\b|\b(taken|rushed|admitted) to (the )?hospital\b|"
    r"\bseriously injured\b|\bbeyond repair\b",
    re.IGNORECASE,
)


def _scores(text: str) -> dict[ClaimCategory, int]:
    lowered = text.lower()
    return {
        category: sum(weight for pattern, weight in patterns if re.search(pattern, lowered))
        for category, patterns in LEXICON.items()
    }


def rules_classify(data: ClassificationInput) -> ClassificationResult:
    scores = _scores(data.description)
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], PRIORITY.index(kv[0])))
    (top, top_score), (_, second_score) = ranked[0], ranked[1]
    category = top if top_score > 0 else ClaimCategory.OTHER

    severe_language = bool(SEVERE_TERMS.search(data.description))
    if data.claimed_amount >= HIGH_SEVERITY_AMOUNT or severe_language or category == ClaimCategory.THEFT:
        severity = Severity.HIGH
    elif data.claimed_amount < LOW_SEVERITY_AMOUNT:
        severity = Severity.LOW
    else:
        severity = Severity.MEDIUM

    confidence = 0.4 if top_score == 0 else min(0.95, 0.55 + 0.08 * top_score - 0.05 * second_score)
    rationale = (
        f"keyword score {top_score} for {category.value}; severity from amount ₹{data.claimed_amount:,.0f}"
        + (" and severe-impact language" if severe_language else "")
    )
    evidence = ["description", "claimed_amount"]
    return ClassificationResult(
        category=category, severity=severity, confidence=round(max(confidence, 0.3), 2),
        evidence=evidence, rationale=rationale, source="rules",
    )


class ClaimClassificationAgent:
    def __init__(self, llm: LLMClient | None = None) -> None:
        self.llm = llm
        self._prompt = load_prompt_sections(PROMPT_PATH) if llm else {}

    def classify(self, data: ClassificationInput) -> ClassificationResult:
        started = time.perf_counter()
        baseline = rules_classify(data)
        result = self._llm_classify(data, baseline) if self.llm else baseline
        result.latency_ms = round((time.perf_counter() - started) * 1000, 3)
        logger.info("ai.claim_classified", extra={
            "category": result.category.value, "severity": result.severity.value, "source": result.source,
            "latency_ms": result.latency_ms,
        })
        return result

    def _llm_classify(self, data: ClassificationInput, baseline: ClassificationResult) -> ClassificationResult:
        if self.llm is None:
            return baseline
        user = self._prompt["user template"].format(
            claimed_amount=data.claimed_amount, incident_location=data.incident_location or "unknown",
            description=data.description.replace("</claim_description>", ""),
        )
        response = self.llm.structured(self._prompt["system"], user, LLMClassification)
        output = response.output
        cost = response.usage.cost_usd(response.model)
        if not response.ok or output is None or not set(output.evidence) <= INPUT_FIELDS:
            logger.warning("ai.fallback", extra={"agent": "claim_classification", "refused": response.refused,
                                                 "error": response.error})
            baseline.cost_usd = cost
            return baseline
        severity = output.severity
        if data.claimed_amount >= HIGH_SEVERITY_AMOUNT:
            severity = Severity.HIGH  # deterministic floor: large amounts are always HIGH
        return ClassificationResult(
            category=output.category, severity=severity, confidence=output.confidence, evidence=output.evidence,
            rationale=output.rationale, source="llm", cost_usd=cost,
        )
