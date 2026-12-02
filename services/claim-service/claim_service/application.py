"""Claim use cases. Events are published by the API layer after commit."""

import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from claim_service import repository
from claim_service.ai.adjuster_copilot import AdjusterCopilotAgent, CopilotInput
from claim_service.ai.claim_classification import ClaimClassificationAgent, ClassificationInput
from claim_service.clients import PolicyGateway
from claim_service.config import Settings
from claim_service.domain.lifecycle import (
    ApprovalFacts,
    ClaimStatus,
    RiskLevel,
    ensure_approvable,
    ensure_reason_present,
    ensure_transition_allowed,
)
from claim_service.domain.submission import fraud_review_required, validate_submission
from claim_service.models import Claim, ClaimStatusHistory
from claim_service.rag.chunking import Product
from claim_service.rag.retriever import Retriever
from claim_service.schemas import (
    AskRequest,
    AssistantAnswer,
    Citation,
    ClaimCreateRequest,
    ClaimOut,
    Classification,
    FraudInfo,
)
from insurance_shared.errors import NotFoundError, UpstreamServiceError
from insurance_shared.security import Principal

logger = logging.getLogger(__name__)

CENTS = Decimal("0.01")


def today() -> date:
    return datetime.now(UTC).date()


@dataclass(frozen=True)
class Submission:
    claim: Claim
    policy_start_date: date
    prior_claims_count: int

    def event_payload(self) -> dict[str, object]:
        # BR-CLM-015: everything the fraud agent needs travels in the event.
        claim = self.claim
        return {
            "claim_id": claim.id, "claim_number": claim.claim_number, "customer_id": claim.customer_id,
            "policy_id": claim.policy_id, "claimed_amount": claim.claimed_amount, "sum_insured": claim.sum_insured,
            "policy_start_date": self.policy_start_date, "incident_date": claim.incident_date,
            "reported_at": claim.created_at, "description": claim.description, "category": claim.category,
            "severity": claim.severity, "fir_number": claim.fir_number,
            "prior_claims_count": self.prior_claims_count, "fraud_review_required": claim.fraud_review_required,
        }


def to_out(claim: Claim, principal: Principal) -> ClaimOut:
    return ClaimOut(
        id=claim.id, claim_number=claim.claim_number, customer_id=claim.customer_id, policy_id=claim.policy_id,
        policy_number=claim.policy_number, incident_date=claim.incident_date,
        incident_location=claim.incident_location, description=claim.description,
        claimed_amount=claim.claimed_amount, fir_number=claim.fir_number, status=claim.status,
        classification=Classification(
            category=claim.category, severity=claim.severity, confidence=claim.classification_confidence,
            source=claim.classification_source,
        ),
        # BR-CLM-017: fraud data is staff-only; revealing signals to claimants would teach them to evade scoring.
        fraud=FraudInfo(
            review_required=claim.fraud_review_required, score=claim.fraud_score,
            risk_level=claim.fraud_risk_level, signals=list(claim.fraud_signals or []),
        ) if principal.is_staff else None,
        has_fir_document=claim.has_fir_document, created_at=claim.created_at, updated_at=claim.updated_at,
    )


def submit_claim(
    session: Session,
    principal: Principal,
    request: ClaimCreateRequest,
    *,
    policies: PolicyGateway,
    agent: ClaimClassificationAgent,
    settings: Settings,
) -> Submission:
    policy = policies.get_policy(request.policy_id, principal.token)
    # BR-CLM-001: unknown or foreign policy.
    if policy is None or policy.customer_id != principal.id:
        raise NotFoundError("Policy not found", code="POLICY_NOT_FOUND")
    validate_submission(
        policy, incident_date=request.incident_date, claimed_amount=request.claimed_amount,
        fir_number=request.fir_number, fir_required_above=settings.fir_required_above, today=today(),
    )
    # BR-CLM-006: classification never blocks submission.
    classification = agent.classify(ClassificationInput(
        description=request.description, claimed_amount=request.claimed_amount,
        incident_location=request.incident_location,
    ))
    prior_claims = repository.count_claims_since(session, principal.id, datetime.now(UTC) - timedelta(days=365))
    claim = repository.add_claim(session, Claim(
        claim_number=f"CLM-{today().year}-{secrets.token_hex(4).upper()}",
        customer_id=principal.id, policy_id=policy.policy_id, policy_number=policy.policy_number,
        sum_insured=policy.sum_insured.quantize(CENTS), incident_date=request.incident_date,
        incident_location=request.incident_location, description=request.description,
        claimed_amount=request.claimed_amount.quantize(CENTS), fir_number=request.fir_number,
        status=ClaimStatus.SUBMITTED.value,
        category=classification.category.value, severity=classification.severity.value,
        classification_confidence=classification.confidence, classification_source=classification.source,
        fraud_review_required=fraud_review_required(request.claimed_amount, settings.fraud_review_threshold),
        fraud_signals=[], has_fir_document=False,
    ))
    repository.add_history(session, ClaimStatusHistory(
        claim_id=claim.id, from_status=None, to_status=ClaimStatus.SUBMITTED.value,
        actor_id=principal.id, actor_role=principal.role.value,
    ))
    logger.info("claim.submitted", extra={
        "claim_id": claim.id, "category": claim.category, "severity": claim.severity,
        "fraud_review_required": claim.fraud_review_required,
    })
    return Submission(claim, policy.start_date, prior_claims)


def get_visible(session: Session, principal: Principal, claim_id: str) -> Claim:
    claim = repository.get_claim(session, claim_id)
    # BR-CLM-014
    if claim is None or (not principal.is_staff and claim.customer_id != principal.id):
        raise NotFoundError("Claim not found", code="CLAIM_NOT_FOUND")
    return claim


def list_visible(session: Session, principal: Principal, status: ClaimStatus | None) -> list[Claim]:
    return repository.list_claims(
        session, None if principal.is_staff else principal.id, status.value if status else None
    )


def transition(
    session: Session, principal: Principal, claim_id: str, target: ClaimStatus, reason: str | None,
    settings: Settings,
) -> tuple[Claim, ClaimStatus]:
    claim = get_visible(session, principal, claim_id)
    current = ClaimStatus(claim.status)
    ensure_transition_allowed(current, target)
    ensure_reason_present(target, reason)
    if target == ClaimStatus.APPROVED:
        ensure_approvable(ApprovalFacts(
            claimed_amount=claim.claimed_amount, fir_required_above=settings.fir_required_above,
            has_fir_document=claim.has_fir_document, fraud_review_required=claim.fraud_review_required,
            fraud_score=claim.fraud_score,
            fraud_risk_level=RiskLevel(claim.fraud_risk_level) if claim.fraud_risk_level else None,
        ))
    claim.status = target.value
    repository.add_history(session, ClaimStatusHistory(
        claim_id=claim.id, from_status=current.value, to_status=target.value,
        actor_id=principal.id, actor_role=principal.role.value, reason=reason,
    ))
    session.flush()
    logger.info("claim.status_changed", extra={"claim_id": claim.id, "from": current.value, "to": target.value})
    return claim, current


# --- Adjuster copilot (BR-CLM-018 … BR-CLM-025) ---------------------------------------------------------------------

EXCERPT_CHARS = 400


def claim_context(claim: Claim) -> dict[str, str]:
    """BR-CLM-023: the minimum facts of one claim. No description, customer or fraud score (PII / SIU data)."""
    return {
        # No triage severity: small models read "severity HIGH" as "fraud risk HIGH" (the fraud score is withheld).
        "status": claim.status, "damage_category": claim.category,
        "claimed_amount_inr": str(claim.claimed_amount),
        "fir_number_provided": "yes" if claim.fir_number else "no",
        "fir_document_uploaded": "yes" if claim.has_fir_document else "no",
        "fraud_review_required": "yes" if claim.fraud_review_required else "no",
    }


def ask_assistant(
    session: Session, principal: Principal, request: AskRequest, *, retriever: Retriever, agent: AdjusterCopilotAgent,
) -> AssistantAnswer:
    """Read-only (BR-CLM-024): no claim is changed and no event is published."""
    context = None
    if request.claim_id is not None:
        context = claim_context(get_visible(session, principal, request.claim_id))
    try:
        retrieval = retriever.retrieve(
            request.question, role=principal.role,
            product=Product(request.product.value) if request.product else None, today=today(),
        )
    except SQLAlchemyError as exc:  # BR-CLM-025
        logger.error("assistant.index_unavailable", extra={"error_type": type(exc).__name__})
        raise UpstreamServiceError("Knowledge index unavailable", code="KNOWLEDGE_INDEX_UNAVAILABLE") from exc
    result = agent.answer(CopilotInput(request.question, retrieval.passages, context))
    logger.info("assistant.answered", extra={
        "question_chars": len(request.question), "claim_id": request.claim_id, "supported": result.supported,
        "retrieved": [p.chunk_id for p in retrieval.passages], "best_score": retrieval.best_score,
        "source": result.source, "cost_usd": result.cost_usd, "latency_ms": result.latency_ms,
    })
    return AssistantAnswer(
        answer=result.answer, supported=result.supported, source=result.source, claim_id=request.claim_id,
        citations=[Citation(
            number=i, chunk_id=c.chunk_id, source_id=c.source_id, title=c.title, section=c.section,
            version=c.version, effective_date=c.effective_date, excerpt=c.text[:EXCERPT_CHARS], score=c.score,
        ) for i, c in enumerate(result.citations, start=1)],
    )
