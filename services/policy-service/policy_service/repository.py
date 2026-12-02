from sqlalchemy import select
from sqlalchemy.orm import Session

from policy_service.models import Policy


def add(session: Session, policy: Policy) -> Policy:
    session.add(policy)
    session.flush()
    return policy


def get(session: Session, policy_id: str) -> Policy | None:
    return session.get(Policy, policy_id)


def list_policies(session: Session, customer_id: str | None = None) -> list[Policy]:
    query = select(Policy).order_by(Policy.created_at.desc())
    if customer_id is not None:
        query = query.where(Policy.customer_id == customer_id)
    return list(session.scalars(query))


def policies_for_vehicle(session: Session, registration_number: str) -> list[Policy]:
    return list(session.scalars(select(Policy).where(Policy.registration_number == registration_number)))
