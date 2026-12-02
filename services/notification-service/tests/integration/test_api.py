from insurance_shared.security import Role
from insurance_shared.testing import auth_header, make_token

API = "/api/v1/notifications"


def test_registration_then_claim_flow(client, emit, sender, customer_id, customer_headers, caplog):
    """TS-NOT-003 / AC-NOT-001, AC-NOT-002 / BR-NOT-001, BR-NOT-002, BR-NOT-008"""
    emit("customer.registered", {"customer_id": customer_id, "email": "asha@example.com", "full_name": "Asha"})
    emit("claim.status_changed", {"customer_id": customer_id, "claim_number": "CLM-1", "from_status": "IN_REVIEW",
                                  "to_status": "APPROVED", "reason": None})

    notifications = client.get(API, headers=customer_headers).json()
    assert sorted((n["channel"], n["status"]) for n in notifications) == \
        sorted([("IN_APP", "SENT"), ("EMAIL", "SENT")] * 2)
    assert {n["subject"] for n in notifications} == {"Welcome to SecureDrive Insurance, Asha",
                                                     "Claim CLM-1 is now approved"}
    assert [s for _, s in sender.sent] == ["Welcome to SecureDrive Insurance, Asha", "Claim CLM-1 is now approved"]
    assert "asha@example.com" not in caplog.text


def test_email_skipped_without_contact(client, emit, customer_id, customer_headers):
    """TS-NOT-003 / AC-NOT-003"""
    emit("policy.purchased", {"customer_id": customer_id, "policy_number": "POL-1", "start_date": "2026-12-01",
                              "end_date": "2027-11-30", "premium": "18000.00"})
    statuses = {n["channel"]: n["status"] for n in client.get(API, headers=customer_headers).json()}
    assert statuses == {"IN_APP": "SENT", "EMAIL": "SKIPPED"}


def test_fraud_alerts_are_staff_only(client, emit, customer_id, customer_headers):
    """TS-NOT-002 / AC-NOT-004 / BR-NOT-003"""
    emit("fraud.assessed", {"customer_id": customer_id, "claim_id": "c1", "score": 80, "risk_level": "HIGH",
                            "signals": ["EARLY_CLAIM"]})
    emit("fraud.assessed", {"customer_id": customer_id, "claim_id": "c2", "score": 5, "risk_level": "LOW",
                            "signals": []})
    assert client.get(API, headers=customer_headers).json() == []
    staff = client.get(API, headers=auth_header(make_token(Role.ADJUSTER))).json()
    assert [(n["channel"], n["recipient_id"]) for n in staff] == [("STAFF_ALERT", "fraud-team")]


def test_invalid_document_notification(client, emit, customer_id, customer_headers):
    """AC-NOT-005"""
    emit("document.uploaded", {"customer_id": customer_id, "claim_id": "c1", "document_id": "d1",
                               "doc_type": "FIR", "validation_status": "INVALID", "issues": ["DOC_TYPE_MISMATCH"]})
    [notification] = client.get(API, headers=customer_headers).json()
    assert notification["channel"] == "IN_APP" and notification["subject"].startswith("Action needed")


def test_email_failure_is_recorded(client, emit, sender, customer_id, customer_headers):
    """TS-NOT-004 / AC-NOT-006 / BR-NOT-005"""
    emit("customer.registered", {"customer_id": customer_id, "email": "asha@example.com", "full_name": "Asha"})
    sender.fail = True
    emit("claim.submitted", {"customer_id": customer_id, "claim_number": "CLM-2", "claimed_amount": "100.00"})
    claim_notes = [n for n in client.get(API, headers=customer_headers).json() if n["event_type"] == "claim.submitted"]
    assert {n["channel"]: n["status"] for n in claim_notes} == {"IN_APP": "SENT", "EMAIL": "FAILED"}


def test_duplicate_events(client, emit, customer_id, customer_headers):
    """TS-NOT-005 / AC-NOT-007 / BR-NOT-006"""
    payload = {"customer_id": customer_id, "claim_number": "CLM-3", "claimed_amount": "100.00"}
    emit("claim.submitted", payload, event_id="dup-1")
    emit("claim.submitted", payload, event_id="dup-1")
    assert len(client.get(API, headers=customer_headers).json()) == 2  # IN_APP + EMAIL, once


def test_mark_read_and_ownership(client, emit, customer_id, customer_headers):
    """TS-NOT-006 / AC-NOT-008, AC-NOT-009 / BR-NOT-007"""
    emit("claim.submitted", {"customer_id": customer_id, "claim_number": "CLM-4", "claimed_amount": "100.00"})
    in_app = next(n for n in client.get(API, headers=customer_headers).json() if n["channel"] == "IN_APP")

    other = auth_header(make_token(Role.CUSTOMER))
    forbidden = client.post(f"{API}/{in_app['id']}/read", headers=other)
    assert forbidden.status_code == 404 and forbidden.json()["error"]["code"] == "NOTIFICATION_NOT_FOUND"

    read = client.post(f"{API}/{in_app['id']}/read", headers=customer_headers).json()
    assert read["read_at"] is not None
    again = client.post(f"{API}/{in_app['id']}/read", headers=customer_headers).json()
    assert again["read_at"] == read["read_at"]
    unread = client.get(API, params={"unread_only": True}, headers=customer_headers).json()
    assert in_app["id"] not in [n["id"] for n in unread]
