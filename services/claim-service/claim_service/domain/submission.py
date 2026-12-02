"""Claim submission rules (BR-CLM-002 … BR-CLM-007). Pure Python (AR-02)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from insurance_shared.errors import BusinessRuleViolation


@dataclass(frozen=True)
class PolicySnapshot:
    policy_id: str
    policy_number: str
    customer_id: str
    status: str
    sum_insured: Decimal
    start_date: date
    end_date: date


def validate_submission(
    policy: PolicySnapshot,
    *,
    incident_date: date,
    claimed_amount: Decimal,
    fir_number: str | None,
    fir_required_above: Decimal,
    today: date,
) -> None:
    # BR-CLM-002 / BR-01
    if policy.status != "ACTIVE":
        raise BusinessRuleViolation(
            "Claims require an active policy", code="POLICY_NOT_ACTIVE", details={"policy_status": policy.status}
        )
    # BR-CLM-003 / BR-06
    if claimed_amount <= 0 or claimed_amount > policy.sum_insured:
        raise BusinessRuleViolation(
            "Claimed amount must be positive and not exceed the sum insured",
            code="AMOUNT_EXCEEDS_SUM_INSURED", details={"sum_insured": str(policy.sum_insured)},
        )
    # BR-CLM-004 / BR-07
    if incident_date > today:
        raise BusinessRuleViolation("Incident date cannot be in the future", code="INCIDENT_IN_FUTURE")
    if not policy.start_date <= incident_date <= policy.end_date:
        raise BusinessRuleViolation(
            "Incident date is outside the policy period", code="INCIDENT_OUTSIDE_POLICY_PERIOD"
        )
    # BR-CLM-005 / BR-02: strictly above the limit requires an FIR number.
    if claimed_amount > fir_required_above and not (fir_number and fir_number.strip()):
        raise BusinessRuleViolation(
            f"Claims above ₹{fir_required_above:,.0f} require an FIR number", code="FIR_REQUIRED"
        )


def fraud_review_required(claimed_amount: Decimal, threshold: Decimal) -> bool:
    # BR-CLM-007 / BR-04: at or above the configurable threshold.
    return claimed_amount >= threshold
