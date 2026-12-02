import pytest

from notification_service.domain.templates import FRAUD_TEAM, TEMPLATES, Channel, render

C = "cust-1"
PAYLOADS = {
    "customer.registered": {"customer_id": C, "email": "a@b.com", "full_name": "Asha"},
    "policy.purchased": {"customer_id": C, "policy_number": "POL-1", "start_date": "2026-12-01",
                         "end_date": "2027-11-30", "premium": "18000.00"},
    "policy.cancelled": {"customer_id": C, "policy_number": "POL-1", "reason": "Sold"},
    "policy.renewed": {"customer_id": C, "policy_number": "POL-1", "end_date": "2028-11-30", "premium": "17000.00"},
    "claim.submitted": {"customer_id": C, "claim_number": "CLM-1", "claimed_amount": "30000.00"},
    "claim.status_changed": {"customer_id": C, "claim_number": "CLM-1", "from_status": "IN_REVIEW",
                             "to_status": "REJECTED", "reason": "Not covered"},
}


@pytest.mark.parametrize("event_type", list(PAYLOADS))
def test_customer_events_render_in_app_and_email(event_type):
    """TS-NOT-001 / BR-NOT-001"""
    messages = render(event_type, PAYLOADS[event_type])
    assert [m.channel for m in messages] == [Channel.IN_APP, Channel.EMAIL]
    assert all(m.recipient_id == C and m.subject for m in messages)


def test_status_change_message():
    [in_app, _] = render("claim.status_changed", PAYLOADS["claim.status_changed"])
    assert in_app.subject == "Claim CLM-1 is now rejected"
    assert "Reason: Not covered." in in_app.body


def test_document_uploaded_is_in_app_only():
    """BR-NOT-004"""
    ok = render("document.uploaded", {"customer_id": C, "doc_type": "FIR", "validation_status": "VALID"})
    bad = render("document.uploaded", {"customer_id": C, "doc_type": "FIR", "validation_status": "INVALID"})
    assert [m.channel for m in ok] == [Channel.IN_APP] and [m.channel for m in bad] == [Channel.IN_APP]
    assert bad[0].subject.startswith("Action needed")


def test_fraud_high_alerts_staff_only():
    """TS-NOT-002 / BR-NOT-003"""
    [alert] = render("fraud.assessed", {"customer_id": C, "claim_id": "c1", "score": 75, "risk_level": "HIGH",
                                        "signals": ["EARLY_CLAIM"]})
    assert alert.recipient_id == FRAUD_TEAM and alert.channel == Channel.STAFF_ALERT


@pytest.mark.parametrize("risk", ["LOW", "MEDIUM"])
def test_fraud_low_medium_create_nothing(risk):
    assert render("fraud.assessed", {"customer_id": C, "claim_id": "c1", "score": 10, "risk_level": risk}) == []


def test_unknown_event_ignored_and_catalogue_complete():
    assert render("something.else", {}) == []
    assert set(TEMPLATES) == {*PAYLOADS, "document.uploaded", "fraud.assessed"}


@pytest.mark.parametrize(("value", "text"), [
    ("185000.00", "₹1,85,000"), ("14000", "₹14,000"), ("999", "₹999"), ("1000000", "₹10,00,000"),
    ("185000.5", "₹1,85,000.50"), ("12345678.9", "₹1,23,45,678.90"),
])
def test_inr_uses_indian_grouping(value, text):
    """BR-NOT-009"""
    from notification_service.domain.templates import inr

    assert inr(value) == text


def test_messages_are_human_readable():
    """BR-NOT-009"""
    [msg, _] = render("claim.submitted", {**PAYLOADS["claim.submitted"], "claimed_amount": "185000.00"})
    assert "₹1,85,000" in msg.body
    [status, _] = render("claim.status_changed", {**PAYLOADS["claim.status_changed"], "from_status": "SUBMITTED",
                                                   "to_status": "IN_REVIEW", "reason": None})
    assert status.subject == "Claim CLM-1 is now in review" and "from submitted to in review" in status.body
    [policy, _] = render("policy.purchased", PAYLOADS["policy.purchased"])
    assert "1 Dec 2026" in policy.body and "₹18,000" in policy.body
    [doc] = render("document.uploaded", {"customer_id": C, "doc_type": "REPAIR_ESTIMATE", "validation_status": "VALID"})
    assert doc.body == "We received your Repair estimate document."
