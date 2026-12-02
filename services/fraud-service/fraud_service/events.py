"""Consumer for claim.submitted (BR-FRD-001, BR-FRD-003)."""

import logging

from fraud_service import application
from fraud_service.ai.fraud_detection import FraudDetectionAgent
from fraud_service.models import ProcessedEvent
from insurance_shared.db import Database, claim_event
from insurance_shared.events import Event, EventBus

logger = logging.getLogger(__name__)


def handle_claim_submitted(db: Database, bus: EventBus, agent: FraudDetectionAgent, event: Event) -> None:
    with db.session() as session:
        if not claim_event(session, ProcessedEvent, event.event_id, event.event_type):
            logger.info("event.duplicate_ignored", extra={"event_id": event.event_id})
            return
        facts = application.store_facts(session, event.payload)
        assessment = application.assess(session, agent, facts, trigger="EVENT")
        outgoing = application.assessed_event(assessment, facts.customer_id)
    bus.publish(outgoing)  # after commit


def register_handlers(bus: EventBus, db: Database, agent: FraudDetectionAgent) -> None:
    bus.subscribe("claim.submitted", lambda event: handle_claim_submitted(db, bus, agent, event))
