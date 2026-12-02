"""Composition root. Run with: uvicorn --factory customer_service.main:create_app --port 8001"""

from fastapi import FastAPI

from customer_service.api.routes import router
from customer_service.application import bootstrap_admin
from customer_service.config import Settings
from customer_service.models import Base
from insurance_shared.app_factory import create_base_app
from insurance_shared.db import Database
from insurance_shared.events import EventBus, build_event_bus


def create_app(settings: Settings | None = None, event_bus: EventBus | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    bus = event_bus or build_event_bus(settings.event_bus, settings.rabbitmq_url, settings.service_name)
    db = Database(settings.database_url)
    db.create_all(Base.metadata)
    with db.session() as session:
        bootstrap_admin(session, settings)

    app = create_base_app(
        settings,
        title="customer-service",
        description="Customer registration, profiles, roles and JWT issuance",
        on_startup=bus.start,
        on_shutdown=bus.stop,
    )
    app.state.db = db
    app.state.event_bus = bus
    app.include_router(router)
    return app
