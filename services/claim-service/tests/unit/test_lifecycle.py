from decimal import Decimal

import pytest

from claim_service.domain.lifecycle import (
    ALLOWED_TRANSITIONS,
    ApprovalFacts,
    ClaimStatus,
    RiskLevel,
    ensure_approvable,
    ensure_reason_present,
    ensure_transition_allowed,
)
from insurance_shared.errors import BusinessRuleViolation, ConflictError

VALID = {
    (ClaimStatus.SUBMITTED, ClaimStatus.IN_REVIEW), (ClaimStatus.SUBMITTED, ClaimStatus.REJECTED),
    (ClaimStatus.IN_REVIEW, ClaimStatus.APPROVED), (ClaimStatus.IN_REVIEW, ClaimStatus.REJECTED),
    (ClaimStatus.APPROVED, ClaimStatus.CLOSED), (ClaimStatus.REJECTED, ClaimStatus.CLOSED),
}


@pytest.mark.parametrize("current", list(ClaimStatus))
@pytest.mark.parametrize("target", list(ClaimStatus))
def test_transition_matrix(current, target):
    """TS-CLM-001 / BR-CLM-008: exactly the six lifecycle edges are allowed."""
    if (current, target) in VALID:
        ensure_transition_allowed(current, target)
    else:
        with pytest.raises(ConflictError) as exc:
            ensure_transition_allowed(current, target)
        assert exc.value.code == "INVALID_STATUS_TRANSITION"


def test_closed_is_terminal():
    assert ALLOWED_TRANSITIONS[ClaimStatus.CLOSED] == frozenset()


@pytest.mark.parametrize("reason", [None, "", "   "])
def test_reject_requires_reason(reason):
    """BR-CLM-009"""
    with pytest.raises(BusinessRuleViolation) as exc:
        ensure_reason_present(ClaimStatus.REJECTED, reason)
    assert exc.value.code == "REASON_REQUIRED"
    ensure_reason_present(ClaimStatus.IN_REVIEW, None)


def facts(**overrides) -> ApprovalFacts:
    base = dict(claimed_amount=Decimal("30000"), fir_required_above=Decimal("50000"), has_fir_document=False,
                fraud_review_required=False, fraud_score=None, fraud_risk_level=None)
    base.update(overrides)
    return ApprovalFacts(**base)


def test_approval_guards_fir_document():
    """TS-CLM-002 / BR-CLM-010: > ₹50,000 needs FIR document; exactly ₹50,000 does not."""
    ensure_approvable(facts(claimed_amount=Decimal("50000.00")))
    with pytest.raises(BusinessRuleViolation) as exc:
        ensure_approvable(facts(claimed_amount=Decimal("50000.01")))
    assert exc.value.code == "FIR_DOCUMENT_REQUIRED"
    ensure_approvable(facts(claimed_amount=Decimal("50000.01"), has_fir_document=True))


def test_approval_guards_fraud_pending():
    """TS-CLM-002 / BR-CLM-011"""
    with pytest.raises(BusinessRuleViolation) as exc:
        ensure_approvable(facts(fraud_review_required=True))
    assert exc.value.code == "FRAUD_ASSESSMENT_PENDING"
    ensure_approvable(facts(fraud_review_required=True, fraud_score=12, fraud_risk_level=RiskLevel.LOW))


def test_approval_guards_high_risk():
    """TS-CLM-002 / BR-CLM-012"""
    with pytest.raises(BusinessRuleViolation) as exc:
        ensure_approvable(facts(fraud_score=80, fraud_risk_level=RiskLevel.HIGH))
    assert exc.value.code == "FRAUD_RISK_HIGH"
