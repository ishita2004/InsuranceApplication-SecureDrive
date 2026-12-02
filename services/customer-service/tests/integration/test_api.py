from datetime import UTC, datetime, timedelta

import jwt

from customer_service.models import Customer
from insurance_shared.config import DEV_JWT_SECRET
from insurance_shared.testing import auth_header, make_token

API = "/api/v1"


def test_register_creates_customer_and_publishes_event(client, bus, registration, caplog):
    """TS-CUS-001, TS-CUS-014 / AC-CUS-001 / BR-CUS-010"""
    response = client.post(f"{API}/auth/register", json=registration)

    assert response.status_code == 201
    body = response.json()
    assert body["role"] == "CUSTOMER"
    assert body["email"] == "asha@example.com"
    assert "password" not in body and "password_hash" not in body
    events = bus.of_type("customer.registered")
    assert len(events) == 1
    assert events[0].payload["customer_id"] == body["id"]
    assert events[0].producer == "customer-service"
    assert "StrongPass123" not in caplog.text


def test_register_duplicate_email_case_insensitive(client, registration):
    """TS-CUS-002 / AC-CUS-002 / BR-CUS-001"""
    assert client.post(f"{API}/auth/register", json=registration).status_code == 201
    registration["email"] = "ASHA@example.com"
    response = client.post(f"{API}/auth/register", json=registration)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"


def test_register_weak_password(client, registration):
    """AC-CUS-003"""
    registration["password"] = "password1"
    response = client.post(f"{API}/auth/register", json=registration)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "WEAK_PASSWORD"


def test_register_underage(client, registration):
    """AC-CUS-004"""
    registration["date_of_birth"] = (datetime.now(UTC).date() - timedelta(days=17 * 365)).isoformat()
    response = client.post(f"{API}/auth/register", json=registration)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "UNDERAGE_CUSTOMER"


def test_register_rejects_role_field(client, registration):
    """TS-CUS-012 / AC-CUS-014 / BR-CUS-004: mass assignment of role is impossible."""
    registration["role"] = "ADMIN"
    response = client.post(f"{API}/auth/register", json=registration)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_validation_error_does_not_echo_input(client, registration):
    registration["phone"] = "not-a-phone"
    response = client.post(f"{API}/auth/register", json=registration)
    assert response.status_code == 422
    assert "StrongPass123" not in response.text


def test_login_returns_valid_jwt(client, registration):
    """TS-CUS-005 / AC-CUS-005"""
    customer_id = client.post(f"{API}/auth/register", json=registration).json()["id"]
    response = client.post(f"{API}/auth/login", json={"email": "Asha@Example.com", "password": "StrongPass123"})

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer" and body["role"] == "CUSTOMER" and body["expires_in"] == 3600
    claims = jwt.decode(body["access_token"], DEV_JWT_SECRET, algorithms=["HS256"], issuer="insurance-platform")
    assert claims["sub"] == customer_id and claims["role"] == "CUSTOMER" and "exp" in claims and "jti" in claims


def test_login_failures_are_indistinguishable(client, registration):
    """TS-CUS-006 / AC-CUS-006 / BR-CUS-005"""
    client.post(f"{API}/auth/register", json=registration)
    wrong_password = client.post(f"{API}/auth/login", json={"email": "asha@example.com", "password": "Nope12345A"})
    unknown_email = client.post(f"{API}/auth/login", json={"email": "who@example.com", "password": "Nope12345A"})
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json()["error"] == unknown_email.json()["error"]
    assert wrong_password.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_get_and_update_profile(client, registration, login):
    """TS-CUS-007 / AC-CUS-007, AC-CUS-008 / BR-CUS-008"""
    client.post(f"{API}/auth/register", json=registration)
    token = login("asha@example.com", "StrongPass123")

    me = client.get(f"{API}/customers/me", headers=auth_header(token))
    assert me.status_code == 200 and me.json()["full_name"] == "Asha Rao"

    updated = client.put(f"{API}/customers/me", json={"phone": "+919900000000"}, headers=auth_header(token))
    assert updated.status_code == 200
    assert updated.json()["phone"] == "+919900000000"
    assert updated.json()["updated_at"] >= me.json()["updated_at"]


def test_update_profile_rejects_empty_and_email_change(client, registration, login):
    client.post(f"{API}/auth/register", json=registration)
    token = login("asha@example.com", "StrongPass123")
    assert client.put(f"{API}/customers/me", json={}, headers=auth_header(token)).status_code == 422
    assert client.put(f"{API}/customers/me", json={"email": "x@y.com"}, headers=auth_header(token)).status_code == 422


def test_requires_valid_token(client):
    """TS-CUS-008 / AC-CUS-009"""
    assert client.get(f"{API}/customers/me").status_code == 401
    tampered = make_token(secret="another-secret-entirely-0123456789")
    assert client.get(f"{API}/customers/me", headers=auth_header(tampered)).status_code == 401
    expired = make_token(expires_minutes=-1)
    response = client.get(f"{API}/customers/me", headers=auth_header(expired))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_staff_creation_rbac(client, registration, login, admin_credentials):
    """TS-CUS-009 / AC-CUS-010, AC-CUS-011 / BR-CUS-004"""
    customer_id = client.post(f"{API}/auth/register", json=registration).json()["id"]
    customer_token = login("asha@example.com", "StrongPass123")
    staff = {"email": "adj@insurer.test", "password": "AdjusterPass1", "full_name": "Ravi Adjuster",
             "phone": "9876543210", "role": "ADJUSTER"}

    forbidden = client.post(f"{API}/admin/staff", json=staff, headers=auth_header(customer_token))
    assert forbidden.status_code == 403
    assert client.get(f"{API}/customers/{customer_id}", headers=auth_header(customer_token)).status_code == 403

    admin_token = login(*admin_credentials)
    created = client.post(f"{API}/admin/staff", json=staff, headers=auth_header(admin_token))
    assert created.status_code == 201 and created.json()["role"] == "ADJUSTER"

    adjuster_token = login("adj@insurer.test", "AdjusterPass1")
    viewed = client.get(f"{API}/customers/{customer_id}", headers=auth_header(adjuster_token))
    assert viewed.status_code == 200 and viewed.json()["email"] == "asha@example.com"
    missing = client.get(f"{API}/customers/does-not-exist", headers=auth_header(adjuster_token))
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "CUSTOMER_NOT_FOUND"


def test_bootstrap_admin(client, admin_credentials):
    """TS-CUS-010 / AC-CUS-012 / BR-CUS-009"""
    email, password = admin_credentials
    response = client.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200 and response.json()["role"] == "ADMIN"


def test_disabled_account_cannot_login(client, app, registration):
    """TS-CUS-011 / AC-CUS-013 / BR-CUS-006"""
    customer_id = client.post(f"{API}/auth/register", json=registration).json()["id"]
    with app.state.db.session() as session:
        session.get(Customer, customer_id).is_active = False
    response = client.post(f"{API}/auth/login", json={"email": "asha@example.com", "password": "StrongPass123"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ACCOUNT_DISABLED"


def test_health_and_ready_and_correlation_id(client):
    assert client.get("/health").json() == {"status": "ok", "service": "customer-service"}
    response = client.get("/ready", headers={"X-Correlation-ID": "abc-123"})
    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] == "abc-123"
