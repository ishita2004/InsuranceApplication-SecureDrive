from dataclasses import dataclass
from decimal import Decimal
from pathlib import PurePosixPath

from insurance_shared.ai import DEFAULT_MODEL
from insurance_shared.config import BaseServiceSettings


@dataclass(frozen=True)
class Settings(BaseServiceSettings):
    service_name: str = "claim-service"
    database_url: str = "sqlite:///./data/claim.db"
    policy_service_url: str = "http://localhost:8002"
    fir_required_above: Decimal = Decimal("50000")          # BR-02
    fraud_review_threshold: Decimal = Decimal("100000")     # BR-04 (configurable)
    ai_provider: str = "rules"
    ai_model: str = DEFAULT_MODEL
    # Adjuster copilot (BR-CLM-018…025). Empty KNOWLEDGE_DATABASE_URL = "knowledge.db" next to claim.db
    # (in-memory when claim.db is in-memory), so the vector index is never inside the claims database.
    knowledge_database_url: str = ""
    rag_top_k: int = 4
    rag_min_score: float = 0.12

    def resolved_knowledge_database_url(self) -> str:
        if self.knowledge_database_url:
            return self.knowledge_database_url
        if ":memory:" in self.database_url or not self.database_url.startswith("sqlite:///"):
            return "sqlite:///:memory:"
        claim_db = PurePosixPath(self.database_url.removeprefix("sqlite:///"))
        return f"sqlite:///{claim_db.with_name('knowledge.db')}"
