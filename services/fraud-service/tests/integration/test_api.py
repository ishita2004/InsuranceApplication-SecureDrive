from insurance_shared.security import Role
from insurance_shared.testing import auth_header, make_token

API = "/api/v1/fraud"


def test_claim_submitted_is_assessed(client, bus, submit_event, claim_payload, adjuster_headers):
    """TS-FRD-004 / AC-FRD-001, AC-FRD-002 / BR-FRD-001, BR-FRD-003"""
    clean = claim_payload()
    risky = claim_payload(policy_age_days=5, report_delay_days=20, amount="540000.50")
    submit_event(clean)
    submit_event(risky)

    low = client.get(f"{API}/assessments/{clean['claim_id']}", headers=adjuster_headers).json()
    assert low["risk_level"] == "LOW" and low["score"] < 30 and low["trigger"] == "EVENT"
    high = client.get(f"{API}/assessments/{risky['claim_id']}", headers=adjuster_headers).json()
    assert high["risk_level"] == "HIGH" and high["score"] == 70
    assert [s["code"] for s in high["signals"]] == ["VERY_EARLY_CLAIM", "LATE_REPORTING", "HIGH_CLAIM_RATIO"]

    published = bus.of_type("fraud.assessed")
    assert [e.payload["risk_level"] for e in published] == ["LOW", "HIGH"]
    assert published[1].payload["customer_id"] == risky["customer_id"]
    assert published[1].payload["signals"] == ["VERY_EARLY_CLAIM", "LATE_REPORTING", "HIGH_CLAIM_RATIO"]


def test_theft_without_fir(client, submit_event, claim_payload, adjuster_headers):
    """AC-FRD-003"""
    payload = claim_payload(category="THEFT", description="My car was stolen from outside my office building.")
    submit_event(payload)
    assessment = client.get(f"{API}/assessments/{payload['claim_id']}", headers=adjuster_headers).json()
    assert "THEFT_WITHOUT_FIR" in [s["code"] for s in assessment["signals"]]


def test_duplicate_event_is_ignored(client, bus, submit_event, claim_payload, adjuster_headers):
    """TS-FRD-005 / AC-FRD-004"""
    payload = claim_payload()
    submit_event(payload, event_id="same-event")
    submit_event(payload, event_id="same-event")
    history = client.get(f"{API}/assessments/{payload['claim_id']}/history", headers=adjuster_headers).json()
    assert len(history) == 1 and len(bus.of_type("fraud.assessed")) == 1


def test_manual_analysis(client, bus, submit_event, claim_payload, adjuster_headers):
    """TS-FRD-006 / AC-FRD-005, AC-FRD-006 / BR-FRD-004"""
    payload = claim_payload()
    submit_event(payload)
    response = client.post(f"{API}/analyze", json={"claim_id": payload["claim_id"]}, headers=adjuster_headers)
    assert response.status_code == 201 and response.json()["trigger"] == "MANUAL"
    history = client.get(f"{API}/assessments/{payload['claim_id']}/history", headers=adjuster_headers).json()
    assert [a["trigger"] for a in history] == ["EVENT", "MANUAL"]
    assert len(bus.of_type("fraud.assessed")) == 2

    missing = client.post(f"{API}/analyze", json={"claim_id": "unknown"}, headers=adjuster_headers)
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "CLAIM_FACTS_NOT_FOUND"
    none = client.get(f"{API}/assessments/unknown", headers=adjuster_headers)
    assert none.status_code == 404 and none.json()["error"]["code"] == "ASSESSMENT_NOT_FOUND"


def test_customers_are_forbidden(client, submit_event, claim_payload):
    """TS-FRD-007 / AC-FRD-007 / BR-FRD-005"""
    payload = claim_payload()
    submit_event(payload)
    customer = auth_header(make_token(Role.CUSTOMER, subject=payload["customer_id"]))
    assert client.get(f"{API}/assessments/{payload['claim_id']}", headers=customer).status_code == 403
    assert client.post(f"{API}/analyze", json={"claim_id": payload["claim_id"]}, headers=customer).status_code == 403
    assert client.get(f"{API}/assessments/{payload['claim_id']}").status_code == 401
