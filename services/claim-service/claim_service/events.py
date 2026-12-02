"""Event consumers for claim-service (BR-CLM-012, BR-CLM-016)."""

import logging
from collections.abc import Callable

from claim_service import repository
from claim_service.domain.lifecycle import RiskLevel
from claim_service.models import ProcessedEvent
from insurance_shared.db import Database, claim_event
from insurance_shared.events import Event, EventBus

logger = logging.getLogger(__name__)

FIR_DOC_TYPE = "FIR"


def handle_fraud_assessed(db: Database, event: Event) -> None:
    with db.session() as session:
        if not claim_event(session, ProcessedEvent, event.event_id, event.event_type):
            logger.info("event.duplicate_ignored", extra={"event_id": event.event_id})
            return
        claim = repository.get_claim(session, event.payload["claim_id"])
        if claim is None:
            logger.warning("event.unknown_claim", extra={"event_type": event.event_type})
            return
        claim.fraud_score = int(event.payload["score"])
        claim.fraud_risk_level = RiskLevel(event.payload["risk_level"]).value
        claim.fraud_signals = list(event.payload.get("signals", []))
        if claim.fraud_risk_level == RiskLevel.HIGH:
            claim.fraud_review_required = True  # BR-CLM-012
        logger.info("claim.fraud_recorded", extra={"claim_id": claim.id, "risk_level": claim.fraud_risk_level})


def handle_document_uploaded(db: Database, event: Event) -> None:
    with db.session() as session:
        if not claim_event(session, ProcessedEvent, event.event_id, event.event_type):
            return
        payload = event.payload
        if payload.get("doc_type") != FIR_DOC_TYPE or payload.get("validation_status") == "INVALID":
            return
        claim = repository.get_claim(session, payload["claim_id"])
        if claim is None:
            logger.warning("event.unknown_claim", extra={"event_type": event.event_type})
            return
        claim.has_fir_document = True  # BR-CLM-010
        logger.info("claim.fir_document_received", extra={"claim_id": claim.id})


def register_handlers(bus: EventBus, db: Database) -> None:
    def bind(handler: Callable[[Database, Event], None]) -> Callable[[Event], None]:
        return lambda event: handler(db, event)

    bus.subscribe("fraud.assessed", bind(handle_fraud_assessed))
    bus.subscribe("document.uploaded", bind(handle_document_uploaded))
