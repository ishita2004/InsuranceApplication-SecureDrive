"""Pure policy rules (specs/business-rules.md). No framework imports (AR-02)."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from insurance_shared.errors import BusinessRuleViolation, ConflictError


class PolicyStatus(StrEnum):
    ACTIVE = "ACTIVE"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class CoverageType(StrEnum):
    COMPREHENSIVE = "COMPREHENSIVE"
    THIRD_PARTY = "THIRD_PARTY"


class VehicleType(StrEnum):
    CAR = "CAR"
    TWO_WHEELER = "TWO_WHEELER"


BASE_RATES = {CoverageType.COMPREHENSIVE: Decimal("0.030"), CoverageType.THIRD_PARTY: Decimal("0.015")}
TYPE_FACTORS = {VehicleType.CAR: Decimal("1.00"), VehicleType.TWO_WHEELER: Decimal("0.60")}
MINIMUM_PREMIUM = Decimal("1000.00")
MAX_START_DAYS_AHEAD = 60
RENEWAL_WINDOW_DAYS = 30
CENTS = Decimal("0.01")


@dataclass(frozen=True)
class PremiumQuote:
    premium: Decimal
    base_rate: Decimal
    age_factor: Decimal
    type_factor: Decimal


def age_factor(vehicle_year: int, on_date: date) -> Decimal:
    age = max(0, on_date.year - vehicle_year)
    if age <= 3:
        return Decimal("1.00")
    if age <= 7:
        return Decimal("1.15")
    return Decimal("1.30")


def calculate_premium(
    sum_insured: Decimal, coverage: CoverageType, vehicle_type: VehicleType, vehicle_year: int, on_date: date
) -> PremiumQuote:
    # BR-POL-004
    base = BASE_RATES[coverage]
    age = age_factor(vehicle_year, on_date)
    kind = TYPE_FACTORS[vehicle_type]
    raw = (sum_insured * base * age * kind).quantize(CENTS, rounding=ROUND_HALF_UP)
    return PremiumQuote(max(raw, MINIMUM_PREMIUM), base, age, kind)


def add_one_year(day: date) -> date:
    try:
        return day.replace(year=day.year + 1)
    except ValueError:  # 29 February
        return day.replace(year=day.year + 1, day=28)


def term_end(start: date) -> date:
    # BR-POL-001: 12-month term, inclusive of start date.
    return add_one_year(start) - timedelta(days=1)


def ensure_valid_start_date(start: date, today: date) -> None:
    # BR-POL-002
    if start < today or start > today + timedelta(days=MAX_START_DAYS_AHEAD):
        raise BusinessRuleViolation(
            f"start_date must be between today and {MAX_START_DAYS_AHEAD} days ahead", code="INVALID_START_DATE"
        )


def effective_status(status: PolicyStatus, end_date: date, today: date) -> PolicyStatus:
    # BR-POL-005 / BR-08
    if status == PolicyStatus.ACTIVE and today > end_date:
        return PolicyStatus.EXPIRED
    return status


def ensure_cancellable(status: PolicyStatus) -> None:
    # BR-POL-006 / BR-09
    if status != PolicyStatus.ACTIVE:
        raise ConflictError("Only active policies can be cancelled", code="POLICY_NOT_ACTIVE")


def renewal_term(status: PolicyStatus, end_date: date, today: date) -> tuple[date, date]:
    """Returns the (start, end) of the renewed term or raises when renewal is not allowed."""
    if status == PolicyStatus.CANCELLED:
        # BR-POL-007 / BR-03
        raise ConflictError("Cancelled policies cannot be renewed", code="POLICY_CANCELLED_NOT_RENEWABLE")
    if status == PolicyStatus.EXPIRED:
        # BR-POL-009
        return today, term_end(today)
    # BR-POL-008
    if (end_date - today).days > RENEWAL_WINDOW_DAYS:
        raise ConflictError(
            f"Renewal opens {RENEWAL_WINDOW_DAYS} days before the end date", code="RENEWAL_WINDOW_NOT_OPEN"
        )
    new_start = end_date + timedelta(days=1)
    return new_start, term_end(new_start)
