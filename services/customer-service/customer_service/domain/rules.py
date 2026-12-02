"""Pure business rules for customers (specs/business-rules.md). No framework imports (AR-02)."""

from datetime import date

from insurance_shared.errors import BusinessRuleViolation
from insurance_shared.security import is_strong_password

MINIMUM_AGE_YEARS = 18


def normalize_email(email: str) -> str:
    # BR-CUS-001: uniqueness is case-insensitive, so emails are stored lower-case.
    return email.strip().lower()


def ensure_strong_password(password: str) -> None:
    # BR-CUS-002
    if not is_strong_password(password):
        raise BusinessRuleViolation(
            "Password must be at least 10 characters and contain upper-case, lower-case and a digit",
            code="WEAK_PASSWORD",
        )


def age_on(date_of_birth: date, today: date) -> int:
    years = today.year - date_of_birth.year
    if (today.month, today.day) < (date_of_birth.month, date_of_birth.day):
        years -= 1
    return years


def ensure_adult(date_of_birth: date, today: date) -> None:
    # BR-CUS-003
    if date_of_birth > today or age_on(date_of_birth, today) < MINIMUM_AGE_YEARS:
        raise BusinessRuleViolation("Customer must be at least 18 years old", code="UNDERAGE_CUSTOMER")
