from datetime import timedelta
from decimal import Decimal

from claim_service import application
from insurance_shared.security import Role
from insurance_shared.testing import auth_header, make_token

API = "/api/v1/claims"


def transition(client, headers, claim_id, to_status, reason=None, expected=200):
    response = client.post(f"{API}/{claim_id}/transition", json={"to_status": to_status, "reason": reason},
                           headers=headers)
    assert response.status_code == expected, response.text
    return response.json()


def test_submit_claim(submit, bus, claim_body, customer_id, client, customer_headers):
    """TS-CLM-006 / AC-CLM-001 / BR-CLM-006, BR-CLM-015"""
    claim = submit(claim_body)

    assert claim["status"] == "SUBMITTED"
    assert claim["customer_id"] == customer_id
    assert claim["classification"]["category"] == "COLLISION"
    assert claim["classification"]["severity"] == "MEDIUM"
    assert claim["fraud"] is None  # BR-CLM-017: customers never see fraud data
    [event] = bus.of_type("claim.submitted")
    payload = event.payload
    assert payload["claim_id"] == claim["id"]
    assert payload["sum_insured"] == "600000.00" and payload["claimed_amount"] == "30000.00"
    assert payload["prior_claims_count"] == 0 and "policy_start_date" in payload
    history = client.get(f"{API}/{claim['id']}/history", headers=customer_headers).json()
    assert [(h["from_status"], h["to_status"]) for h in history] == [(None, "SUBMITTED")]


def test_prior_claims_counted(submit, bus, claim_body):
    submit(claim_body)
    submit(claim_body)
    assert bus.of_type("claim.submitted")[-1].payload["prior_claims_count"] == 1


def test_submit_with_inactive_policy(submit, policies, customer_id, claim_body):
    """TS-CLM-007 / AC-CLM-002 / BR-CLM-002"""
    for status in ("EXPIRED", "CANCELLED"):
        claim_body["policy_id"] = policies.add(customer_id, status=status)
        assert submit(claim_body, 422)["error"]["code"] == "POLICY_NOT_ACTIVE"


def test_submit_with_foreign_or_unknown_policy(submit, policies, claim_body):
    """TS-CLM-007 / AC-CLM-003 / BR-CLM-001"""
    claim_body["policy_id"] = policies.add("someone-else")
    assert submit(claim_body, 404)["error"]["code"] == "POLICY_NOT_FOUND"
    claim_body["policy_id"] = "unknown"
    assert submit(claim_body, 404)["error"]["code"] == "POLICY_NOT_FOUND"


def test_submit_when_policy_service_down(submit, policies, claim_body):
    """TS-CLM-007 / AC-CLM-016"""
    policies.down = True
    assert submit(claim_body, 503)["error"]["code"] == "UPSTREAM_UNAVAILABLE"


def test_submit_fir_and_amount_rules(submit, claim_body):
    """AC-CLM-004, AC-CLM-005, AC-CLM-006"""
    claim_body["claimed_amount"] = "50000.01"
    assert submit(claim_body, 422)["error"]["code"] == "FIR_REQUIRED"
    claim_body["claimed_amount"] = "50000.00"
    submit(claim_body)
    claim_body["claimed_amount"] = "600000.01"
    claim_body["fir_number"] = "FIR/1/2026"
    assert submit(claim_body, 422)["error"]["code"] == "AMOUNT_EXCEEDS_SUM_INSURED"
    claim_body["claimed_amount"] = "1000"
    claim_body["incident_date"] = (application.today() + timedelta(days=1)).isoformat()
    assert submit(claim_body, 422)["error"]["code"] == "INCIDENT_IN_FUTURE"
    claim_body["incident_date"] = (application.today() - timedelta(days=150)).isoformat()
    assert submit(claim_body, 422)["error"]["code"] == "INCIDENT_OUTSIDE_POLICY_PERIOD"
    claim_body["description"] = "too short"
    assert submit(claim_body, 422)["error"]["code"] == "VALIDATION_ERROR"


def test_fraud_review_threshold_flag(client, submit, claim_body, adjuster_headers):
    """AC-CLM-007 / BR-CLM-007"""
    claim_body["fir_number"] = "FIR/9/2026"
    claim_body["claimed_amount"] = "99999.99"
    below = submit(claim_body)["id"]
    claim_body["claimed_amount"] = "100000"
    at = submit(claim_body)["id"]
    review = {c: client.get(f"{API}/{c}", headers=adjuster_headers).json()["fraud"]["review_required"]
              for c in (below, at)}
    assert review == {below: False, at: True}


def test_fraud_data_is_staff_only(client, submit, publish, claim_body, customer_headers, adjuster_headers):
    """AC-CLM-018 / BR-CLM-017"""
    claim = submit(claim_body)
    publish("fraud.assessed", {"claim_id": claim["id"], "score": 82, "risk_level": "HIGH", "signals": ["EARLY_CLAIM"]})
    assert client.get(f"{API}/{claim['id']}", headers=customer_headers).json()["fraud"] is None
    assert all(c["fraud"] is None for c in client.get(API, headers=customer_headers).json())
    staff_view = client.get(f"{API}/{claim['id']}", headers=adjuster_headers).json()["fraud"]
    assert staff_view["risk_level"] == "HIGH" and staff_view["signals"] == ["EARLY_CLAIM"]


def test_invalid_transition_and_reason(client, submit, claim_body, adjuster_headers):
    """AC-CLM-008, AC-CLM-012"""
    claim = submit(claim_body)
    error = transition(client, adjuster_headers, claim["id"], "APPROVED", expected=409)
    assert error["error"]["code"] == "INVALID_STATUS_TRANSITION"
    error = transition(client, adjuster_headers, claim["id"], "REJECTED", expected=422)
    assert error["error"]["code"] == "REASON_REQUIRED"


def test_fir_document_approval(client, submit, publish, bus, claim_body, adjuster_headers):
    """TS-CLM-008 / AC-CLM-009, AC-CLM-017 / BR-CLM-010"""
    claim_body.update(claimed_amount="75000", fir_number="FIR/77/2026")
    claim = submit(claim_body)
    transition(client, adjuster_headers, claim["id"], "IN_REVIEW")
    assert transition(client, adjuster_headers, claim["id"], "APPROVED", expected=422)["error"]["code"] == \
        "FIR_DOCUMENT_REQUIRED"

    publish("document.uploaded", {"claim_id": claim["id"], "doc_type": "FIR", "validation_status": "INVALID"})
    assert transition(client, adjuster_headers, claim["id"], "APPROVED", expected=422)["error"]["code"] == \
        "FIR_DOCUMENT_REQUIRED"
    publish("document.uploaded", {"claim_id": claim["id"], "doc_type": "FIR", "validation_status": "NEEDS_REVIEW"})

    approved = transition(client, adjuster_headers, claim["id"], "APPROVED")
    assert approved["status"] == "APPROVED" and approved["has_fir_document"] is True
    closed = transition(client, adjuster_headers, claim["id"], "CLOSED")
    assert closed["status"] == "CLOSED"
    transition(client, adjuster_headers, claim["id"], "IN_REVIEW", expected=409)
    changes = [(e.payload["from_status"], e.payload["to_status"]) for e in bus.of_type("claim.status_changed")]
    assert changes == [("SUBMITTED", "IN_REVIEW"), ("IN_REVIEW", "APPROVED"), ("APPROVED", "CLOSED")]


def test_fraud_pending_then_low_risk_approval(client, submit, publish, claim_body, adjuster_headers):
    """TS-CLM-008 / AC-CLM-010 / BR-CLM-011"""
    claim_body.update(claimed_amount="150000", fir_number="FIR/15/2026")
    claim = submit(claim_body)
    publish("document.uploaded", {"claim_id": claim["id"], "doc_type": "FIR", "validation_status": "VALID"})
    transition(client, adjuster_headers, claim["id"], "IN_REVIEW")
    assert transition(client, adjuster_headers, claim["id"], "APPROVED", expected=422)["error"]["code"] == \
        "FRAUD_ASSESSMENT_PENDING"
    publish("fraud.assessed", {"claim_id": claim["id"], "score": 12, "risk_level": "LOW", "signals": []})
    assert transition(client, adjuster_headers, claim["id"], "APPROVED")["fraud"]["score"] == 12


def test_high_risk_blocks_approval(client, submit, publish, claim_body, adjuster_headers):
    """TS-CLM-008 / AC-CLM-011 / BR-CLM-012"""
    claim = submit(claim_body)
    publish("fraud.assessed", {"claim_id": claim["id"], "score": 82, "risk_level": "HIGH",
                               "signals": ["EARLY_CLAIM", "LATE_REPORTING"]})
    transition(client, adjuster_headers, claim["id"], "IN_REVIEW")
    error = transition(client, adjuster_headers, claim["id"], "APPROVED", expected=422)
    assert error["error"]["code"] == "FRAUD_RISK_HIGH"
    rejected = transition(client, adjuster_headers, claim["id"], "REJECTED", reason="Staged accident suspected")
    assert rejected["fraud"]["review_required"] is True
    assert rejected["fraud"]["signals"] == ["EARLY_CLAIM", "LATE_REPORTING"]


def test_ownership_and_rbac(client, submit, claim_body, customer_headers, adjuster_headers):
    """TS-CLM-010 / AC-CLM-013, AC-CLM-014 / BR-CLM-013, BR-CLM-014"""
    claim = submit(claim_body)
    other = auth_header(make_token(Role.CUSTOMER))

    assert client.get(f"{API}/{claim['id']}", headers=other).status_code == 404
    assert client.get(f"{API}/{claim['id']}/history", headers=other).status_code == 404
    assert client.get(API, headers=other).json() == []
    assert transition(client, customer_headers, claim["id"], "IN_REVIEW", expected=403)["error"]["code"] == \
        "FORBIDDEN"
    assert client.post(API, json=claim_body, headers=adjuster_headers).status_code == 403

    staff_view = client.get(API, params={"status": "SUBMITTED"}, headers=adjuster_headers).json()
    assert [c["id"] for c in staff_view] == [claim["id"]]
    assert Decimal(client.get(f"{API}/{claim['id']}", headers=customer_headers).json()["claimed_amount"]) == 30000
