"""Composition root. Run with: uvicorn --factory policy_service.main:create_app --port 8002"""

from fastapi import FastAPI

from insurance_shared.app_factory import create_base_app
from insurance_shared.db import Database
from insurance_shared.events import EventBus, build_event_bus
from policy_service.api.routes import router
from policy_service.config import Settings
from policy_service.models import Base


def create_app(settings: Settings | None = None, event_bus: EventBus | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    bus = event_bus or build_event_bus(settings.event_bus, settings.rabbitmq_url, settings.service_name)
    db = Database(settings.database_url)
    db.create_all(Base.metadata)

    app = create_base_app(
        settings,
        title="policy-service",
        description="Motor policy purchase, premium calculation, cancellation and renewal",
        on_startup=bus.start,
        on_shutdown=bus.stop,
    )
    app.state.db = db
    app.state.event_bus = bus
    app.include_router(router)
    return app
