from datetime import date

import pytest

from customer_service.domain.rules import age_on, ensure_adult, ensure_strong_password, normalize_email
from insurance_shared.errors import BusinessRuleViolation
from insurance_shared.security import hash_password, verify_password


@pytest.mark.parametrize("password", ["Short1A", "alllowercase123", "ALLUPPERCASE123", "NoDigitsHere!", ""])
def test_password_policy_rejects_weak(password):
    """TS-CUS-003 / BR-CUS-002"""
    with pytest.raises(BusinessRuleViolation) as exc:
        ensure_strong_password(password)
    assert exc.value.code == "WEAK_PASSWORD"


@pytest.mark.parametrize("password", ["StrongPass123", "Abcdefghi1"])
def test_password_policy(password):
    """TS-CUS-003 / BR-CUS-002: exactly 10 characters with all classes is accepted."""
    ensure_strong_password(password)


def test_age_boundary():
    """TS-CUS-004 / BR-CUS-003: 18th birthday today is allowed, one day earlier is not."""
    today = date(2026, 12, 1)
    ensure_adult(date(2008, 12, 1), today)
    with pytest.raises(BusinessRuleViolation) as exc:
        ensure_adult(date(2008, 12, 2), today)
    assert exc.value.code == "UNDERAGE_CUSTOMER"


def test_future_date_of_birth_rejected():
    with pytest.raises(BusinessRuleViolation):
        ensure_adult(date(2030, 1, 1), date(2026, 12, 1))


def test_age_on_leap_day_birthday():
    assert age_on(date(2008, 2, 29), date(2026, 2, 28)) == 17
    assert age_on(date(2008, 2, 29), date(2026, 3, 1)) == 18


def test_normalize_email():
    """BR-CUS-001"""
    assert normalize_email("  Asha@Example.COM ") == "asha@example.com"


def test_password_hashing():
    """TS-CUS-013 / BR-CUS-007"""
    encoded = hash_password("StrongPass123")
    assert encoded.startswith("pbkdf2_sha256$")
    assert "StrongPass123" not in encoded
    assert verify_password("StrongPass123", encoded)
    assert not verify_password("WrongPass123", encoded)
    assert hash_password("StrongPass123") != encoded  # salted
    assert not verify_password("x", "garbage")
