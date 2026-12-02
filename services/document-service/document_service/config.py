from dataclasses import dataclass

from insurance_shared.ai import DEFAULT_MODEL
from insurance_shared.config import BaseServiceSettings, ConfigurationError


@dataclass(frozen=True)
class Settings(BaseServiceSettings):
    service_name: str = "document-service"
    database_url: str = "sqlite:///./data/document.db"
    claim_service_url: str = "http://localhost:8003"
    # STORAGE_BACKEND: "local" (STORAGE_ROOT on disk) or "azure_blob" (BR-DOC-012). For Azure, set
    # AZURE_STORAGE_ACCOUNT_URL (Entra ID / Managed Identity via DefaultAzureCredential) or
    # AZURE_STORAGE_CONNECTION_STRING (account key or Azurite), plus AZURE_STORAGE_CONTAINER.
    storage_backend: str = "local"
    storage_root: str = "./storage"
    azure_storage_account_url: str = ""
    azure_storage_connection_string: str = ""
    azure_storage_container: str = "claim-documents"
    max_upload_bytes: int = 10 * 1024 * 1024
    max_documents_per_claim: int = 20
    ai_provider: str = "rules"
    ai_model: str = DEFAULT_MODEL

    def validate(self) -> None:
        super().validate()
        if self.storage_backend not in {"local", "azure_blob"}:
            raise ConfigurationError("STORAGE_BACKEND must be 'local' or 'azure_blob'")
        if self.storage_backend == "azure_blob":
            if not (self.azure_storage_account_url or self.azure_storage_connection_string):
                raise ConfigurationError(
                    "STORAGE_BACKEND=azure_blob needs AZURE_STORAGE_ACCOUNT_URL or AZURE_STORAGE_CONNECTION_STRING")
            if self.azure_storage_account_url and not self.azure_storage_account_url.startswith("https://"):
                raise ConfigurationError("AZURE_STORAGE_ACCOUNT_URL must start with https://")
