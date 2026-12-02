"""Run all six services on localhost without Docker or RabbitMQ.

    python scripts/run_local.py

Each service gets its own port (8001-8006) and its own SQLite file under data/local/. Services call each other
over real HTTP on localhost. One in-process InMemoryEventBus is shared by all six apps in place of RabbitMQ, so
events (fraud scoring, notifications, FIR tracking) flow exactly as they do in docker compose.
Settings come from environment variables; a git-ignored `.env.local` file in the repository root is read first
(KEY=VALUE lines, never overriding variables already set) so Azure settings need not be typed in every terminal.
On start-up the approved copilot documents are ingested into data/local/knowledge.db (idempotent): from the knowledge/
folder, or from the Azure Blob container KNOWLEDGE_CONTAINER when KNOWLEDGE_SOURCE=azure_blob.
For the broker-backed setup use `docker compose up --build`.
"""

import asyncio
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_env_file(path: Path) -> list[str]:
    """Minimal .env reader: KEY=VALUE per line, `#` comments; existing environment variables win."""
    loaded: list[str] = []
    if not path.is_file():
        return loaded
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
            loaded.append(key)
    return loaded


ENV_LOADED = load_env_file(ROOT / ".env.local")
for sub in ("shared", "frontend", *(f"services/{s}-service" for s in
                        ("customer", "policy", "claim", "document", "fraud", "notification"))):
    sys.path.insert(0, str(ROOT / sub))

import uvicorn  # noqa: E402

from claim_service.config import Settings as ClaimSettings  # noqa: E402
from claim_service.main import create_app as claim_app  # noqa: E402
from claim_service.rag.blob_source import build_knowledge_source  # noqa: E402
from claim_service.rag.ingest import ingest_blob, ingest_directory  # noqa: E402
from customer_service.config import Settings as CustomerSettings  # noqa: E402
from customer_service.main import create_app as customer_app  # noqa: E402
from document_service.config import Settings as DocumentSettings  # noqa: E402
from document_service.main import create_app as document_app  # noqa: E402
from fraud_service.config import Settings as FraudSettings  # noqa: E402
from fraud_service.main import create_app as fraud_app  # noqa: E402
from frontend_app.main import Settings as FrontendSettings  # noqa: E402
from frontend_app.main import create_app as frontend_app  # noqa: E402
from insurance_shared.events import InMemoryEventBus  # noqa: E402
from insurance_shared.logging import JsonFormatter  # noqa: E402
from notification_service.config import Settings as NotificationSettings  # noqa: E402
from notification_service.main import create_app as notification_app  # noqa: E402
from policy_service.config import Settings as PolicySettings  # noqa: E402
from policy_service.main import create_app as policy_app  # noqa: E402

HOST = os.environ.get("HOST", "127.0.0.1")
DATA = ROOT / "data" / "local"
ADMIN_EMAIL = os.environ.get("BOOTSTRAP_ADMIN_EMAIL", "admin@insurer.local")
ADMIN_PASSWORD = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "ChangeMeAdmin1")


class ServiceAwareFormatter(JsonFormatter):
    """One process hosts six services, so derive the `service` log field from the logger's package."""

    def format(self, record: logging.LogRecord) -> str:
        package = record.name.split(".")[0]
        self.service = package.replace("_", "-") if package.endswith("_service") else "platform"
        return super().format(record)


def db(name: str) -> str:
    return f"sqlite:///{(DATA / f'{name}.db').as_posix()}"


def build() -> list[tuple[str, int, object]]:
    bus = InMemoryEventBus()
    url = f"http://{HOST}"
    return [
        ("customer-service", 8001, customer_app(CustomerSettings.from_env(
            database_url=db("customer"), event_bus="memory",
            bootstrap_admin_email=ADMIN_EMAIL, bootstrap_admin_password=ADMIN_PASSWORD), bus)),
        ("policy-service", 8002, policy_app(PolicySettings.from_env(database_url=db("policy"), event_bus="memory"),
                                            bus)),
        ("claim-service", 8003, claim_app(ClaimSettings.from_env(
            database_url=db("claim"), knowledge_database_url=db("knowledge"), event_bus="memory",
            policy_service_url=f"{url}:8002"), bus)),
        ("document-service", 8004, document_app(DocumentSettings.from_env(
            database_url=db("document"), event_bus="memory", claim_service_url=f"{url}:8003",
            storage_root=str(DATA / "storage")), bus)),
        ("fraud-service", 8005, fraud_app(FraudSettings.from_env(database_url=db("fraud"), event_bus="memory"), bus)),
        ("notification-service", 8006, notification_app(NotificationSettings.from_env(
            database_url=db("notification"), event_bus="memory"), bus)),
        ("frontend (web app)", 8000, frontend_app(FrontendSettings(service_urls={
            name: f"{url}:{port}" for name, port in zip(
                ("customer", "policy", "claim", "document", "fraud", "notification"), range(8001, 8007), strict=True)
        }))),
    ]


async def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    apps = build()
    claim = next(app for name, _, app in apps if name == "claim-service")
    if os.environ.get("KNOWLEDGE_SOURCE", "local") == "azure_blob":
        source = build_knowledge_source(os.environ)
        report = ingest_blob(source, claim.state.knowledge, claim.state.embedder)
        where = f"Azure Blob container '{source.container_name}'"
    else:
        report = ingest_directory(ROOT / "knowledge", claim.state.knowledge, claim.state.embedder)
        where = "knowledge/ folder"
    print(f"Copilot knowledge from {where}: {len(report.outcomes)} documents, {report.chunks} chunks indexed",
          flush=True)
    logging.getLogger().handlers[0].setFormatter(ServiceAwareFormatter("platform"))
    servers = [uvicorn.Server(uvicorn.Config(app, host=HOST, port=port, log_config=None, access_log=False))
               for _, port, app in apps]
    if ENV_LOADED:
        print(f"Settings from .env.local: {', '.join(ENV_LOADED)}", flush=True)
    print(f"Document storage: {os.environ.get('STORAGE_BACKEND', 'local')} · "
          f"AI provider: {os.environ.get('AI_PROVIDER', 'rules')}", flush=True)
    print("Insurance platform running on localhost:", flush=True)
    for name, port, _ in apps:
        print(f"  {name:<22} http://{HOST}:{port}{'/' if port == 8000 else '/docs'}", flush=True)
    print(f"  bootstrap admin: {ADMIN_EMAIL} / {ADMIN_PASSWORD}", flush=True)
    await asyncio.gather(*(server.serve() for server in servers))


if __name__ == "__main__":
    asyncio.run(main())
