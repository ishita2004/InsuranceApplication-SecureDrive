"""Claim lifecycle state machine and approval guards (context/insurance-domain.md). Pure Python (AR-02)."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from insurance_shared.errors import BusinessRuleViolation, ConflictError


class ClaimStatus(StrEnum):
    SUBMITTED = "SUBMITTED"
    IN_REVIEW = "IN_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CLOSED = "CLOSED"


class RiskLevel(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


ALLOWED_TRANSITIONS: dict[ClaimStatus, frozenset[ClaimStatus]] = {
    ClaimStatus.SUBMITTED: frozenset({ClaimStatus.IN_REVIEW, ClaimStatus.REJECTED}),
    ClaimStatus.IN_REVIEW: frozenset({ClaimStatus.APPROVED, ClaimStatus.REJECTED}),
    ClaimStatus.APPROVED: frozenset({ClaimStatus.CLOSED}),
    ClaimStatus.REJECTED: frozenset({ClaimStatus.CLOSED}),
    ClaimStatus.CLOSED: frozenset(),
}


@dataclass(frozen=True)
class ApprovalFacts:
    claimed_amount: Decimal
    fir_required_above: Decimal
    has_fir_document: bool
    fraud_review_required: bool
    fraud_score: int | None
    fraud_risk_level: RiskLevel | None


def ensure_transition_allowed(current: ClaimStatus, target: ClaimStatus) -> None:
    # BR-CLM-008 / BR-05
    if target not in ALLOWED_TRANSITIONS[current]:
        raise ConflictError(
            f"Cannot move claim from {current} to {target}",
            code="INVALID_STATUS_TRANSITION",
            details={"from": current.value, "to": target.value,
                     "allowed": sorted(s.value for s in ALLOWED_TRANSITIONS[current])},
        )


def ensure_reason_present(target: ClaimStatus, reason: str | None) -> None:
    # BR-CLM-009
    if target == ClaimStatus.REJECTED and not (reason and reason.strip()):
        raise BusinessRuleViolation("A reason is required to reject a claim", code="REASON_REQUIRED")


def ensure_approvable(facts: ApprovalFacts) -> None:
    # BR-CLM-010 / BR-02: FIR document for large claims.
    if facts.claimed_amount > facts.fir_required_above and not facts.has_fir_document:
        raise BusinessRuleViolation(
            "An FIR document must be uploaded before approving this claim", code="FIR_DOCUMENT_REQUIRED"
        )
    # BR-CLM-012 / BR-04: HIGH fraud risk blocks approval.
    if facts.fraud_risk_level == RiskLevel.HIGH:
        raise BusinessRuleViolation("Claim has HIGH fraud risk and cannot be approved", code="FRAUD_RISK_HIGH")
    # BR-CLM-011 / BR-04: fraud assessment required above threshold.
    if facts.fraud_review_required and facts.fraud_score is None:
        raise BusinessRuleViolation("Fraud assessment is still pending", code="FRAUD_ASSESSMENT_PENDING")
