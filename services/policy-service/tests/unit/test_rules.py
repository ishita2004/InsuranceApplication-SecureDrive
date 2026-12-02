from datetime import date
from decimal import Decimal

import pytest

from insurance_shared.errors import BusinessRuleViolation, ConflictError
from policy_service.domain.rules import (
    CoverageType,
    PolicyStatus,
    VehicleType,
    calculate_premium,
    effective_status,
    ensure_cancellable,
    ensure_valid_start_date,
    renewal_term,
    term_end,
)

TODAY = date(2026, 12, 1)


@pytest.mark.parametrize(
    ("sum_insured", "coverage", "vehicle_type", "year", "expected"),
    [
        ("600000", CoverageType.COMPREHENSIVE, VehicleType.CAR, 2024, "18000.00"),       # AC-POL-001
        ("600000", CoverageType.THIRD_PARTY, VehicleType.CAR, 2024, "9000.00"),
        ("600000", CoverageType.COMPREHENSIVE, VehicleType.CAR, 2023, "18000.00"),       # age 3 → 1.00
        ("600000", CoverageType.COMPREHENSIVE, VehicleType.CAR, 2022, "20700.00"),       # age 4 → 1.15
        ("600000", CoverageType.COMPREHENSIVE, VehicleType.CAR, 2019, "20700.00"),       # age 7 → 1.15
        ("600000", CoverageType.COMPREHENSIVE, VehicleType.CAR, 2018, "23400.00"),       # age 8 → 1.30
        ("100000", CoverageType.COMPREHENSIVE, VehicleType.TWO_WHEELER, 2024, "1800.00"),
        ("50000", CoverageType.THIRD_PARTY, VehicleType.TWO_WHEELER, 2024, "1000.00"),   # minimum premium
        ("333333.33", CoverageType.COMPREHENSIVE, VehicleType.CAR, 2024, "10000.00"),    # half-up rounding
    ],
)
def test_premium_formula(sum_insured, coverage, vehicle_type, year, expected):
    """TS-POL-001 / BR-POL-004"""
    assert calculate_premium(Decimal(sum_insured), coverage, vehicle_type, year, TODAY).premium == Decimal(expected)


def test_premium_breakdown_exposed():
    quote = calculate_premium(Decimal("600000"), CoverageType.COMPREHENSIVE, VehicleType.CAR, 2010, TODAY)
    factors = (quote.base_rate, quote.age_factor, quote.type_factor)
    assert factors == (Decimal("0.030"), Decimal("1.30"), Decimal("1.00"))


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (date(2026, 12, 1), date(2027, 11, 30)),
        (date(2027, 1, 1), date(2027, 12, 31)),
        (date(2028, 2, 29), date(2029, 2, 27)),  # leap day
    ],
)
def test_term_end_date(start, end):
    """TS-POL-002 / BR-POL-001"""
    assert term_end(start) == end


@pytest.mark.parametrize(
    ("start", "valid"),
    [(date(2026, 12, 1), True), (date(2026, 11, 30), False), (date(2027, 1, 30), True), (date(2027, 1, 31), False)],
)
def test_start_date_window(start, valid):
    """TS-POL-003 / BR-POL-002: today .. today+60 inclusive."""
    if valid:
        ensure_valid_start_date(start, TODAY)
    else:
        with pytest.raises(BusinessRuleViolation) as exc:
            ensure_valid_start_date(start, TODAY)
        assert exc.value.code == "INVALID_START_DATE"


def test_effective_status():
    """TS-POL-004 / BR-POL-005: end date today is still ACTIVE; one day later EXPIRED."""
    assert effective_status(PolicyStatus.ACTIVE, TODAY, TODAY) == PolicyStatus.ACTIVE
    assert effective_status(PolicyStatus.ACTIVE, date(2026, 11, 30), TODAY) == PolicyStatus.EXPIRED
    assert effective_status(PolicyStatus.CANCELLED, date(2020, 1, 1), TODAY) == PolicyStatus.CANCELLED


@pytest.mark.parametrize("status", [PolicyStatus.EXPIRED, PolicyStatus.CANCELLED])
def test_only_active_can_be_cancelled(status):
    """BR-POL-006"""
    with pytest.raises(ConflictError) as exc:
        ensure_cancellable(status)
    assert exc.value.code == "POLICY_NOT_ACTIVE"
    ensure_cancellable(PolicyStatus.ACTIVE)


def test_renewal_cancelled_is_never_allowed():
    """TS-POL-005 / BR-POL-007 / BR-03"""
    with pytest.raises(ConflictError) as exc:
        renewal_term(PolicyStatus.CANCELLED, date(2026, 12, 10), TODAY)
    assert exc.value.code == "POLICY_CANCELLED_NOT_RENEWABLE"


def test_renewal_window_boundaries():
    """TS-POL-005 / BR-POL-008: exactly 30 days before end is allowed; 31 is not."""
    assert renewal_term(PolicyStatus.ACTIVE, date(2026, 12, 31), TODAY) == (date(2027, 1, 1), date(2027, 12, 31))
    with pytest.raises(ConflictError) as exc:
        renewal_term(PolicyStatus.ACTIVE, date(2027, 1, 1), TODAY)
    assert exc.value.code == "RENEWAL_WINDOW_NOT_OPEN"


def test_renewal_expired_starts_today():
    """TS-POL-005 / BR-POL-009"""
    assert renewal_term(PolicyStatus.EXPIRED, date(2025, 1, 1), TODAY) == (TODAY, date(2027, 11, 30))
