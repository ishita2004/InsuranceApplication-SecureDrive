from datetime import date
from decimal import Decimal

import pytest

from claim_service.domain.submission import PolicySnapshot, fraud_review_required, validate_submission
from insurance_shared.errors import BusinessRuleViolation

TODAY = date(2026, 12, 1)
LIMIT = Decimal("50000")


def policy(status: str = "ACTIVE") -> PolicySnapshot:
    return PolicySnapshot("p1", "POL-1", "c1", status, Decimal("600000"), date(2026, 1, 1), date(2026, 12, 31))


def check(pol: PolicySnapshot = None, incident: date = date(2026, 11, 20), amount: str = "30000",
          fir: str | None = None) -> None:
    validate_submission(pol or policy(), incident_date=incident, claimed_amount=Decimal(amount), fir_number=fir,
                        fir_required_above=LIMIT, today=TODAY)


def expect(code: str, **kwargs) -> None:
    with pytest.raises(BusinessRuleViolation) as exc:
        check(**kwargs)
    assert exc.value.code == code


@pytest.mark.parametrize("status", ["EXPIRED", "CANCELLED"])
def test_policy_must_be_active(status):
    """TS-CLM-003 / BR-CLM-002 / BR-01"""
    expect("POLICY_NOT_ACTIVE", pol=policy(status))


def test_fir_boundary():
    """TS-CLM-003 / BR-CLM-005 / BR-02: ₹50,000.00 ok without FIR, ₹50,000.01 not."""
    check(amount="50000.00")
    expect("FIR_REQUIRED", amount="50000.01")
    expect("FIR_REQUIRED", amount="75000", fir="  ")
    check(amount="50000.01", fir="FIR/123/2026")


def test_amount_limits():
    """BR-CLM-003 / BR-06"""
    check(amount="600000", fir="FIR-1")
    expect("AMOUNT_EXCEEDS_SUM_INSURED", amount="600000.01", fir="FIR-1")
    expect("AMOUNT_EXCEEDS_SUM_INSURED", amount="0")


def test_incident_dates():
    """BR-CLM-004 / BR-07"""
    check(incident=TODAY)
    check(incident=date(2026, 1, 1))
    expect("INCIDENT_IN_FUTURE", incident=date(2026, 12, 2))
    expect("INCIDENT_OUTSIDE_POLICY_PERIOD", incident=date(2025, 12, 31))


@pytest.mark.parametrize(("amount", "required"), [("99999.99", False), ("100000", True), ("250000", True)])
def test_fraud_review_threshold(amount, required):
    """TS-CLM-004 / BR-CLM-007 / BR-04"""
    assert fraud_review_required(Decimal(amount), Decimal("100000")) is required
