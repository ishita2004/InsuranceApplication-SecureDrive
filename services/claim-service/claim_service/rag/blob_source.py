"""Approved knowledge documents stored in Azure Blob Storage (BR-CLM-019).

The copilot's sources live in their own private container (KNOWLEDGE_CONTAINER, default "knowledge"), never in the
container holding customer uploads. Settings come from the environment, matching document-service:
  AZURE_STORAGE_CONNECTION_STRING   account key or Azurite, or
  AZURE_STORAGE_ACCOUNT_URL         https://<account>.blob.core.windows.net with Entra ID (DefaultAzureCredential)
"""

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from insurance_shared.config import ConfigurationError

DEFAULT_CONTAINER = "knowledge"
CUSTOMER_UPLOAD_CONTAINERS = frozenset({"claim-documents"})


@dataclass(frozen=True)
class KnowledgeFile:
    name: str
    size: int
    read: Callable[[], bytes]


class BlobKnowledgeSource:
    def __init__(self, container: Any) -> None:
        self.container = container

    @property
    def container_name(self) -> str:
        return str(self.container.container_name)

    def files(self) -> Iterator[KnowledgeFile]:
        for blob in sorted(self.container.list_blobs(), key=lambda b: b.name):
            name = blob.name

            def read(name: str = name) -> bytes:
                return bytes(self.container.download_blob(name).readall())

            yield KnowledgeFile(name, int(blob.size), read)

    def publish(self, files: Iterable[KnowledgeFile], suffixes: set[str]) -> list[tuple[str, str]]:
        """Uploads approved source files (overwriting older copies); returns (name, uploaded|skipped)."""
        from azure.storage.blob import ContentSettings

        results = []
        for file in files:
            if Path(file.name).suffix.lower() not in suffixes:
                results.append((file.name, "skipped"))
                continue
            kind = "text/markdown" if file.name.lower().endswith(".md") else "text/plain"
            self.container.upload_blob(file.name, file.read(), overwrite=True,
                                       content_settings=ContentSettings(content_type=f"{kind}; charset=utf-8"))
            results.append((file.name, "uploaded"))
        return results


def build_knowledge_source(env: Mapping[str, str]) -> BlobKnowledgeSource:
    container = env.get("KNOWLEDGE_CONTAINER") or DEFAULT_CONTAINER
    if container in CUSTOMER_UPLOAD_CONTAINERS:
        raise ConfigurationError("KNOWLEDGE_CONTAINER must not be the customer-upload container (BR-CLM-019)")
    connection_string = env.get("AZURE_STORAGE_CONNECTION_STRING")
    account_url = env.get("AZURE_STORAGE_ACCOUNT_URL")
    if not (connection_string or account_url):
        raise ConfigurationError("Blob knowledge needs AZURE_STORAGE_CONNECTION_STRING or AZURE_STORAGE_ACCOUNT_URL")
    try:
        from azure.storage.blob import BlobServiceClient, ExponentialRetry
    except ImportError as exc:  # pragma: no cover - dependency is in requirements.txt
        raise ConfigurationError("Blob knowledge needs the azure-storage-blob package") from exc
    options: dict[str, Any] = {"connection_timeout": 5, "read_timeout": 30,
                               "retry_policy": ExponentialRetry(initial_backoff=1, increment_base=2, retry_total=2)}
    if connection_string:
        service = BlobServiceClient.from_connection_string(connection_string, **options)
    else:
        from azure.identity import DefaultAzureCredential

        service = BlobServiceClient(account_url, credential=DefaultAzureCredential(), **options)
    return BlobKnowledgeSource(service.get_container_client(container))
