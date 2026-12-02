import uuid

from sqlalchemy import func, select

from claim_service.models import Claim, ProcessedEvent


def test_duplicate_fraud_event_applied_once(app, submit, publish, claim_body):
    """TS-CLM-009 / AC-CLM-015 / BR-CLM-016"""
    claim = submit(claim_body)
    event_id = str(uuid.uuid4())
    publish("fraud.assessed", {"claim_id": claim["id"], "score": 40, "risk_level": "MEDIUM", "signals": ["A"]},
            event_id=event_id)
    # A redelivery with the same event_id but different content must be ignored.
    publish("fraud.assessed", {"claim_id": claim["id"], "score": 99, "risk_level": "HIGH", "signals": ["B"]},
            event_id=event_id)

    with app.state.db.session() as session:
        stored = session.get(Claim, claim["id"])
        assert (stored.fraud_score, stored.fraud_risk_level) == (40, "MEDIUM")
        assert session.scalar(select(func.count()).select_from(ProcessedEvent)) == 1


def test_events_for_unknown_claims_are_ignored(app, publish):
    publish("fraud.assessed", {"claim_id": "missing", "score": 10, "risk_level": "LOW", "signals": []})
    publish("document.uploaded", {"claim_id": "missing", "doc_type": "FIR", "validation_status": "VALID"})
    with app.state.db.session() as session:
        assert session.scalar(select(func.count()).select_from(Claim)) == 0


def test_non_fir_document_does_not_set_flag(app, submit, publish, claim_body):
    claim = submit(claim_body)
    publish("document.uploaded", {"claim_id": claim["id"], "doc_type": "PHOTO", "validation_status": "VALID"})
    with app.state.db.session() as session:
        assert session.get(Claim, claim["id"]).has_fir_document is False
