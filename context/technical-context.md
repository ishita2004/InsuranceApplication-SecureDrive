# Technical Context

| Concern | Choice | Notes |
|---|---|---|
| Language | Python 3.12 | Type hints everywhere; `from __future__ import annotations` not required |
| Web | FastAPI | Routers per resource, dependency injection for DB session, auth, clients |
| Validation | Pydantic v2 | `model_config = ConfigDict(extra="forbid")` on request models |
| ORM | SQLAlchemy 2.x (sync, `Mapped[]` typing) | SQLite dev, Postgres-ready |
| Messaging | RabbitMQ via `pika` | Topic exchange `insurance.events`; `EVENT_BUS=memory` for local/tests |
| Auth | PyJWT HS256 | Shared `JWT_SECRET`; issuer `insurance-platform` |
| Storage | Local filesystem (dev) or Azure Blob Storage | `STORAGE_BACKEND=local\|azure_blob`; Blob via `AZURE_STORAGE_ACCOUNT_URL` + Entra ID or `AZURE_STORAGE_CONNECTION_STRING` |
| AI | `anthropic` SDK, model `claude-opus-5-5` (configurable `AI_MODEL`) | `AI_PROVIDER=rules` (default), `anthropic` (Claude API) or `foundry` (Claude on Microsoft Foundry via `AnthropicFoundry`; API key or Entra ID) or `azure_openai` (GPT deployments in Foundry via the `openai` SDK, e.g. `gpt-5-nano`); rules engine on any failure |
| Tests | pytest, FastAPI TestClient | importlib import mode; root `pytest.ini` |
| Lint | ruff | config in root `pyproject.toml` |
| Security scan | bandit, pip-audit | CI stage 6 |
| Containers | Docker, docker-compose | built from repo root |

## Environment variables (all services)

| Variable | Default | Purpose |
|---|---|---|
| `SERVICE_NAME` | per service | log field |
| `DATABASE_URL` | `sqlite:///./data/<svc>.db` | |
| `JWT_SECRET` | `dev-secret-change-me-…` | must be overridden outside dev |
| `JWT_EXPIRES_MINUTES` | 60 | |
| `EVENT_BUS` | `memory` | `memory` or `rabbitmq` |
| `RABBITMQ_URL` | `amqp://guest:guest@localhost:5672/%2F` | |
| `LOG_LEVEL` | `INFO` | |
| `ENVIRONMENT` | `dev` | `dev`, `test`, `prod` (prod enforces secret length) |

Service-specific: `POLICY_SERVICE_URL`, `CLAIM_SERVICE_URL`, `FRAUD_REVIEW_THRESHOLD`, `FIR_REQUIRED_ABOVE`, `STORAGE_ROOT`,
`MAX_UPLOAD_BYTES`, `AI_PROVIDER`, `AI_MODEL`, `ANTHROPIC_API_KEY`, `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD`.

## Running locally

```bash
pip install -r requirements-dev.txt
python -m pytest                       # everything
uvicorn customer_service.main:app --port 8001 --app-dir services/customer-service   # with PYTHONPATH=shared
docker compose up --build              # full stack with RabbitMQ
```
