from dataclasses import dataclass

from insurance_shared.config import BaseServiceSettings


@dataclass(frozen=True)
class Settings(BaseServiceSettings):
    service_name: str = "customer-service"
    database_url: str = "sqlite:///./data/customer.db"
    bootstrap_admin_email: str = ""
    bootstrap_admin_password: str = ""
