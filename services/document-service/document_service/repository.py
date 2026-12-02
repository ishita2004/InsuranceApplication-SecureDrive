from sqlalchemy import func, select
from sqlalchemy.orm import Session

from document_service.models import Document


def add(session: Session, document: Document) -> Document:
    session.add(document)
    session.flush()
    return document


def get(session: Session, document_id: str) -> Document | None:
    return session.get(Document, document_id)


def for_claim(session: Session, claim_id: str, customer_id: str | None = None) -> list[Document]:
    query = select(Document).where(Document.claim_id == claim_id).order_by(Document.created_at)
    if customer_id is not None:
        query = query.where(Document.customer_id == customer_id)
    return list(session.scalars(query))


def count_for_claim(session: Session, claim_id: str) -> int:
    return session.scalar(select(func.count()).select_from(Document).where(Document.claim_id == claim_id)) or 0


def hash_exists(session: Session, sha256: str, claim_id: str, *, same_claim: bool) -> bool:
    query = select(Document.id).where(Document.sha256 == sha256)
    query = query.where(Document.claim_id == claim_id) if same_claim else query.where(Document.claim_id != claim_id)
    return session.scalar(query.limit(1)) is not None
