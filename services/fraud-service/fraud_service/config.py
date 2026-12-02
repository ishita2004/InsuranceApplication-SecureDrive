from dataclasses import dataclass

from insurance_shared.ai import DEFAULT_MODEL
from insurance_shared.config import BaseServiceSettings


@dataclass(frozen=True)
class Settings(BaseServiceSettings):
    service_name: str = "fraud-service"
    database_url: str = "sqlite:///./data/fraud.db"
    ai_provider: str = "rules"
    ai_model: str = DEFAULT_MODEL
