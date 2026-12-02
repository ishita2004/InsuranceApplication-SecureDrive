from datetime import datetime

from pydantic import BaseModel, ConfigDict

from notification_service.domain.templates import Channel


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    recipient_id: str
    channel: Channel
    event_type: str
    subject: str
    body: str
    status: str
    read_at: datetime | None
    created_at: datetime
