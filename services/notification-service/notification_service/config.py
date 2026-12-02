from dataclasses import dataclass

from insurance_shared.config import BaseServiceSettings


@dataclass(frozen=True)
class Settings(BaseServiceSettings):
    service_name: str = "notification-service"
    database_url: str = "sqlite:///./data/notification.db"
