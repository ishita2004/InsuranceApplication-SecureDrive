"""Fraud use cases: store claim facts, run the agent, keep append-only assessment history."""

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from fraud_service.ai.fraud_detection import FraudDetectionAgent, FraudInput
from fraud_service.models import ClaimFacts, FraudAssessment
from insurance_shared.errors import NotFoundError
from insurance_shared.events import Event

logger = logging.getLogger(__name__)


def store_facts(session: Session, payload: dict[str, Any]) -> ClaimFacts:
    facts = session.get(ClaimFacts, payload["claim_id"]) or ClaimFacts(claim_id=payload["claim_id"])
    facts.customer_id = payload["customer_id"]
    facts.claimed_amount = Decimal(str(payload["claimed_amount"]))
    facts.sum_insured = Decimal(str(payload["sum_insured"]))
    facts.policy_start_date = date.fromisoformat(payload["policy_start_date"])
    facts.incident_date = date.fromisoformat(payload["incident_date"])
    facts.reported_at = datetime.fromisoformat(payload["reported_at"])
    facts.description = payload["description"]
    facts.category = payload["category"]
    facts.fir_number = payload.get("fir_number")
    facts.prior_claims_count = int(payload.get("prior_claims_count", 0))
    session.add(facts)
    session.flush()
    return facts


def assess(
    session: Session, agent: FraudDetectionAgent, facts: ClaimFacts, trigger: str, requested_by: str | None = None
) -> FraudAssessment:
    result = agent.assess(FraudInput(
        claimed_amount=facts.claimed_amount, sum_insured=facts.sum_insured,
        policy_start_date=facts.policy_start_date, incident_date=facts.incident_date,
        reported_date=facts.reported_at.date(), description=facts.description, category=facts.category,
        fir_number=facts.fir_number, prior_claims_count=facts.prior_claims_count,
    ))
    assessment = FraudAssessment(
        claim_id=facts.claim_id, score=result.score, risk_level=result.risk_level.value,
        signals=[s.model_dump() for s in result.signals], narrative=result.narrative, source=result.source,
        trigger=trigger, requested_by=requested_by,
    )
    session.add(assessment)
    session.flush()
    logger.info("fraud.assessed", extra={
        "claim_id": facts.claim_id, "score": result.score, "risk_level": result.risk_level.value, "trigger": trigger,
    })
    return assessment


def assessed_event(assessment: FraudAssessment, customer_id: str) -> Event:
    return Event.create("fraud.assessed", {
        "assessment_id": assessment.id, "claim_id": assessment.claim_id, "customer_id": customer_id,
        "score": assessment.score, "risk_level": assessment.risk_level,
        "signals": [s["code"] for s in assessment.signals],
    }, producer="fraud-service")


def get_facts(session: Session, claim_id: str) -> ClaimFacts:
    facts = session.get(ClaimFacts, claim_id)
    if facts is None:
        raise NotFoundError("No claim facts received for this claim", code="CLAIM_FACTS_NOT_FOUND")
    return facts


def history(session: Session, claim_id: str) -> list[FraudAssessment]:
    query = select(FraudAssessment).where(FraudAssessment.claim_id == claim_id).order_by(FraudAssessment.created_at)
    return list(session.scalars(query))


def latest(session: Session, claim_id: str) -> FraudAssessment:
    assessments = history(session, claim_id)
    if not assessments:
        raise NotFoundError("No assessment for this claim", code="ASSESSMENT_NOT_FOUND")
    return assessments[-1]
