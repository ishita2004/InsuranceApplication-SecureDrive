from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from insurance_shared.db import get_session
from insurance_shared.errors import NotFoundError
from insurance_shared.security import Principal, get_current_principal
from notification_service.domain.templates import FRAUD_TEAM
from notification_service.models import Notification
from notification_service.schemas import NotificationOut

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


def _recipients(principal: Principal) -> list[str]:
    # BR-NOT-007: staff also receive fraud-team alerts.
    return [principal.id, FRAUD_TEAM] if principal.is_staff else [principal.id]


@router.get("", response_model=list[NotificationOut])
def list_notifications(
    unread_only: bool = False,
    principal: Principal = Depends(get_current_principal),
    session: Session = Depends(get_session),
) -> list[NotificationOut]:
    query = select(Notification).where(Notification.recipient_id.in_(_recipients(principal)))
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    rows = session.scalars(query.order_by(Notification.created_at.desc()))
    return [NotificationOut.model_validate(n) for n in rows]


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_read(
    notification_id: str,
    principal: Principal = Depends(get_current_principal),
    session: Session = Depends(get_session),
) -> NotificationOut:
    notification = session.get(Notification, notification_id)
    if notification is None or notification.recipient_id not in _recipients(principal):
        raise NotFoundError("Notification not found", code="NOTIFICATION_NOT_FOUND")
    if notification.read_at is None:
        notification.read_at = datetime.now(UTC)
        session.flush()
    return NotificationOut.model_validate(notification)
