# skill.md — Motor Insurance Claims Management Platform

> Master specification. Every service, agent and test in this repository traces back to a section of this file.
> Development order is fixed: **Specification → Architecture → Context → Agents → Implementation → Testing → Evaluation → Deployment.**
> No code may be written for behaviour that is not specified here or in a service's `specs/` folder.
>
> **Version 1.9 · updated 2026-12-02** — GPT models in Microsoft Foundry as an LLM provider (`azure_openai`, gpt-5-nano
> evaluated, §13). Version 1.8: copilot knowledge from Azure Blob (§13).
> **Version 1.7** — Azure: claim documents in Azure Blob Storage (§8) and Claude on Microsoft
> Foundry as LLM provider (§13), both selectable by configuration. Version 1.6 implemented the adjuster RAG copilot
> (§13, R6); version 1.2 added the System Architecture section (§4).
> See §17 for the change log.

---

## 1. Business Overview

A digital motor-insurance carrier (India, amounts in INR ₹) needs a self-service platform where customers buy
private-car / two-wheeler policies and file claims without visiting a branch. Claims staff (adjusters) review claims,
supported by AI agents that classify claims, flag fraud risk and validate uploaded documents.

| Actor | Goal |
|---|---|
| Customer | Register, buy and renew policies, file and track claims, upload documents, receive notifications |
| Adjuster | Review claims, move them through the lifecycle, run fraud analysis |
| Admin | Everything an adjuster can do, plus create staff accounts |
| AI agents | Classify claims, score fraud risk, validate documents — **advisory only**, never final decisions |

All human actors use the **SecureDrive web app** (§16); the REST APIs remain available for integrations.

Success metrics: claim submission < 5 minutes, first adjuster touch < 24 h, fraud-review coverage = 100 % of claims above threshold.

## 2. Functional Requirements

| ID | Requirement | Owner |
|---|---|---|
| FR-01 | Customer registration with unique email; login returns a JWT | customer-service |
| FR-02 | Customer views and updates own profile | customer-service |
| FR-03 | Admin creates ADJUSTER / ADMIN staff accounts | customer-service |
| FR-04 | Customer purchases a motor policy; premium is calculated server-side | policy-service |
| FR-05 | Customer lists / views own policies; status reflects expiry automatically | policy-service |
| FR-06 | Customer cancels an ACTIVE policy; renews ACTIVE or EXPIRED policy | policy-service |
| FR-07 | Customer submits a claim against an ACTIVE policy they own | claim-service |
| FR-08 | Claim is auto-classified (category + severity) by the Claim Classification Agent | claim-service |
| FR-09 | Customer tracks claim status and history | claim-service |
| FR-10 | Adjuster transitions claims through the lifecycle | claim-service |
| FR-11 | Customer uploads claim documents (PDF/JPEG/PNG) | document-service |
| FR-12 | Every document is checked by the Document Validation Agent | document-service |
| FR-13 | Every submitted claim is scored by the Fraud Detection Agent; adjusters can re-run analysis. Fraud data is visible to staff only | fraud-service |
| FR-14 | Customers receive notifications for registration, policy and claim events; HIGH fraud risk alerts the fraud team | notification-service |
| FR-15 | Customers and staff use a role-aware web app for every capability above | frontend |
| FR-16 | Adjusters see an approval checklist (FIR document, fraud assessment, risk level) before deciding a claim | frontend + claim-service |
| FR-17 | Adjusters and admins ask the copilot about approved policy wording and procedures and get answers with citations (RAG, §13) | claim-service + frontend |

## 3. Non-Functional Requirements

| Category | Requirement |
|---|---|
| Deployability | Each service has its own Dockerfile, database and config; no shared tables |
| Performance | p95 < 200 ms for CRUD endpoints (local, SQLite); AI rule engine < 50 ms per call |
| Availability | Services start without RabbitMQ in `EVENT_BUS=memory` mode; consumers reconnect with back-off |
| Consistency | Eventual consistency between services via events; strong consistency within a service |
| Idempotency | Every event consumer records processed `event_id`s and ignores duplicates |
| Observability | JSON structured logs with `correlation_id` propagated across HTTP and events |
| Security | OWASP ASVS L1 baseline; no secrets in code; PII never logged |
| Testability | ≥ 85 % line coverage per service; all business rules have at least one test |
| Portability | Python 3.12, runs on Linux containers and Windows/macOS dev machines; full stack runs locally without Docker (§15) |
| Usability | Web app works from 360 px wide; business-rule errors shown in plain language with the error code |
| Accessibility | Labelled form controls, keyboard navigation, visible focus, ARIA landmarks (WCAG 2.1 AA intent) |
| Frontend footprint | No build step and no third-party runtime JavaScript; served same-origin with a strict CSP |

## 4. System Architecture

### 4.1 Architectural style

| Principle | How it is applied |
|---|---|
| Microservices by business capability | Six services, each owning one capability and its data (§5); independently built, tested and deployed |
| Clean architecture inside each service | `api → application → domain ← repository`; the domain is pure Python with no FastAPI/SQLAlchemy imports (AR-02) |
| Event-driven integration | State changes are published as versioned events; consumers react asynchronously and idempotently (§10) |
| Synchronous calls only for read-before-write checks | claim → policy ("is this policy ACTIVE and mine?"), document → claim ("is this claim open and mine?") |
| Database per service | No shared tables, no cross-service joins; references are plain IDs (§7) |
| Shared kernel, not shared business logic | `shared/insurance_shared` provides cross-cutting plumbing only (AR-03) |
| Rules-first, advisory AI | Deterministic engines decide by default; Claude is an opt-in enhancer that can only add findings (§13) |
| Backend-for-frontend gateway | The browser talks to one origin (`:8000`); the gateway forwards to services, so no CORS is needed and services stay unexposed |
| 12-factor configuration | Every setting is an environment variable; the same image runs in dev, CI and production |

### 4.2 System context (C4 level 1)

```mermaid
flowchart LR
    customer([Customer<br/>web browser])
    adjuster([Adjuster / Admin<br/>web browser])
    integrator([Partner system<br/>REST client])
    platform[[SecureDrive Insurance Platform]]
    anthropic[(Claude on Microsoft Foundry<br/>or Anthropic API — optional)]
    blob[(Azure Blob Storage<br/>claim documents)]
    email[(Email / SMS provider<br/>roadmap — log sender today)]

    customer -->|buy policies, file claims, upload FIR| platform
    adjuster -->|review, approve, reject, fraud analysis| platform
    integrator -.->|REST + JWT| platform
    platform -.->|structured classification / validation / review<br/>AI_PROVIDER=anthropic| anthropic
    platform -.->|notifications| email
    platform -->|document files| blob
```

### 4.3 Containers (C4 level 2)

```mermaid
flowchart TB
    browser[Web browser<br/>SPA: HTML + CSS + ES modules]
    subgraph edge[Edge]
        fe[frontend :8000<br/>static SPA + /api gateway]
    end
    subgraph svc[Services — FastAPI, Python 3.12]
        cus[customer-service :8001<br/>identity, JWT issuer]
        pol[policy-service :8002<br/>policies, premiums]
        clm[claim-service :8003<br/>claims, lifecycle<br/>Claim Classification Agent<br/>Adjuster Copilot + knowledge.db]
        doc[document-service :8004<br/>uploads<br/>Document Validation Agent]
        frd[fraud-service :8005<br/>Fraud Detection Agent]
        ntf[notification-service :8006<br/>notifications]
    end
    mq{{RabbitMQ<br/>topic exchange insurance.events<br/>+ DLX insurance.events.dlx}}
    subgraph data[Data — one store per service]
        d1[(customer.db)]
        d2[(policy.db)]
        d3[(claim.db)]
        d4[(document.db)]
        fs[/document storage<br/>Azure Blob or STORAGE_ROOT/]
        d5[(fraud.db)]
        d6[(notification.db)]
    end
    llm[(Claude: Foundry or Anthropic API — optional)]

    browser -->|HTTPS, same origin| fe
    fe -->|/api/service/… to /api/v1/…| cus & pol & clm & doc & frd & ntf
    clm -->|GET /policies/id — JWT forwarded| pol
    doc -->|GET /claims/id — JWT forwarded| clm
    cus & pol & clm & doc & frd -->|publish| mq
    mq -->|claim.submitted| frd
    mq -->|fraud.assessed, document.uploaded| clm
    mq -->|all events| ntf
    cus --- d1
    pol --- d2
    clm --- d3
    doc --- d4
    doc --- fs
    frd --- d5
    ntf --- d6
    clm & doc & frd -.-> llm
```

| Container | Technology | Responsibility | Scales by |
|---|---|---|---|
| frontend | FastAPI + StaticFiles + httpx (async) | Serve SPA, same-origin gateway, security headers | Stateless replicas |
| customer-service | FastAPI, SQLAlchemy, PyJWT | Registration, login, profiles, roles, token issuance | Stateless replicas (DB is the limit) |
| policy-service | FastAPI, SQLAlchemy | Quotes, purchase, lazy expiry, cancel, renew | Stateless replicas |
| claim-service | FastAPI, SQLAlchemy, pika | Submission rules, AI triage, lifecycle guards, history, adjuster copilot (RAG) | Replicas + competing consumers on its queue; knowledge index read-only at request time |
| document-service | FastAPI, SQLAlchemy, Azure Blob Storage (local disk in dev) | Magic-byte checks, storage, AI validation, download | Stateless replicas with `STORAGE_BACKEND=azure_blob` |
| fraud-service | FastAPI, SQLAlchemy, pika | Scoring on `claim.submitted`, manual re-run, history | Competing consumers |
| notification-service | FastAPI, SQLAlchemy, pika | Templates, contact cache, delivery, read state | Competing consumers |
| RabbitMQ | 3.13, durable topic exchange | At-least-once event delivery, dead-lettering | Clustered broker (production) |

### 4.4 Components inside a service (C4 level 3)

```mermaid
flowchart LR
    http[HTTP request] --> mw[app_factory middleware<br/>correlation id · access log · error envelope]
    mw --> routes[api/routes.py<br/>FastAPI routers, auth dependencies]
    routes --> app[application.py<br/>use cases, orchestration]
    app --> domain[domain/<br/>entities, enums, business rules<br/>pure Python]
    app --> ai[ai/agent-name/<br/>rules engine + optional LLM]
    app --> repo[repository.py + models.py<br/>SQLAlchemy]
    app --> clients[clients.py<br/>REST adapters to other services]
    routes -->|after commit| bus[EventBus<br/>memory / RabbitMQ]
    events[events.py<br/>idempotent consumers] --> repo
    bus --> events
    repo --> db[(service DB)]
```

| Layer | Depends on | Must not depend on | Tested by |
|---|---|---|---|
| `domain/` | `insurance_shared.errors` only | FastAPI, SQLAlchemy, HTTP, other services | Unit tests (pure, fast) |
| `ai/<agent>/` | Pydantic, `insurance_shared.ai` | Persistence, HTTP routes | Unit tests + AI eval harness |
| `application.py` | domain, repository, clients, ai | FastAPI request objects | Integration tests |
| `api/routes.py` | application, schemas, shared security | SQL, business rules | Integration + contract tests |
| `repository.py`, `models.py` | SQLAlchemy | FastAPI | Integration tests |
| `clients.py`, `events.py` | shared `http` / `events` / `db` | Other services' packages (AR-01) | Integration + E2E tests |
| `main.py` | everything (composition root) | — | Contract tests (OpenAPI) |

The enforced subset of these rules lives in `tests/unit/test_architecture.py`.

### 4.5 Shared kernel (`shared/insurance_shared`)

| Module | Provides |
|---|---|
| `config.py` | `BaseServiceSettings.from_env()`, prod guard for weak `JWT_SECRET` |
| `app_factory.py` | App skeleton: correlation-id middleware, access log, error envelope, `/health`, `/ready` |
| `security.py` | PBKDF2 hashing, JWT issue/verify, `Principal`, `require_roles` |
| `errors.py` | Framework-free `DomainError` hierarchy mapped to HTTP status codes |
| `db.py` | Engine/session factory, `UTCDateTime`, `ProcessedEventMixin` + `claim_event` idempotency |
| `events.py` | `Event` envelope, `InMemoryEventBus`, `RabbitMQEventBus` (publisher confirms, reconnecting consumer, DLX) |
| `http.py` | `ServiceClient` with timeouts, JWT and correlation-id forwarding, 404 → `None`, failures → 503 |
| `logging.py` | JSON formatter, correlation context, PII/secret masking |
| `ai.py` | `LLMClient` protocol, `AnthropicLLMClient` (structured outputs, refusal handling), cost accounting, prompt loader |
| `testing.py` | Token, PDF/JPEG/PNG builders for tests |

### 4.6 Communication patterns

| Pattern | Used for | Guarantees | Failure behaviour |
|---|---|---|---|
| Browser → gateway → service (REST) | All user actions | Same origin; allow-listed headers; JWT verified by each service | Upstream down → 503 `UPSTREAM_UNAVAILABLE` |
| Service → service (REST, sync) | Read-before-write checks only | 5 s timeout; caller's JWT forwarded, so ownership is enforced by the owning service | 404 → treated as "not found"; other errors → 503 to the caller |
| Events (RabbitMQ topic) | Every cross-service reaction | Published after commit, persistent messages, at-least-once; consumers idempotent by `event_id` | Handler error → nack without requeue → dead-letter exchange; consumer reconnects with back-off |
| LLM call (optional) | Advisory AI refinement | Pydantic structured output; evidence must name input fields | Refusal / error / invalid output → rules result, `ai.fallback` logged |

### 4.7 Request path — what happens on "Submit claim"

```mermaid
sequenceDiagram
    participant B as Browser (SPA)
    participant G as frontend gateway
    participant C as claim-service
    participant P as policy-service
    participant Q as event bus
    participant F as fraud-service
    participant N as notification-service
    B->>G: POST /api/claim/claims (Bearer JWT)
    G->>C: POST /api/v1/claims (Authorization, X-Correlation-ID)
    C->>C: verify JWT, role CUSTOMER
    C->>P: GET /api/v1/policies/{id} (same JWT)
    P-->>C: policy (404 if not the caller's)
    C->>C: BR checks · Claim Classification Agent · persist + history · commit
    C->>Q: claim.submitted
    C-->>G: 201 ClaimOut (fraud = null for customers)
    G-->>B: 201 + X-Correlation-ID
    Q->>F: claim.submitted → Fraud Detection Agent → fraud.assessed
    Q->>C: fraud.assessed → store score / HIGH ⇒ review required
    Q->>N: claim.submitted, fraud.assessed → notifications / fraud-team alert
```

The same `correlation_id` appears in every log line and event along this path (verified by
`tests/integration/test_end_to_end.py::test_correlation_id_flows_through_http_and_events`).

### 4.8 Security architecture (trust boundaries)

| Boundary | Threat | Control |
|---|---|---|
| Internet → browser app | XSS, clickjacking, token theft | Escaped rendering, CSP `default-src 'self'`, `frame-ancestors 'none'`, token in `sessionStorage` (SEC-12) |
| Browser → gateway | Header smuggling, path traversal to internal routes | Header allow-list both ways, `..` rejected, fixed service map (SEC-13) |
| Gateway → services | Forged identity, privilege escalation | Every service verifies the JWT itself; RBAC per endpoint; 404 for foreign resources (SEC-01, SEC-04) |
| Service → service | Confused deputy | The caller's JWT is forwarded, so the owning service applies its own ownership checks |
| Uploads → storage | Malware, polyglots, traversal | Magic bytes, size limit, sanitised names, storage-root containment, never served inline (SEC-06) |
| Customer text → LLM | Prompt injection | Delimited untrusted input, closing-tag stripping, schema validation, catalogue-only codes, add-only merge (SEC-10) |
| Services → customers | Leaking fraud-model internals | `fraud` block redacted for customers; fraud alerts go only to staff (SEC-11) |
| Logs | PII / secret leakage | JSON formatter masks email/phone, redacts passwords/tokens (SEC-07) |

### 4.9 Deployment views

| View | Topology | Event transport | Storage | Status |
|---|---|---|---|---|
| Local, no Docker (`scripts/run_local.py`) | One Python process, 7 uvicorn servers on `:8000–8006` | One shared `InMemoryEventBus` | SQLite files in `data/local/`, files in `data/local/storage/` | Running and verified |
| Docker Compose (`docker-compose.yml`) | 7 containers + RabbitMQ, non-root, health-checked | RabbitMQ topic exchange | Named volumes per service | Defined; image build verified in CI only |
| Production target (Azure) | Containers behind an ingress/TLS terminator; ≥ 2 replicas per service; Managed Identity per service | Managed / clustered RabbitMQ | PostgreSQL per service (R1), Azure Blob Storage for documents, Claude on Microsoft Foundry, Key Vault for `JWT_SECRET` and any keys | Storage and LLM implemented; rest roadmap |

```mermaid
flowchart LR
    user([Users]) -->|HTTPS| ingress[Ingress / TLS]
    ingress --> fe[frontend ×2]
    fe --> services[6 services ×2 each]
    services --> pg[(PostgreSQL per service)]
    services --> mq{{RabbitMQ cluster}}
    services --> s3[(Azure Blob Storage)]
    services -.-> secrets[[Secrets manager]]
    services -.-> obs[[Log aggregation<br/>JSON logs by correlation_id]]
```

### 4.10 Quality-attribute tactics

| Attribute | Tactics |
|---|---|
| Availability | Services start and serve reads without the broker; consumers reconnect with exponential back-off; failed messages are dead-lettered instead of blocking the queue |
| Scalability | Stateless HTTP tier; per-service queues allow competing consumers; DB per service avoids a shared bottleneck |
| Performance | Rules engines < 1 ms p95; lazy policy-expiry evaluation; no synchronous AI dependency on the request path by default |
| Modifiability | Clean-architecture layers, ports for storage/LLM/email/event bus, versioned event envelope (AR-07), contract tests block breaking API changes |
| Observability | One JSON log format, correlation id across HTTP and events, `/health` and `/ready` on every container |
| Testability | Composition roots accept fakes (policy/claim gateways, bus, storage, LLM); the whole platform runs in one test process |
| Security | Defence in depth across the boundaries in §4.8; SAST, dependency audit and secret scanning in CI |

### 4.11 Architecture decisions

ADR-1 … ADR-8 are recorded in `docs/architecture.md`. Decisions added since:

| # | Decision | Rationale |
|---|---|---|
| ADR-9 | Same-origin backend-for-frontend gateway instead of CORS | Services never need to be internet-facing; one origin makes a strict CSP possible; one place for header policy |
| ADR-10 | Redact fraud data per caller role in claim-service (not only in the UI) | Authorisation belongs on the server; the UI cannot be trusted to hide data (SEC-11) |
| ADR-11 | Single-process local runtime with a shared in-memory bus | Full event-driven behaviour on machines without Docker; same app factories as production |
| ADR-12 | No-build vanilla ES-module frontend | No supply-chain or toolchain dependency; CSP-friendly; fast to load |

### 4.12 Known architectural constraints and risks

| Constraint / risk | Impact | Mitigation / plan |
|---|---|---|
| Events published after commit without an outbox | A crash between commit and publish loses that event | Outbox pattern (R3) |
| SQLite in dev | Single writer; not for multi-replica deployments | PostgreSQL per service (R1) |
| Local file storage in dev | document-service cannot scale horizontally with `STORAGE_BACKEND=local` | Use `azure_blob` for any multi-replica deployment (done); virus scanning still R5 |
| HS256 shared secret | Every service can mint tokens if compromised | RS256 + JWKS with only customer-service holding the private key (R4) |
| In-memory bus in local mode | Events lost on restart; single process only | Local/dev only; RabbitMQ in compose and production |
| `pika` blocking publisher shared across threads (lock-serialised) | Throughput ceiling under heavy publish load | Per-thread channels or an async client if load testing shows contention |

## 5. Service Boundaries

| Service | Owns (system of record) | Port | Never owns |
|---|---|---|---|
| customer-service | Customers, credentials, roles, JWT issuance | 8001 | Policies, claims |
| policy-service | Policies, premiums, policy state | 8002 | Customer profile data |
| claim-service | Claims, claim status history, classification, copilot knowledge index (separate DB) | 8003 | Fraud scores (only a copy), documents |
| document-service | Document metadata + files on disk, validation result | 8004 | Claim status |
| fraud-service | Fraud assessments, signals | 8005 | Claim status |
| notification-service | Notifications, contacts (from events), delivery status | 8006 | Anything else |
| frontend | Nothing — SPA + same-origin API gateway (stateless) | 8000 | Any data or business rule |

Rules: a service reads another service's data **only** via its REST API or via events. Cross-service foreign keys are
plain IDs (UUID strings) with no database constraint. The frontend never enforces business rules; it mirrors them for
guidance only and always defers to the API's answer.

## 6. API Contracts

All APIs: REST + JSON, base path `/api/v1`, Bearer JWT, errors in the shared envelope:

```json
{"error": {"code": "POLICY_NOT_ACTIVE", "message": "Claims require an active policy", "details": {}}, "correlation_id": "…"}
```

| Service | Endpoints (summary — full contract in `services/<svc>/specs/api-spec.md`) |
|---|---|
| customer | `POST /auth/register`, `POST /auth/login`, `GET/PUT /customers/me`, `GET /customers/{id}` (staff), `POST /admin/staff` |
| policy | `POST /policies/quote`, `POST /policies`, `GET /policies`, `GET /policies/{id}`, `POST /policies/{id}/cancel`, `POST /policies/{id}/renew` |
| claim | `POST /claims`, `GET /claims`, `GET /claims/{id}`, `GET /claims/{id}/history`, `POST /claims/{id}/transition`, `POST /assistant/ask` (staff) |
| document | `POST /claims/{claim_id}/documents`, `GET /claims/{claim_id}/documents`, `GET /documents/{id}`, `GET /documents/{id}/content` |
| fraud | `POST /fraud/analyze`, `GET /fraud/assessments/{claim_id}`, `GET /fraud/assessments/{claim_id}/history` |
| notification | `GET /notifications`, `POST /notifications/{id}/read` |

Every service also exposes `GET /health` and `GET /ready` (unauthenticated). Money is serialised as a decimal string (`"60000.00"`).
A claim's `fraud` block is `null` for CUSTOMER callers (BR-CLM-017 / SEC-11).
Contracts are frozen per major version; breaking changes require `/api/v2`. Contract tests live in `tests/api-contract/`.

**Frontend gateway** (`frontend/specs/ui-spec.md`): `/api/<service>/<path>` on port 8000 forwards to
`<SERVICE_URL>/api/v1/<path>` for `service ∈ {customer, policy, claim, document, fraud, notification}`, passing only
`Authorization`, `Content-Type`, `X-Correlation-ID` upstream and `Content-Type`, `Content-Disposition`, `X-Correlation-ID`
back. Unknown service → 404 `UNKNOWN_SERVICE`; `..` segments → 400 `INVALID_PATH`; upstream down → 503 `UPSTREAM_UNAVAILABLE`.

## 7. Database Strategy

- **Database-per-service**, SQLite file per service in local dev (`DATABASE_URL=sqlite:///./data/<svc>.db`), SQLAlchemy 2.x ORM so the
  same models run on PostgreSQL in production by changing `DATABASE_URL`.
- Primary keys: UUID4 strings. Timestamps: UTC, ISO-8601. Money: `NUMERIC(12,2)` / Python `Decimal` — never float.
- Schema is created on startup (`create_all`) in dev; Alembic migrations are on the roadmap (Phase R1).
- Local runtime keeps the SQLite files in `data/local/` (delete the folder for a clean start).
- Each consuming service has a `processed_events` table for idempotency.
- Tests use in-memory SQLite with `StaticPool`.

## 8. Document Storage Strategy

- Files stored on local disk under `STORAGE_ROOT/<claim_id>/<document_id>.<ext>`; original filename kept only as sanitised metadata.
- Allowed types: `application/pdf`, `image/jpeg`, `image/png`; verified by **magic bytes**, not by client-declared content type.
- Max size 10 MB (configurable `MAX_UPLOAD_BYTES`); empty files rejected.
- SHA-256 stored for integrity and duplicate detection.
- Storage is behind a `StorageBackend` interface (`save` / `load` bytes). Two backends exist (BR-DOC-012):
  - `local` (default, dev): `STORAGE_ROOT/<claim_id>/<document_id>.<ext>`.
  - `azure_blob`: private container `AZURE_STORAGE_CONTAINER` (default `claim-documents`), blob name = the same key,
    content type and `attachment` disposition set, never overwritten. Auth: `AZURE_STORAGE_ACCOUNT_URL` with Entra ID
    (`DefaultAzureCredential` → Managed Identity in Azure, `az login` locally; role *Storage Blob Data Contributor*) or
    `AZURE_STORAGE_CONNECTION_STRING` (account key or Azurite). The container is created at start-up when the
    identity is allowed to; otherwise infrastructure must create it.
- Files are never exposed through public or SAS URLs; every download goes through the service's ownership check.
  Storage outage → 503 `STORAGE_UNAVAILABLE`.
- Downloads are streamed and authorised (owner or staff only).

## 9. Security Requirements

| ID | Requirement |
|---|---|
| SEC-01 | JWT HS256 issued by customer-service; `JWT_SECRET` from environment (≥ 32 chars outside dev); 60 min expiry; claims `sub, email, role, iss, iat, exp, jti` |
| SEC-02 | Passwords hashed with PBKDF2-HMAC-SHA256, 390 000 iterations, 16-byte salt; constant-time comparison |
| SEC-03 | Password policy: ≥ 10 chars, upper, lower, digit |
| SEC-04 | RBAC roles: `CUSTOMER`, `ADJUSTER`, `ADMIN`; customers only see their own resources (404 — not 403 — on other customers' resources to avoid enumeration) |
| SEC-05 | Input validation via Pydantic with explicit length limits; unknown fields rejected on write models |
| SEC-06 | Upload hardening: magic-byte check, size limit, filename sanitisation, no path traversal, files never executed |
| SEC-07 | No PII or secrets in logs (passwords, tokens, full email, phone are masked) |
| SEC-08 | Login failures return a generic message; no user enumeration |
| SEC-09 | Containers run as non-root; dependencies scanned by `pip-audit`; code scanned by `bandit` in CI |
| SEC-10 | LLM inputs are treated as untrusted; prompt-injection resistant prompts; LLM output is schema-validated and cannot change claim status |
| SEC-11 | Fraud scores, risk levels and signals are staff-only — never returned to or shown to customers (prevents claimants learning to evade scoring) |
| SEC-12 | Web app: all API data HTML-escaped before rendering; no inline scripts/styles; CSP `default-src 'self'`, `frame-ancestors 'none'`, `nosniff`, `no-referrer`; JWT kept in `sessionStorage`; 401 ⇒ sign-out |
| SEC-13 | Gateway forwards allow-listed headers only (no cookies, no upstream `Server`/`Set-Cookie`) and rejects path traversal |

## 10. Event Flows

Exchange `insurance.events` (topic, durable). Routing key = event type. Envelope:

```json
{"event_id": "uuid", "event_type": "claim.submitted", "version": 1, "occurred_at": "ISO-8601",
 "producer": "claim-service", "correlation_id": "uuid", "payload": {…}}
```

| Event | Producer | Consumers |
|---|---|---|
| `customer.registered` | customer | notification |
| `policy.purchased`, `policy.cancelled`, `policy.renewed` | policy | notification |
| `claim.submitted` | claim | fraud, notification |
| `claim.status_changed` | claim | notification |
| `document.uploaded` | document | claim (FIR tracking), notification |
| `fraud.assessed` | fraud | claim, notification |

See `docs/event-flow.md` for sequence diagrams.

## 11. Logging Standards

- One JSON object per line on stdout: `timestamp, level, service, logger, message, correlation_id` + event-specific fields.
- `X-Correlation-ID` header accepted or generated; returned on every response; copied into every published event.
- Every request logs `http.request` with `method, path, status_code, duration_ms`.
- Levels: `INFO` business events, `WARNING` rule violations / degraded mode, `ERROR` unexpected failures (with stack trace).
- Never log request bodies, passwords, tokens or unmasked PII.

## 12. Testing Standards

| Layer | Location | Tooling | Gate |
|---|---|---|---|
| Unit | `services/<svc>/tests/unit`, `tests/unit` | pytest | 100 % of business rules covered |
| Integration | `services/<svc>/tests/integration`, `tests/integration` | pytest + FastAPI TestClient + in-memory bus | All acceptance criteria green |
| API contract | `tests/api-contract` | pytest vs OpenAPI + contract JSON | No breaking change |
| AI evals | `tests/ai-evals` | pytest harness, Promptfoo, DeepEval | Accuracy ≥ 0.85, precision ≥ 0.80, 0 regressions, 0 hallucinations |
| Performance | `tests/performance` | pytest latency budgets (+ `locustfile.py` for load) | p95 within NFR budget |
| Frontend | `frontend/tests`, JS syntax check in CI | pytest + `node --check` | Gateway rules FE-GW-001…005, CSP-safe markup |
| Architecture | `tests/unit/test_architecture.py` | AST import analysis | AR-01…03, AR-12, SDD spec files present |

Every test name or docstring references the spec item it verifies (`BR-CLM-002`, `AC-POL-004`, …).

**CI pipeline** (`.github/workflows/ci.yml`): 1 Lint (ruff + JS syntax) → 2 Unit (+ frontend) → 3 Integration
(coverage ≥ 85 %) → 4 API contract → 5 Harness evaluation (pytest gates, scorecard, Promptfoo; Claude-mode + DeepEval
on `main` when `ANTHROPIC_API_KEY` is configured) → 6 Security (bandit, pip-audit, gitleaks) → 7 Docker build + smoke
test for 6 services and the frontend.

**Current status (2026-12-01):** 357 tests pass, 1 skipped (DeepEval, needs `deepeval` + credentials); 96 % line coverage;
integration-only coverage 88.8 %; ruff clean; bandit 0 medium/high.

## 13. AI Components

| Agent | Lives in | Input | Output | Mode |
|---|---|---|---|---|
| Claim Classification Agent | claim-service | description, amount, incident data | `category`, `severity`, `confidence`, `evidence[]` | rules (default) or Claude |
| Fraud Detection Agent | fraud-service | claim + policy facts, history | `score 0-100`, `risk_level`, `signals[]` | rules (default) or Claude-assisted narrative |
| Document Validation Agent | document-service | doc type, file facts, extracted text, claim context | `status VALID/INVALID/NEEDS_REVIEW`, `issues[]` | rules (default) or Claude |
| Adjuster Copilot Agent | claim-service | staff question, retrieved passages, optional minimal claim context | `answer`, `supported`, `citations[]` | rules (extractive, default) or Claude |

Principles:
1. **Deterministic first.** A rules engine is always available and is the CI baseline; the LLM path is opt-in (`AI_PROVIDER=anthropic`).
2. **Advisory only.** Agents never change claim status; they produce data that business rules consume.
3. **Grounded output.** Every output carries `evidence[]` naming the input fields it relied on; evidence pointing to fields not in the input counts as a hallucination.
4. **Schema-validated.** LLM responses are parsed with Pydantic structured outputs; any invalid/refused response falls back to the rules engine.
5. **Measured.** Each agent ships with `agent.md`, `prompt.md`, `evaluation-dataset.json` and harness tests.
6. **Add, never remove.** In LLM mode the model may only add findings/signals from a fixed catalogue; deterministic
   floors (e.g. amount ≥ ₹2,00,000 ⇒ HIGH severity) and hard document failures can't be overridden.

LLM settings: `AI_PROVIDER=rules` (default) | `anthropic` (Claude API) | `foundry` (Claude on Microsoft Foundry) |
`azure_openai` (GPT deployments in Microsoft Foundry via the `openai` SDK: `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY` or
Entra ID, `AZURE_OPENAI_REASONING_EFFORT`, default `low`),
`AI_MODEL` (default `claude-opus-5-5`; on Foundry the **deployment name**), official `anthropic` SDK with Pydantic
structured outputs (`messages.parse`); refusals, API errors and credential errors fall back to rules. Cost is tracked
per call (`AI_PRICING_MODEL` names the model when a Foundry deployment has a custom name). Foundry uses
`AnthropicFoundry` from `insurance_shared.ai`: `ANTHROPIC_FOUNDRY_RESOURCE` (or `ANTHROPIC_FOUNDRY_BASE_URL`) and
`ANTHROPIC_FOUNDRY_API_KEY`; with no key it authenticates with Microsoft Entra ID (`DefaultAzureCredential`, scope
`https://ai.azure.com/.default`, role *Foundry User* / *Cognitive Services User*). The same setting drives all four
agents, including the adjuster copilot.

Agent artefacts: `services/<svc>/<pkg>/ai/<agent>/{agent.md, prompt.md, evaluation-dataset.json, agent.py}`.
Harness: `tests/ai-evals/` (`eval_harness.py`, per-agent gates, `baselines/`, `promptfoo/`, `deepeval_suite/`);
scorecard `python scripts/run_evals.py`; baselines change only with `--update-baseline --reason "…"`.

**Measured results — rules mode, baseline v1.0.0:**

| Agent | Cases | Accuracy | Macro precision | p95 latency | Hallucinations | Regressions | Cost |
|---|---|---|---|---|---|---|---|
| Claim Classification | 36 | 1.000 | 1.000 | < 1 ms | 0 | 0 | ₹0 |
| Fraud Detection | 30 | 0.967 | 0.980 (HIGH precision/recall 1.0) | < 1 ms | 0 | 0 | ₹0 |
| Document Validation | 30 | 1.000 | 1.000 | < 1 ms | 0 | 0 | ₹0 |
| Adjuster Copilot (retrieval + answer) | 32 | 0.969 | 0.929 | ≈ 8 ms | 0 | 0 | ₹0 |

**Measured results — `AI_PROVIDER=azure_openai`, deployment `gpt-5-nano` (Foundry-Ishita, 2026-12-02):**

| Agent | Cases | Accuracy | Macro precision | p95 latency | Hallucinations | Gate | Cost / 1k calls |
|---|---|---|---|---|---|---|---|
| Claim Classification | 36 | 0.889 | 0.989 | 2.5 s | 0 | FAIL (4 regressions, mostly severity) | $0.13 |
| Fraud Detection | 30 | 0.967 | 0.980 | 4.3 s | 0 | PASS | $0.23 |
| Document Validation | 30 | 0.933 | 0.933 | 4.4 s | 0 | FAIL (2 regressions: dv-017, dv-021) | $0.10 |
| Adjuster Copilot | 32 | 0.969 | 0.929 | 3.0 s | 0 | PASS | $0.10 |

gpt-5-nano is below the rules baseline for claim and document agents; the deterministic floors still protect outcomes.
Copilot claim context omits triage severity: in live tests gpt-5-nano read "severity HIGH" as "fraud risk HIGH".

Known misses, kept visible rather than tuned away: `fd-027` (SIU label MEDIUM, rules score 25 = LOW) and `cp-015`
("how quickly should an adjuster first contact the customer" scores 0.11, just under the 0.12 relevance threshold, so
the copilot declines). Copilot extra metrics: citation hit rate 0.96, refusal accuracy on out-of-scope questions 1.0.
Promptfoo run on the fraud dataset agrees with the pytest harness (29/30). Claude mode has not yet been evaluated
(no credentials in the dev environment).

### Retrieval-Augmented Generation — adjuster copilot (implemented, R6)

The first RAG use case is an **adjuster copilot** that answers questions about approved policy wording, claims
procedures and internal guidance, with citations. It is a separate advisory capability, not an extension of claim
classification or a source of claim decisions.

For the first implementation, place the staff-facing retrieval and answer orchestration in `claim-service`, behind
its API and application layers. The frontend calls it through the existing same-origin gateway. Keep the vector
index logically separate from the claim database; do not put retrieval business logic or a vector-store dependency in
`shared/insurance_shared`. A dedicated knowledge service can be considered later if multiple services need the same
ingestion and retrieval capability.

```text
                    TRUSTED KNOWLEDGE INGESTION
  Approved policy documents / SOPs
                  │
                  ▼
  Extract text → split into chunks → add metadata
                  │
                  ▼
         Create embeddings and index
                  │
                  ▼
       Vector store + source documents
                  ▲
                  │ retrieve relevant chunks
                  │
Adjuster → Web app → Frontend gateway → Claim-service RAG endpoint
                                            │
                                   authenticate staff
                                   retrieve relevant context
                                   optionally add claim context
                                            │
                                            ▼
                                     LLM generates answer
                                            │
                                            ▼
                              Answer + citations to adjuster
```

#### How RAG works in this project

RAG is **implemented in claim-service** without changing the six-service topology: an operator-run ingestion command
(`python -m claim_service.rag.ingest knowledge/`) and a staff-only endpoint `POST /api/v1/assistant/ask`
(rules BR-CLM-018 … BR-CLM-025 in `services/claim-service/specs/`). The steps below are the design; **As built**
further down records the concrete choices.

**Ingestion path (offline/admin-controlled):**

1. An administrator supplies approved policy wording, claims SOPs or internal guidance. Customer uploads are not
   eligible for this shared knowledge corpus.
2. The ingestion job extracts text, preserving page or section references, splits it into retrievable chunks and
   attaches source, product, version, effective-date and access-scope metadata.
3. An embedding model converts each chunk into a vector. The job stores the vector, chunk text and metadata in a
   vector index separate from the claim-service relational database, while retaining the source document for citation.
4. Each version of a source is stored separately. Retrieval uses only the newest version already in effect, so an
   older version stops being returned on the day the newer one takes effect.

**Question path (online):**

1. The adjuster submits a question in the web app. The frontend calls the claim-service through the existing
   frontend gateway (`/api/claim/...`); the gateway forwards the user's authorization and correlation headers.
2. The claim-service authenticates the JWT and checks the caller's `ADJUSTER` or `ADMIN` role before retrieval.
   If `claim_id` is supplied, it also verifies access to that claim and obtains only the claim context needed for
   the question from its own data. Any facts owned by another service must be read through that service's API.
3. The service embeds the question and searches the vector index. It filters results by the caller's access scope,
   product and effective version, then selects the most relevant chunks.
4. The service builds a prompt from the question, retrieved passages and optional authorized claim context. The LLM
   receives those passages as untrusted reference material, not instructions. It must not be given unrelated claims
   or customer-uploaded documents through the shared knowledge index.
5. The service returns an answer and citations (source, section and version). If retrieval finds no adequate
   support, it says so rather than inventing an answer. If the knowledge index fails, the request fails with 503.
   If the LLM fails or cites something it was not given, the agent returns the extractive (rules) answer, which is
   always cited. An uncited answer is never returned.

This keeps retrieval and prompt orchestration in claim-service, the browser on the existing gateway, and embeddings
and vectors out of the claims database. Ingestion can start as an operator-run command; a separate knowledge service
is only warranted if multiple services later need a shared ingestion and retrieval API.

Ingestion accepts only approved knowledge sources. Each indexed chunk carries source document, page or section,
product, version, effective date and access-scope metadata where applicable. Retrieval filters by the caller's
authorization and relevant product/version so obsolete or unauthorized content is not returned. Customer-uploaded
claim documents are untrusted evidence and are **not** added to the shared knowledge index; any later claim-specific
document retrieval must be separately scoped and authorized against that claim.

The assistant returns citations and indicates when retrieved material is insufficient to answer. Retrieved text is
untrusted reference content, not model instructions. RAG responses must never change claim status, override
deterministic business rules, or replace adjuster judgment. Keep the vector store and LLM credentials server-side.
The initial vector-store and embedding-provider choice is an implementation decision; a local vector store is
sufficient for a prototype, while PostgreSQL with `pgvector` or a managed vector database may suit production.

#### As built (v1.6)

| Decision | Choice | Why / how to change |
|---|---|---|
| Sources | Markdown/text files in `knowledge/` or the private Azure Blob container `knowledge` (`--publish` uploads approved files, `--from-blob` ingests; `KNOWLEDGE_SOURCE=azure_blob` in local runs), with front matter (`source_id`, `title`, `version`, `effective_date`, `product`, `scope`, `approved: true`). The shipped files are **samples** written from §5–§10 rules | Replace with the insurer's real wording. PDF extraction is not supported yet |
| Chunking | Split at `##` sections, ≤ 900 chars, never across a section; section heading is the citation | `claim_service/rag/chunking.py` |
| Embeddings | `HashingEmbedder`: deterministic hashed word + bigram features, 4096 dims, no network or key | Works offline and in CI. A hosted embedding model can implement `Embedder`; vectors carry `embedding_model`, so re-ingest after switching |
| Vector store | `KnowledgeIndex`: separate SQLite file `knowledge.db` (beside `claim.db`), sparse vectors as JSON, brute-force cosine | Fine for thousands of chunks; swap for PostgreSQL + `pgvector` behind the same methods |
| Retrieval | top-k 4, relevance threshold 0.12 (`RAG_TOP_K`, `RAG_MIN_SCORE`); filters by role scope, product, newest effective version | Threshold tuned on the eval set; re-run evals after changing |
| Answer (default) | Rules mode: extractive answer quoting the most relevant sentences of the top 3 passages, each cited | Zero cost, deterministic |
| Answer (`AI_PROVIDER=anthropic`) | Claude writes the answer from labelled passages (`P1…Pn`) with structured output; citations validated against the retrieved set | Not yet evaluated with credentials (same as V2) |
| Claim context | Status, category, severity, amount, FIR flags, `fraud_review_required` — never description, customer data or fraud score | BR-CLM-023 |
| UI | "Ask the copilot" card on the staff claim page, with suggested questions and a numbered source list | `frontend/frontend_app/static/js/views/claim-detail.js` |
| Runtime | `scripts/run_local.py` ingests `knowledge/` at start-up; the Docker image includes `knowledge/` for `python -m claim_service.rag.ingest /app/knowledge` | |

#### Project-level architecture with RAG (as built, R6)

This view places the adjuster copilot inside the **existing** platform. Nothing new faces the internet: the browser
still talks only to the frontend gateway, and RAG lives inside `claim-service`. Parts added for RAG have dashed
borders.

```mermaid
flowchart TB
    subgraph actors[Actors]
        customer([Customer])
        adjuster([Adjuster / Admin])
        operator([Admin / operator<br/>knowledge owner])
    end

    subgraph edge[Edge]
        fe["frontend :8000<br/>SPA + /api gateway<br/>NEW: Copilot panel on staff claim detail"]
    end

    subgraph svc[Services]
        cus[customer-service :8001<br/>JWT issuer]
        pol[policy-service :8002]
        doc[document-service :8004]
        frd[fraud-service :8005]
        ntf[notification-service :8006]
        subgraph clm[claim-service :8003]
            clmcore[Claims API + lifecycle<br/>Claim Classification Agent]
            rag["NEW: Assistant API<br/>POST /api/v1/assistant/ask<br/>retriever + Adjuster Copilot Agent"]
        end
    end

    subgraph ingest[Trusted knowledge ingestion — offline]
        src[/"knowledge/ approved sources<br/>policy wordings, claims SOPs, guidance"/]
        job["NEW: ingestion command<br/>extract → chunk → metadata → embed"]
    end

    subgraph data[Data]
        d3[(claim.db<br/>claims, history)]
        vec[("NEW: knowledge index · knowledge.db<br/>sources + chunks + sparse vectors<br/>SQLite → pgvector in prod")]
        srcstore[/"NEW: source text<br/>knowledge_sources.content"/]
        other[(customer / policy / document /<br/>fraud / notification DBs)]
    end

    mq{{Event bus<br/>memory / RabbitMQ}}
    llm[(Anthropic API<br/>Claude)]
    emb[("NEW: embedding model<br/>local HashingEmbedder (swappable)")]

    customer & adjuster -->|HTTPS same origin| fe
    operator -->|approves + runs| job
    src --> job
    job --> emb
    job -->|upsert chunks, retire old versions| vec
    job --> srcstore

    fe -->|/api/claim/claims/…| clmcore
    fe -->|/api/claim/assistant/ask<br/>ADJUSTER / ADMIN only| rag
    fe --> cus & pol & doc & frd & ntf

    clmcore --- d3
    rag -->|claim context, after access check| d3
    rag -->|embed question| emb
    rag -->|filtered similarity search| vec
    rag -.->|cited source refs| srcstore
    rag -->|question + passages + context<br/>structured output| llm
    clmcore -.->|optional classification| llm
    clmcore -->|policy check| pol
    doc -->|claim check| clmcore
    cus & pol & clmcore & doc & frd -->|publish| mq
    mq --> frd & ntf & clmcore
    cus & pol & doc & frd & ntf --- other

    classDef planned stroke-dasharray: 5 5
    class rag,job,vec,srcstore,emb,src planned
```

**Where the code is (follows the §4.4 layering; enforced in `tests/unit/test_architecture.py`):**

| Piece | Location | Layer rule |
|---|---|---|
| Copilot UI | `frontend/frontend_app/static/js/views/claim-detail.js` (`copilotCard`, staff only) | Escaped rendering (SEC-12); citations shown as text, never as HTML |
| Gateway | Unchanged — `/api/claim/assistant/ask` → claim-service `/api/v1/assistant/ask` | No new route or exposed service |
| Assistant route | `claim_service/api/assistant_routes.py` | `require_roles(ADJUSTER, ADMIN)`; no retrieval logic in the route |
| Use case | `claim_service/application.py` → `ask_assistant()`, `claim_context()` | Authorize → load claim context → retrieve → call agent → map citations; read-only |
| Retrieval | `claim_service/rag/` — `chunking.py`, `embeddings.py`, `passage.py`, `store.py`, `retriever.py`, `ingest.py` | `Embedder` port + local adapter; **not** in `insurance_shared` |
| Copilot agent | `claim_service/ai/adjuster_copilot/{agent.md, prompt.md, evaluation-dataset.json, agent.py}` | Imports only `rag.passage` / `rag.embeddings`; no persistence or HTTP; uses `insurance_shared.ai.LLMClient` |
| Ingestion | `python -m claim_service.rag.ingest knowledge/ [--database-url …]` (operator-run, idempotent) | Approved sources only; never reads customer uploads |
| Knowledge index | `knowledge.db` beside `claim.db` (`KNOWLEDGE_DATABASE_URL`) → PostgreSQL + `pgvector` (prod) | Separate from `claim.db`; no joins with claim tables |
| Tests | `services/claim-service/tests/unit/test_rag.py`, `test_copilot_agent.py`, `integration/test_assistant_api.py` | TS-CLM-011 … TS-CLM-015 |
| Evals | `tests/ai-evals/test_adjuster_copilot_eval.py`, baseline `baselines/adjuster_copilot.json` | Accuracy, citation hit rate, refusal accuracy, grounding, latency (TS-CLM-016) |

**Ingestion flow (offline, admin-controlled):**

```mermaid
sequenceDiagram
    participant O as Admin / operator
    participant J as ingest command (claim-service)
    participant E as Embedding model
    participant V as Knowledge index
    participant S as Source store
    O->>J: run ingest on approved folder (product, version, effective date, scope)
    J->>J: extract text, keep page / section refs
    J->>J: split into chunks + attach metadata
    J->>E: embed chunks
    E-->>J: vectors
    J->>S: store source document (for citations)
    J->>V: upsert vectors + chunk text + metadata
    Note over J,V: older versions stay stored; search uses the newest version already in effect
    J-->>O: report: documents, chunks, skipped files
```

**Question flow (online, adjuster asks about a claim):**

```mermaid
sequenceDiagram
    participant A as Adjuster (SPA)
    participant G as frontend gateway
    participant R as claim-service assistant route
    participant U as AssistantService (application)
    participant DB as claim.db
    participant E as Embedding model
    participant V as Knowledge index
    participant L as Adjuster Copilot Agent / Claude
    A->>G: POST /api/claim/assistant/ask {question, claim_id?} (Bearer JWT)
    G->>R: POST /api/v1/assistant/ask (Authorization, X-Correlation-ID)
    R->>R: verify JWT, role ADJUSTER or ADMIN (else 403)
    R->>U: ask(principal, question, claim_id)
    opt claim_id supplied
        U->>DB: load claim (404 if missing), minimal context: status, category, severity, amount, FIR flags
    end
    U->>E: embed question
    E-->>U: query vector
    U->>V: top-k search filtered by scope, product, current version, effective date
    V-->>U: passages + source refs
    alt no passage above relevance threshold
        U-->>A: "Not enough support in approved sources" (no LLM call)
    else passages found
        U->>L: question + passages (untrusted data) + claim context
        L-->>U: answer + citations (rules: extractive; Claude: structured output)
        L->>L: citation outside retrieved set or LLM failure → extractive cited answer
        U-->>G: 200 AssistantAnswer
        G-->>A: answer + citations (source, page/section, version)
    end
    Note over U,V: Knowledge index error → 503 KNOWLEDGE_INDEX_UNAVAILABLE, never an uncited answer
    Note over U: Read-only: no claim status change, no event published
```

**How RAG fits the existing platform rules:**

| Concern | Existing behaviour | RAG addition |
|---|---|---|
| Authentication | Each service verifies the JWT | Same; assistant is staff-only |
| Claim data | claim-service owns `claim.db` | Read-only context for the claim asked about; never other claims |
| Other services' data | Read via REST with forwarded JWT | Same rule if policy/fraud facts are needed; no direct DB access |
| Events | State changes publish events | Assistant publishes none — it changes no state |
| AI principles | Advisory, grounded, schema-validated (§13) | Grounding = every citation must match a retrieved chunk; no fallback to uncited answers |
| Observability | Correlation id in logs and events | Log question id, retrieved chunk ids, model, cost, latency — not claim PII |
| Customer uploads | Untrusted evidence in document-service | Excluded from the shared knowledge index |

## 14. Project Roadmap

| Phase | Deliverable | Status |
|---|---|---|
| P1 | skill.md, docs/ | done |
| P2 | `.claude/` context + agents | done |
| P3 | `context/` engineering docs | done |
| P4 | Test harness skeleton & eval datasets | done |
| P5 | Repository structure | done |
| P6 | Services (customer → policy → claim → document → fraud → notification) | done |
| P7 | AI agents | done |
| P8 | CI/CD quality gates | done |
| P9 | Web frontend + API gateway (§16) | done |
| P10 | Local runtime without Docker (§15) | done |
| V1 | Docker images built and smoke-tested in CI; compose stack with real RabbitMQ | pending (no Docker daemon in dev env) |
| V2 | Claude-mode evaluation + DeepEval run with credentials | pending |
| V3 | Browser E2E tests for the web app (e.g. Playwright) | next |
| R1 | PostgreSQL + Alembic migrations | next |
| R2 | OCR for scanned documents (images → text) | next |
| R3 | Outbox pattern for exactly-once event publishing | next |
| R4 | OAuth2/OIDC with refresh tokens, key rotation (RS256 + JWKS) | later |
| R5 | Virus scanning of uploads (Azure Blob Storage backend done in v1.7) | later |
| R6 | Adjuster RAG copilot: trusted knowledge ingestion, separate vector index, staff-only retrieval with citations and evaluation | done (rules mode); Claude mode evaluation pending with V2 |
| R7 | Copilot: real approved corpus, PDF text extraction for sources, hosted embedding model + `pgvector` | next |

## 15. Runtime & Deployment

| Mode | Command | Event transport | Notes |
|---|---|---|---|
| Local (no Docker) | `python scripts/run_local.py` | One shared in-process bus | Web app `:8000`, services `:8001–8006`, SQLite in `data/local/`, bootstrap admin `admin@insurer.local` / `ChangeMeAdmin1` |
| Demo | `python scripts/demo_flow.py` | — | Drives register → policy → claim → fraud → FIR upload → approve → close over HTTP |
| Single service | `scripts/run_service.sh <name>` | memory (or `EVENT_BUS=rabbitmq`) | Hot reload for development |
| Docker | `JWT_SECRET=… docker compose up --build` | RabbitMQ `insurance.events` | 6 services + frontend + RabbitMQ (`:15672` management UI) |
| CI quality gates | `bash scripts/run_quality_gates.sh` | — | Same stages as §12 pipeline |

Default credentials are for local development only; production must set `JWT_SECRET` (≥ 32 chars, enforced when
`ENVIRONMENT=prod`), `BOOTSTRAP_ADMIN_*`, and run with `EVENT_BUS=rabbitmq`.

## 16. Web Frontend

Spec: `frontend/specs/ui-spec.md` · Code: `frontend/frontend_app/` (FastAPI host + `static/` HTML/CSS/ES modules).

| Area | Customer | Adjuster / Admin |
|---|---|---|
| Auth | Sign in, self-registration | Sign in |
| Dashboard | Active policies, open claims, sum insured, unread notifications | Counts by status, oldest-first action queue, HIGH-risk claims |
| Policies | Quote with premium breakdown → buy; cancel; renew (30-day window / expired) | All policies (admins may cancel) |
| Claims | File claim (FIR required > ₹50,000), list, detail with AI triage, timeline, document upload/download | Queue with status filter, approval checklist, lifecycle actions (reject needs reason), fraud panel with signals + re-run, customer details |
| Other | Notifications (mark read), profile | Notifications incl. fraud-team alerts, profile, staff accounts (ADMIN) |

## 17. Change Log

| Version | Date | Change |
|---|---|---|
| 1.0 | 2026-12-01 | Initial specification; 6 services, 3 AI agents, harness, CI |
| 1.1 | 2026-12-01 | Web frontend + gateway (FR-15/16, SEC-12/13, §16); fraud data staff-only (SEC-11, BR-CLM-017); local runtime (§15); measured eval results (§13); roadmap verification items V1–V3; Alembic phase reference corrected to R1 |
| 1.2 | 2026-12-01 | New §4 System Architecture (style, C4 context/container/component views, shared kernel, communication patterns, request path, trust boundaries, deployment views, quality tactics, ADR-9…12, risks); former §4–§16 renumbered to §5–§17 and all repository references updated |
| 1.3 | 2026-12-02 | Specify planned adjuster RAG copilot architecture, trust boundaries, retrieval safeguards and roadmap item R6 |
| 1.4 | 2026-12-02 | Document proposed RAG ingestion and question-answer flows within the existing gateway and claim-service architecture |
| 1.5 | 2026-12-02 | Add project-level RAG architecture to §13: platform view with planned components, code placement, ingestion and question sequence diagrams, fit with platform rules |
| 1.9 | 2026-12-02 | `AI_PROVIDER=azure_openai` (GPT deployments in Foundry, `AzureOpenAILLMClient`, structured outputs, key or Entra ID); gpt-5-nano deployed and evaluated (results in §13); copilot prompt v1.1 and claim context without triage severity (BR-CLM-023) |
| 1.8 | 2026-12-02 | Copilot knowledge from Azure Blob (`claim_service.rag.blob_source`, `ingest --publish/--from-blob`, TS-CLM-017); Blob upload retries cut to one quick retry (outage → 503 in ≈7 s instead of ≈98 s); `scripts/run_local.py` reads git-ignored `.env.local` |
| 1.7 | 2026-12-02 | Azure: `STORAGE_BACKEND=azure_blob` (BR-DOC-012, download now streams bytes from the backend, 404/503 mapping) and `AI_PROVIDER=foundry` (Claude on Microsoft Foundry, API key or Entra ID, deployment name via `AI_MODEL`, `AI_PRICING_MODEL`); unknown `AI_PROVIDER` now fails at start-up; §4, §8, §13, §15 and roadmap R5 updated |
| 1.6 | 2026-12-02 | Implement R6 adjuster copilot: `knowledge/` sample corpus, `claim_service.rag` (chunking, hashing embedder, separate knowledge index, retriever, ingest CLI), Adjuster Copilot Agent, `POST /assistant/ask` (BR-CLM-018…025), Copilot panel, eval gate + baseline; §13 updated to as-built (LLM failure falls back to the cited extractive answer; 503 only when the index fails); roadmap R7 |
