"""Retriever: embeds the question and returns the relevant, authorised, current chunks (BR-CLM-020/021)."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from claim_service.rag.chunking import KnowledgeScope, Product
from claim_service.rag.embeddings import Embedder
from claim_service.rag.passage import RetrievedChunk
from claim_service.rag.store import KnowledgeIndex
from insurance_shared.security import Role

SCOPES_BY_ROLE: dict[Role, frozenset[KnowledgeScope]] = {
    Role.ADJUSTER: frozenset({KnowledgeScope.STAFF}),
    Role.ADMIN: frozenset({KnowledgeScope.STAFF, KnowledgeScope.ADMIN}),
}


@dataclass(frozen=True)
class Retrieval:
    passages: list[RetrievedChunk]   # chunks at or above the relevance threshold
    best_score: float

    @property
    def supported(self) -> bool:
        return bool(self.passages)


class Retriever:
    def __init__(self, index: KnowledgeIndex, embedder: Embedder, *, top_k: int = 4, min_score: float = 0.12) -> None:
        self.index = index
        self.embedder = embedder
        self.top_k = top_k
        self.min_score = min_score

    def retrieve(self, question: str, *, role: Role, product: Product | None, today: date) -> Retrieval:
        scopes: Iterable[KnowledgeScope] = SCOPES_BY_ROLE.get(role, frozenset())
        if not scopes:
            return Retrieval([], 0.0)
        hits = self.index.search(
            self.embedder.embed(question), embedding_model=self.embedder.model_id, scopes=scopes, product=product,
            today=today, top_k=self.top_k,
        )
        best = hits[0].score if hits else 0.0
        return Retrieval([h for h in hits if h.score >= self.min_score], best)
