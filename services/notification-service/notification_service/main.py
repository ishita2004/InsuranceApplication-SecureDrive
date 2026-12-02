"""Composition root. Run with: uvicorn --factory notification_service.main:create_app --port 8006"""

from fastapi import FastAPI

from insurance_shared.app_factory import create_base_app
from insurance_shared.db import Database
from insurance_shared.events import EventBus, build_event_bus
from notification_service.api.routes import router
from notification_service.config import Settings
from notification_service.events import register_handlers
from notification_service.models import Base
from notification_service.senders import EmailSender, LogEmailSender


def create_app(
    settings: Settings | None = None, event_bus: EventBus | None = None, email_sender: EmailSender | None = None
) -> FastAPI:
    settings = settings or Settings.from_env()
    bus = event_bus or build_event_bus(settings.event_bus, settings.rabbitmq_url, settings.service_name)
    db = Database(settings.database_url)
    db.create_all(Base.metadata)
    register_handlers(bus, db, email_sender or LogEmailSender())

    app = create_base_app(
        settings,
        title="notification-service",
        description="Customer and staff notifications driven by platform events",
        on_startup=bus.start,
        on_shutdown=bus.stop,
    )
    app.state.db = db
    app.state.event_bus = bus
    app.include_router(router)
    return app
