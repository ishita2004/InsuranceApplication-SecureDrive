# SecureDrive — Motor Insurance Claims Platform

[![CI](https://github.com/ishita2004/InsuranceApplication-SecureDrive/actions/workflows/ci.yml/badge.svg)](https://github.com/ishita2004/InsuranceApplication-SecureDrive/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12%2B-3776AB)
![FastAPI](https://img.shields.io/badge/FastAPI-microservices-009688)
![Azure](https://img.shields.io/badge/Azure-Blob%20%7C%20Foundry-0078D4)

A digital motor-insurance platform for an Indian insurer (amounts in ₹). Customers buy car and two-wheeler policies
and file claims online; adjusters review claims with help from AI agents and an **adjuster copilot that answers from
approved policy documents with citations (RAG)**. Built as six FastAPI microservices plus a web app, runs on a laptop
with no Docker, and integrates with **Azure Blob Storage** and **Microsoft Foundry**.

> AI here is **advisory only**. Deterministic business rules decide; AI agents add triage, fraud signals, document
> checks and answers — and every one of them falls back to a rules engine when the model fails.

<p align="center"><img src="docs/images/copilot.png" alt="Adjuster copilot answering with numbered sources on a claim page" width="360"></p>

---

## Contents

- [Features](#features)
- [Architecture](#architecture)
- [How the RAG copilot works](#how-the-rag-copilot-works)
- [Quick start (local, no Docker)](#quick-start-local-no-docker)
- [Connect Azure (Blob Storage + Foundry)](#connect-azure-blob-storage--foundry)
- [Configuration reference](#configuration-reference)
- [Testing and AI evaluation](#testing-and-ai-evaluation)
- [Project structure](#project-structure)
- [API overview](#api-overview)
- [Security](#security)
- [Roadmap and known limitations](#roadmap-and-known-limitations)

## Features

**For customers**
- Self-registration, policy quotes with premium breakdown, buy / cancel / renew
- File claims (FIR required above ₹50,000), upload PDF/JPEG/PNG documents, track status, notifications

**For adjusters and admins**
- Claim queue with status filters, approval checklist (FIR document, fraud assessment, risk level), full audit trail
- **AI triage** of every claim (category, severity), **fraud scoring** (0–100 with signals), **document validation**
  (FIR number match, readability, type)
- **Adjuster copilot (RAG):** ask "Does this claim need an FIR?" on a claim page and get an answer quoted from
  approved policy wording and SOPs, with numbered sources — or an honest "not enough support"

**Platform**
- Event-driven: `claim.submitted` → fraud scoring → `fraud.assessed` → claim update → notifications
- Pluggable storage (`local` or **Azure Blob**) and LLM provider (`rules`, **Claude API**, **Claude on Foundry**,
  **GPT on Foundry**)
- Spec-first: every rule has an ID (e.g. `BR-CLM-021`) traced to acceptance criteria and tests
- 450+ automated tests, AI evaluation harness with baselines, CI pipeline

## Architecture

```mermaid
flowchart LR
    browser([Customer / Adjuster<br/>browser]) -->|same origin| fe[frontend :8000<br/>web app + /api gateway]
    fe --> cus[customer-service :8001<br/>accounts, JWT]
    fe --> pol[policy-service :8002<br/>quotes, policies]
    fe --> clm[claim-service :8003<br/>claims, lifecycle<br/>triage agent + RAG copilot]
    fe --> doc[document-service :8004<br/>uploads, validation agent]
    fe --> frd[fraud-service :8005<br/>fraud agent]
    fe --> ntf[notification-service :8006]
    clm -->|policy check| pol
    doc -->|claim check| clm
    cus & pol & clm & doc & frd -->|events| bus{{RabbitMQ / in-memory bus}}
    bus --> frd & clm & ntf
    doc --> blob[(Azure Blob<br/>claim-documents)]
    clm --> kb[(knowledge.db<br/>vector index)]
    blobk[(Azure Blob<br/>knowledge)] -->|ingest| kb
    clm & doc & frd -.->|optional| llm[(Microsoft Foundry<br/>GPT or Claude)]
```

| Principle | How |
|---|---|
| Microservices by capability | One service, one database; no shared tables; services talk over REST (read-before-write checks) and events |
| Clean architecture | `api → application → domain ← repository`; `domain/` is pure Python (checked by `tests/unit/test_architecture.py`) |
| Rules first, AI advisory | Deterministic engines always run; an LLM can only refine within guard rails, and any failure falls back to rules |
| One origin for the browser | The frontend gateway forwards `/api/<service>/…`, so services never face the internet and a strict CSP is possible |

The full architecture (C4 views, trust boundaries, ADRs) is in [`skill.md` §4](skill.md).

## How the RAG copilot works

```mermaid
sequenceDiagram
    participant A as Adjuster
    participant G as Gateway
    participant C as claim-service
    participant V as Knowledge index
    participant L as LLM (Foundry)
    A->>G: POST /api/claim/assistant/ask {question, claim_id?}
    G->>C: forward with JWT
    C->>C: staff only (403 for customers), load minimal claim facts
    C->>V: embed question, search by role scope, product, current version
    alt nothing relevant
        C-->>A: "Not enough support in approved sources" (no LLM call)
    else passages found
        C->>L: question + passages (as data) + claim facts
        L-->>C: answer + cited passage ids
        C->>C: drop citations that weren't retrieved; fall back to quoted answer on any failure
        C-->>A: answer + numbered sources (document › section › version)
    end
```

- **Sources:** only documents with `approved: true` front matter, from [`knowledge/`](knowledge/) or the private Blob
  container `knowledge`. Customer uploads are never indexed.
- **Index:** sections are split into ≤ 900-character chunks and embedded with a local, deterministic hashing embedder
  (no API key needed), stored in `knowledge.db` — separate from the claims database.
- **Access:** adjusters see `STAFF` documents; admins also see `ADMIN` documents. Older versions stop being returned
  when a newer version takes effect.
- **Safety:** read-only (never changes a claim or publishes events), citations are verified, the claim description,
  customer data and fraud score are never sent to the model.

```bash
python scripts/ingest_knowledge.py --publish knowledge/      # upload approved docs to the Blob container
python scripts/ingest_knowledge.py --from-blob               # (re)index from Blob — idempotent
python scripts/ingest_knowledge.py knowledge/                # or index the local folder
```

## Quick start (local, no Docker)

Requires **Python 3.12+**.

```bash
git clone https://github.com/ishita2004/InsuranceApplication-SecureDrive.git
cd InsuranceApplication-SecureDrive
pip install -r requirements-dev.txt

python scripts/run_local.py       # web app http://localhost:8000, services on :8001–8006
```

Open **http://localhost:8000** and sign in with the local bootstrap admin `admin@insurer.local` / `ChangeMeAdmin1`
(development only — set `BOOTSTRAP_ADMIN_*` for anything real), or register as a customer.

Without any configuration the platform uses local disk, the `knowledge/` folder and rules-only AI, so it works
offline. To try a full claim lifecycle from the command line while it runs:

```bash
python scripts/demo_flow.py       # register → buy policy → claim → FIR upload → approve → close
```

With Docker and RabbitMQ instead:

```bash
JWT_SECRET=$(openssl rand -hex 32) docker compose up --build
```

## Connect Azure (Blob Storage + Foundry)

1. **Storage account** (Standard, StorageV2, public blob access off) with two private containers:
   ```bash
   az storage container-rm create --storage-account <account> -g <rg> -n claim-documents --public-access off
   az storage container-rm create --storage-account <account> -g <rg> -n knowledge --public-access off
   ```
2. **Access:** give your identity **Storage Blob Data Contributor** on the account (or use the connection string).
3. **Model:** deploy a model in Microsoft Foundry — e.g. `gpt-5-nano` (Global Standard) or a Claude model.
4. **Settings:** copy [`.env.example`](.env.example) to `.env.local` (git-ignored) and fill it in.
5. **Publish the copilot's documents and start:**
   ```bash
   python scripts/ingest_knowledge.py --publish knowledge/
   python scripts/run_local.py
   ```
   The start-up banner confirms `Document storage: azure_blob · AI provider: azure_openai`.

With Entra ID (no keys), sign in with `az login` locally or use a Managed Identity in Azure; the services use
`DefaultAzureCredential`.

## Configuration reference

All settings are environment variables (12-factor); `scripts/run_local.py` also reads `.env.local`.

| Variable | Default | Purpose |
|---|---|---|
| `STORAGE_BACKEND` | `local` | `local` (`STORAGE_ROOT`) or `azure_blob` |
| `AZURE_STORAGE_ACCOUNT_URL` / `AZURE_STORAGE_CONNECTION_STRING` | — | Blob access via Entra ID or connection string |
| `AZURE_STORAGE_CONTAINER` | `claim-documents` | Container for customer uploads |
| `KNOWLEDGE_SOURCE` / `KNOWLEDGE_CONTAINER` | `local` / `knowledge` | Where the copilot's approved documents come from |
| `AI_PROVIDER` | `rules` | `rules`, `anthropic`, `foundry` (Claude on Foundry) or `azure_openai` (GPT on Foundry) |
| `AI_MODEL` | `claude-opus-5-5` | Model id, or the Foundry **deployment name** |
| `AZURE_OPENAI_ENDPOINT` / `AZURE_OPENAI_API_KEY` | — | GPT deployments; empty key = Entra ID |
| `AZURE_OPENAI_REASONING_EFFORT` | `low` | `minimal` / `low` / `medium` / `high` for reasoning models |
| `ANTHROPIC_FOUNDRY_RESOURCE` / `ANTHROPIC_FOUNDRY_API_KEY` | — | Claude on Foundry; empty key = Entra ID |
| `RAG_TOP_K` / `RAG_MIN_SCORE` | `4` / `0.12` | Retrieval breadth and relevance threshold |
| `JWT_SECRET` | dev value | **Must** be ≥ 32 chars when `ENVIRONMENT=prod` (enforced) |
| `EVENT_BUS` | `memory` | `memory` or `rabbitmq` |
| `FIR_REQUIRED_ABOVE` / `FRAUD_REVIEW_THRESHOLD` | `50000` / `100000` | Business thresholds (₹) |

## Testing and AI evaluation

```bash
python -m pytest                    # unit, integration, contract, AI evals, performance — 450+ tests
ruff check .                        # lint
python scripts/run_evals.py         # AI scorecard (rules mode, free); set AI_PROVIDER to evaluate a model
bash scripts/run_quality_gates.sh   # the CI pipeline locally
```

**Rules mode (CI baseline):**

| Agent | Cases | Accuracy | p95 latency | Hallucinations |
|---|---|---|---|---|
| Claim classification | 36 | 1.000 | < 1 ms | 0 |
| Fraud detection | 30 | 0.967 | < 1 ms | 0 |
| Document validation | 30 | 1.000 | < 1 ms | 0 |
| Adjuster copilot (retrieval + answer) | 32 | 0.969 | ≈ 10 ms | 0 |

**`gpt-5-nano` on Microsoft Foundry** (measured 2026-12-02, ≈ $0.02 for the whole run):

| Agent | Accuracy | p95 latency | Cost / 1k calls |
|---|---|---|---|
| Claim classification | 0.889 | 2.5 s | $0.13 |
| Fraud detection | 0.967 | 4.3 s | $0.23 |
| Document validation | 0.933 | 4.4 s | $0.10 |
| Adjuster copilot | 0.969 | 3.0 s | $0.10 |

Known misses stay visible instead of being tuned away (e.g. `fd-027`, `cp-015`). Datasets include prompt-injection,
boundary and out-of-scope cases; gates and baselines live in [`tests/ai-evals/`](tests/ai-evals/).

## Project structure

```
├── skill.md                     master specification (requirements, architecture, AI, roadmap, change log)
├── context/                     business rules BR-01…10, domain model, coding standards, architecture rules
├── docs/                        architecture, service map, event flow
├── knowledge/                   approved copilot documents (samples)
├── frontend/frontend_app/       web app (vanilla ES modules) + same-origin gateway
├── services/<name>-service/
│   ├── specs/                   api-spec, business-rules, database-schema, acceptance-criteria, test-scenarios
│   ├── <name>_service/          api/ · application.py · domain/ · repository.py · ai/<agent>/
│   └── tests/                   unit + integration
├── services/claim-service/claim_service/rag/   chunking, embeddings, knowledge index, retriever, ingestion, Blob source
├── shared/insurance_shared/     config, JWT/RBAC, errors, DB, events, JSON logging, LLM providers
├── tests/                       architecture rules, end-to-end, API contracts, AI evals, performance
└── scripts/                     run_local, demo_flow, ingest_knowledge, run_evals, quality gates
```

## API overview

Every service exposes OpenAPI docs at `http://localhost:800N/docs` plus `/health` and `/ready`. The browser calls
them through the gateway as `/api/<service>/<path>`.

| Service | Main endpoints |
|---|---|
| customer | `POST /auth/register`, `POST /auth/login`, `GET/PUT /customers/me`, `POST /admin/staff` |
| policy | `POST /policies/quote`, `POST /policies`, `GET /policies`, `POST /policies/{id}/cancel`, `POST /policies/{id}/renew` |
| claim | `POST /claims`, `GET /claims`, `GET /claims/{id}/history`, `POST /claims/{id}/transition`, `POST /assistant/ask` (staff) |
| document | `POST /claims/{id}/documents`, `GET /claims/{id}/documents`, `GET /documents/{id}/content` |
| fraud | `POST /fraud/analyze`, `GET /fraud/assessments/{claim_id}` |
| notification | `GET /notifications`, `POST /notifications/{id}/read` |

## Security

- JWT on every service with role checks (`CUSTOMER`, `ADJUSTER`, `ADMIN`); customers only ever see their own data
- Fraud scores are staff-only, never shown to customers or sent to the copilot
- Uploads: magic-byte type checks, 10 MB limit, sanitised names, private storage, always downloaded as attachments
  (no public or SAS links)
- Web app: everything HTML-escaped, CSP `default-src 'self'`, `frame-ancestors 'none'`, `nosniff`
- LLM input is wrapped and treated as data (prompt-injection cases are part of the eval datasets)
- Secrets come from the environment; `.env.local` is git-ignored. Prefer Entra ID / Managed Identity over keys.

## Roadmap and known limitations

- SQLite with `create_all` → PostgreSQL + Alembic (R1); events are published after commit without an outbox (R3)
- Scanned images are flagged for human review; OCR is not implemented yet (R2)
- HS256 shared JWT secret → RS256 + JWKS (R4); virus scanning of uploads (R5)
- Copilot: sample knowledge documents — replace with the insurer's real wording; local hashing embeddings → hosted
  embeddings + `pgvector` or Azure AI Search (R7)
- `gpt-5-nano` scores below the rules baseline on claim and document agents; use a larger deployment for production

The full specification, decisions and change history are in [`skill.md`](skill.md).
