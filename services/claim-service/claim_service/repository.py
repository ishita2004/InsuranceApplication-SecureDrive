from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from claim_service.models import Claim, ClaimStatusHistory


def add_claim(session: Session, claim: Claim) -> Claim:
    session.add(claim)
    session.flush()
    return claim


def get_claim(session: Session, claim_id: str) -> Claim | None:
    return session.get(Claim, claim_id)


def list_claims(session: Session, customer_id: str | None = None, status: str | None = None) -> list[Claim]:
    query = select(Claim).order_by(Claim.created_at.desc())
    if customer_id is not None:
        query = query.where(Claim.customer_id == customer_id)
    if status is not None:
        query = query.where(Claim.status == status)
    return list(session.scalars(query))


def count_claims_since(session: Session, customer_id: str, since: datetime) -> int:
    query = select(func.count()).select_from(Claim).where(Claim.customer_id == customer_id, Claim.created_at >= since)
    return session.scalar(query) or 0


def add_history(session: Session, entry: ClaimStatusHistory) -> None:
    session.add(entry)
    session.flush()


def history(session: Session, claim_id: str) -> list[ClaimStatusHistory]:
    query = select(ClaimStatusHistory).where(ClaimStatusHistory.claim_id == claim_id)
    return list(session.scalars(query.order_by(ClaimStatusHistory.created_at)))
