# Architecture

## Style

Microservices with **Clean Architecture** inside each service. Synchronous REST for queries that need an immediate
answer (e.g. "is this policy active?"), asynchronous events over RabbitMQ for everything that reacts to a fact.

```mermaid
flowchart LR
    U[Customer / Adjuster] -->|REST + JWT| CUS[customer-service :8001]
    U --> POL[policy-service :8002]
    U --> CLM[claim-service :8003]
    U --> DOC[document-service :8004]
    U --> FRD[fraud-service :8005]
    U --> NOT[notification-service :8006]

    CLM -->|GET /policies/{id}| POL
    DOC -->|GET /claims/{id}| CLM

    CUS & POL & CLM & DOC & FRD -->|publish| MQ[(RabbitMQ\ninsurance.events)]
    MQ -->|claim.submitted| FRD
    MQ -->|fraud.assessed, document.uploaded| CLM
    MQ -->|all events| NOT

    CUS --- DB1[(customer.db)]
    POL --- DB2[(policy.db)]
    CLM --- DB3[(claim.db)]
    DOC --- DB4[(document.db)]
    DOC --- FS[/STORAGE_ROOT/]
    FRD --- DB5[(fraud.db)]
    NOT --- DB6[(notification.db)]
```

## Layers inside a service

```
<service>_service/
├── main.py            # composition root: create_app(), lifespan, wiring
├── config.py          # Settings from environment
├── api/routes.py      # FastAPI routers  (interface adapters — HTTP)
├── schemas.py         # Pydantic request/response DTOs
├── domain/            # entities, enums, business rules — NO FastAPI / SQLAlchemy imports
├── repository.py      # SQLAlchemy persistence (interface adapter — DB)
├── models.py          # ORM tables
├── events.py          # event handlers (interface adapter — messaging)
└── clients.py         # outbound REST clients (interface adapter — HTTP out)
```

Dependency rule: `api → domain ← repository`. The domain layer is pure Python and is unit tested without a database.

## Shared kernel (`shared/insurance_shared`)

Cross-cutting, business-agnostic code only:

| Module | Purpose |
|---|---|
| `config.py` | `BaseServiceSettings` reading env vars |
| `logging.py` | JSON formatter, correlation-id context var, PII masking |
| `middleware.py` | correlation-id + request logging middleware |
| `security.py` | JWT encode/decode, password hashing, `require_roles` dependency |
| `errors.py` | `DomainError` hierarchy and exception handlers producing the error envelope |
| `db.py` | engine/session factory helpers, `ProcessedEvent` mixin |
| `events.py` | `Event` envelope, `EventBus` protocol, `InMemoryEventBus`, `RabbitMQEventBus` |
| `ai.py` | `LLMClient` protocol, Anthropic implementation, cost accounting |
| `app_factory.py` | builds a FastAPI app with health, error handlers and middleware |

The shared kernel must never import service code and must never contain business rules.

## Key decisions (ADR summary)

| # | Decision | Rationale |
|---|---|---|
| ADR-1 | Database per service (SQLite dev) | Independent deployability; SQLAlchemy keeps Postgres swap trivial |
| ADR-2 | HS256 JWT issued by customer-service, verified locally by all services | No runtime dependency on an auth server; RS256/JWKS on roadmap |
| ADR-3 | Topic exchange, routing key = event type | Consumers subscribe to exactly what they need |
| ADR-4 | `EVENT_BUS=memory` mode | Services and tests run without a broker |
| ADR-5 | Claim → Policy check is synchronous | Business rule "claims require active policy" must be enforced at submit time |
| ADR-6 | AI agents rules-first, LLM optional | Deterministic CI, zero cost baseline, LLM adds nuance where configured |
| ADR-7 | Fraud score copied into claim via event | Claim approval guard needs it locally without a synchronous call |
| ADR-8 | 404 for other customers' resources | Prevents ID enumeration |
| ADR-9 | Same-origin backend-for-frontend gateway (`frontend`, :8000) instead of CORS | Services stay internal; strict CSP possible; one header policy |
| ADR-10 | Fraud data redacted per caller role in claim-service | Authorisation is server-side; the UI can't be trusted to hide data (SEC-11) |
| ADR-11 | Single-process local runtime with a shared in-memory bus | Full event-driven behaviour without Docker, same app factories |
| ADR-12 | No-build vanilla ES-module frontend | No toolchain/supply-chain dependency; CSP-friendly |

The full architecture description (C4 views, trust boundaries, deployment views, risks) is `skill.md` §4.

## Deployment

`docker-compose.yml` runs RabbitMQ + 6 services. Each image is built from the repo root:

```bash
docker build -f services/claim-service/Dockerfile -t insurance/claim-service .
```

Images: `python:3.12-slim`, non-root `app` user, `uvicorn` with health check on `/health`.
