"""Composition root. Run with: uvicorn --factory claim_service.main:create_app --port 8003"""

from fastapi import FastAPI

from claim_service.ai.adjuster_copilot import AdjusterCopilotAgent
from claim_service.ai.claim_classification import ClaimClassificationAgent
from claim_service.api.assistant_routes import router as assistant_router
from claim_service.api.routes import router
from claim_service.clients import PolicyGateway, PolicyServiceClient
from claim_service.config import Settings
from claim_service.events import register_handlers
from claim_service.models import Base
from claim_service.rag.embeddings import Embedder, HashingEmbedder
from claim_service.rag.retriever import Retriever
from claim_service.rag.store import KnowledgeIndex
from insurance_shared.ai import LLMClient, build_llm_client
from insurance_shared.app_factory import create_base_app
from insurance_shared.db import Database
from insurance_shared.events import EventBus, build_event_bus


def create_app(
    settings: Settings | None = None,
    event_bus: EventBus | None = None,
    policy_client: PolicyGateway | None = None,
    llm: LLMClient | None = None,
    embedder: Embedder | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    bus = event_bus or build_event_bus(settings.event_bus, settings.rabbitmq_url, settings.service_name)
    db = Database(settings.database_url)
    db.create_all(Base.metadata)
    register_handlers(bus, db)

    app = create_base_app(
        settings,
        title="claim-service",
        description="Claim submission, AI classification, lifecycle management and status tracking",
        on_startup=bus.start,
        on_shutdown=bus.stop,
    )
    app.state.db = db
    app.state.event_bus = bus
    app.state.policy_client = policy_client or PolicyServiceClient(settings.policy_service_url)
    llm = llm or build_llm_client(settings.ai_provider, settings.ai_model)
    app.state.classifier = ClaimClassificationAgent(llm)
    # Adjuster copilot: the knowledge index lives in its own database, never in claim.db.
    app.state.knowledge = KnowledgeIndex(Database(settings.resolved_knowledge_database_url()))
    app.state.embedder = embedder or HashingEmbedder()
    app.state.retriever = Retriever(app.state.knowledge, app.state.embedder,
                                    top_k=settings.rag_top_k, min_score=settings.rag_min_score)
    app.state.copilot = AdjusterCopilotAgent(llm)
    app.include_router(router)
    app.include_router(assistant_router)
    return app
