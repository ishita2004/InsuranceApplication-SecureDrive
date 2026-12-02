"""Composition root. Run with: uvicorn --factory fraud_service.main:create_app --port 8005"""

from fastapi import FastAPI

from fraud_service.ai.fraud_detection import FraudDetectionAgent
from fraud_service.api.routes import router
from fraud_service.config import Settings
from fraud_service.events import register_handlers
from fraud_service.models import Base
from insurance_shared.ai import LLMClient, build_llm_client
from insurance_shared.app_factory import create_base_app
from insurance_shared.db import Database
from insurance_shared.events import EventBus, build_event_bus


def create_app(
    settings: Settings | None = None, event_bus: EventBus | None = None, llm: LLMClient | None = None
) -> FastAPI:
    settings = settings or Settings.from_env()
    bus = event_bus or build_event_bus(settings.event_bus, settings.rabbitmq_url, settings.service_name)
    db = Database(settings.database_url)
    db.create_all(Base.metadata)
    agent = FraudDetectionAgent(llm or build_llm_client(settings.ai_provider, settings.ai_model))
    register_handlers(bus, db, agent)

    app = create_base_app(
        settings,
        title="fraud-service",
        description="Fraud scoring of claims with the Fraud Detection Agent",
        on_startup=bus.start,
        on_shutdown=bus.stop,
    )
    app.state.db = db
    app.state.event_bus = bus
    app.state.agent = agent
    app.include_router(router)
    return app
