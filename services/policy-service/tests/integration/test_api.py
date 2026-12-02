from datetime import timedelta
from decimal import Decimal

from policy_service import application
from policy_service.models import Policy

API = "/api/v1/policies"


def _buy(client, headers, body) -> dict:
    response = client.post(API, json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _set_end_date(app, policy_id: str, days_from_today: int) -> None:
    with app.state.db.session() as session:
        policy = session.get(Policy, policy_id)
        policy.end_date = application.today() + timedelta(days=days_from_today)


def test_quote(client, customer_headers, purchase_body):
    """AC-POL-001"""
    response = client.post(f"{API}/quote", json=purchase_body, headers=customer_headers)
    assert response.status_code == 200
    assert Decimal(response.json()["premium"]) == Decimal("18000.00")


def test_purchase_policy(client, bus, customer_headers, customer_id, purchase_body):
    """TS-POL-006 / AC-POL-002 / BR-POL-001, BR-POL-012"""
    policy = _buy(client, customer_headers, purchase_body)

    assert policy["status"] == "ACTIVE"
    assert policy["customer_id"] == customer_id
    assert policy["vehicle"]["registration_number"] == "MH12AB1234"
    assert policy["policy_number"].startswith("POL-")
    assert Decimal(policy["premium"]) == Decimal("18000.00")
    assert policy["start_date"] == application.today().isoformat()
    [event] = bus.of_type("policy.purchased")
    assert event.payload["policy_id"] == policy["id"] and event.payload["premium"] == "18000.00"


def test_purchase_validation(client, customer_headers, purchase_body):
    """AC-POL-004"""
    purchase_body["start_date"] = (application.today() - timedelta(days=1)).isoformat()
    response = client.post(API, json=purchase_body, headers=customer_headers)
    assert response.status_code == 422 and response.json()["error"]["code"] == "INVALID_START_DATE"

    purchase_body["start_date"] = None
    purchase_body["vehicle"]["registration_number"] = "INVALID!"
    assert client.post(API, json=purchase_body, headers=customer_headers).status_code == 422
    purchase_body["vehicle"]["registration_number"] = "MH12AB1234"
    purchase_body["sum_insured"] = "5000"
    assert client.post(API, json=purchase_body, headers=customer_headers).status_code == 422


def test_duplicate_vehicle_rejected(client, app, customer_headers, purchase_body):
    """TS-POL-007 / AC-POL-003 / BR-POL-003"""
    first = _buy(client, customer_headers, purchase_body)
    response = client.post(API, json=purchase_body, headers=customer_headers)
    assert response.status_code == 409 and response.json()["error"]["code"] == "VEHICLE_ALREADY_INSURED"

    _set_end_date(app, first["id"], -1)  # once expired, the vehicle can be insured again
    _buy(client, customer_headers, purchase_body)


def test_policy_expires_on_read(client, app, customer_headers, purchase_body):
    """TS-POL-008 / AC-POL-005 / BR-POL-005"""
    policy = _buy(client, customer_headers, purchase_body)
    _set_end_date(app, policy["id"], -1)
    assert client.get(f"{API}/{policy['id']}", headers=customer_headers).json()["status"] == "EXPIRED"
    expired = client.get(API, params={"status": "EXPIRED"}, headers=customer_headers).json()
    assert [p["id"] for p in expired] == [policy["id"]]
    assert client.get(API, params={"status": "ACTIVE"}, headers=customer_headers).json() == []


def test_cancel_then_renew_is_rejected(client, bus, customer_headers, purchase_body):
    """TS-POL-009 / AC-POL-006, AC-POL-007, AC-POL-008 / BR-POL-006, BR-POL-007"""
    policy = _buy(client, customer_headers, purchase_body)

    cancelled = client.post(f"{API}/{policy['id']}/cancel", json={"reason": "Sold the car"}, headers=customer_headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED" and cancelled.json()["cancelled_at"] is not None
    assert bus.of_type("policy.cancelled")[0].payload["reason"] == "Sold the car"

    again = client.post(f"{API}/{policy['id']}/cancel", json={"reason": "again"}, headers=customer_headers)
    assert again.status_code == 409 and again.json()["error"]["code"] == "POLICY_NOT_ACTIVE"

    renew = client.post(f"{API}/{policy['id']}/renew", headers=customer_headers)
    assert renew.status_code == 409 and renew.json()["error"]["code"] == "POLICY_CANCELLED_NOT_RENEWABLE"


def test_renewal_within_window(client, app, bus, customer_headers, purchase_body):
    """TS-POL-010 / AC-POL-009 / BR-POL-008, BR-POL-010"""
    policy = _buy(client, customer_headers, purchase_body)
    _set_end_date(app, policy["id"], 10)
    renewed = client.post(f"{API}/{policy['id']}/renew", headers=customer_headers)
    assert renewed.status_code == 200
    body = renewed.json()
    assert body["renewal_count"] == 1 and body["status"] == "ACTIVE"
    assert body["end_date"] == application.term_end(application.today() + timedelta(days=11)).isoformat()
    assert len(bus.of_type("policy.renewed")) == 1


def test_renewal_outside_window(client, customer_headers, purchase_body):
    """TS-POL-010 / AC-POL-010"""
    policy = _buy(client, customer_headers, purchase_body)
    response = client.post(f"{API}/{policy['id']}/renew", headers=customer_headers)
    assert response.status_code == 409 and response.json()["error"]["code"] == "RENEWAL_WINDOW_NOT_OPEN"


def test_renewal_of_expired_policy(client, app, customer_headers, purchase_body):
    """TS-POL-010 / AC-POL-011 / BR-POL-009"""
    policy = _buy(client, customer_headers, purchase_body)
    _set_end_date(app, policy["id"], -5)
    body = client.post(f"{API}/{policy['id']}/renew", headers=customer_headers).json()
    assert body["status"] == "ACTIVE"
    assert body["start_date"] == application.today().isoformat()


def test_ownership_and_rbac(
    client, customer_headers, other_customer_headers, adjuster_headers, admin_headers, purchase_body
):
    """TS-POL-011 / AC-POL-012, AC-POL-013 / BR-POL-011"""
    policy = _buy(client, customer_headers, purchase_body)

    foreign = client.get(f"{API}/{policy['id']}", headers=other_customer_headers)
    assert foreign.status_code == 404 and foreign.json()["error"]["code"] == "POLICY_NOT_FOUND"
    assert client.get(API, headers=other_customer_headers).json() == []
    assert client.post(f"{API}/{policy['id']}/renew", headers=other_customer_headers).status_code == 404

    assert len(client.get(API, headers=adjuster_headers).json()) == 1
    assert client.get(f"{API}/{policy['id']}", headers=adjuster_headers).status_code == 200
    assert client.post(API, json=purchase_body, headers=adjuster_headers).status_code == 403
    adjuster_cancel = client.post(f"{API}/{policy['id']}/cancel", json={"reason": "fraud"}, headers=adjuster_headers)
    assert adjuster_cancel.status_code == 403

    admin_cancel = client.post(f"{API}/{policy['id']}/cancel", json={"reason": "Non-payment"}, headers=admin_headers)
    assert admin_cancel.status_code == 200
    assert client.get(API).status_code == 401
