"""Consumes every catalogue event and records/dispatches notifications (BR-NOT-001 … BR-NOT-006)."""

import logging

from insurance_shared.db import Database, claim_event
from insurance_shared.events import Event, EventBus
from notification_service.domain.templates import TEMPLATES, Channel, render
from notification_service.models import Contact, Notification, ProcessedEvent
from notification_service.senders import EmailSender

logger = logging.getLogger(__name__)


def handle_event(db: Database, sender: EmailSender, event: Event) -> None:
    with db.session() as session:
        if not claim_event(session, ProcessedEvent, event.event_id, event.event_type):
            logger.info("event.duplicate_ignored", extra={"event_id": event.event_id})
            return
        if event.event_type == "customer.registered":
            # BR-NOT-002: event-carried state transfer of the contact address.
            payload = event.payload
            contact = session.get(Contact, payload["customer_id"]) or Contact(customer_id=payload["customer_id"])
            contact.email, contact.full_name = payload["email"], payload["full_name"]
            session.add(contact)
            session.flush()

        for message in render(event.event_type, event.payload):
            status = "SENT"
            if message.channel == Channel.EMAIL:
                contact = session.get(Contact, message.recipient_id)
                if contact is None:
                    status = "SKIPPED"
                else:
                    try:
                        sender.send(contact.email, message.subject, message.body)
                    except Exception:
                        # BR-NOT-005: delivery failure never breaks event processing.
                        logger.exception("notification.delivery_failed", extra={"channel": message.channel.value})
                        status = "FAILED"
            session.add(Notification(
                recipient_id=message.recipient_id, channel=message.channel.value, event_type=event.event_type,
                source_event_id=event.event_id, subject=message.subject, body=message.body, status=status,
            ))
            logger.info("notification.created", extra={
                "event_type": event.event_type, "channel": message.channel.value, "status": status,
            })


def register_handlers(bus: EventBus, db: Database, sender: EmailSender) -> None:
    for event_type in TEMPLATES:
        bus.subscribe(event_type, lambda event: handle_event(db, sender, event))
