"""Composition root. Run with: uvicorn --factory document_service.main:create_app --port 8004"""

from fastapi import FastAPI

from document_service.ai.document_validation import DocumentValidationAgent
from document_service.api.routes import router
from document_service.clients import ClaimGateway, ClaimServiceClient
from document_service.config import Settings
from document_service.models import Base
from document_service.storage import AzureBlobStorage, StorageBackend, build_storage
from insurance_shared.ai import LLMClient, build_llm_client
from insurance_shared.app_factory import create_base_app
from insurance_shared.db import Database
from insurance_shared.events import EventBus, build_event_bus


def create_app(
    settings: Settings | None = None,
    event_bus: EventBus | None = None,
    claim_client: ClaimGateway | None = None,
    storage: StorageBackend | None = None,
    llm: LLMClient | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    bus = event_bus or build_event_bus(settings.event_bus, settings.rabbitmq_url, settings.service_name)
    db = Database(settings.database_url)
    db.create_all(Base.metadata)
    storage = storage or build_storage(settings)

    def on_startup() -> None:
        if isinstance(storage, AzureBlobStorage):
            storage.ensure_container()
        bus.start()

    app = create_base_app(
        settings,
        title="document-service",
        description="Claim document upload, storage, AI validation and download",
        on_startup=on_startup,
        on_shutdown=bus.stop,
    )
    app.state.db = db
    app.state.event_bus = bus
    app.state.claim_client = claim_client or ClaimServiceClient(settings.claim_service_url)
    app.state.storage = storage
    app.state.validator = DocumentValidationAgent(llm or build_llm_client(settings.ai_provider, settings.ai_model))
    app.include_router(router)
    return app
