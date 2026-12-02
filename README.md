# Motor Insurance Claims Platform

Six independently deployable FastAPI microservices for motor-insurance policies and claims, built spec-first
(Specification → Architecture → Context → Agents → Implementation → Testing → Evaluation → Deployment).
Three advisory AI agents (claim classification, fraud detection, document validation) run on deterministic rules
by default and can use Claude (`AI_PROVIDER=anthropic`).

## Where things are

| Path | What |
|---|---|
| `skill.md` | Master spec: requirements, boundaries, contracts, security, events, logging, testing, AI, roadmap |
| `docs/` | `architecture.md`, `service-map.md`, `event-flow.md` |
| `context/` | Business rules BR-01…10, domain model, technical context, coding standards, architecture rules, glossary |
| `.claude/` | `context.md` (mandatory reading order) + 6 role agents in `agents/` |
| `services/<svc>/specs/` | api-spec, business-rules, database-schema, acceptance-criteria, test-scenarios (with traceability) |
| `services/<svc>/<pkg>/` | Implementation (`domain/` is framework-free) · `Dockerfile` · `tests/unit`, `tests/integration` |
| `services/*/…/ai/<agent>/` | `agent.md`, `prompt.md`, `evaluation-dataset.json`, `agent.py` |
| `shared/insurance_shared/` | Shared kernel: config, JSON logging, JWT/RBAC, errors, DB, events (memory/RabbitMQ), LLM client |
| `tests/` | `unit/` (kernel + architecture rules), `integration/` (all 6 services end to end), `api-contract/`, `ai-evals/` (harness, baselines, Promptfoo, DeepEval), `performance/` |
| `.github/workflows/ci.yml` | Lint → Unit → Integration → Contract → Harness eval → Security → Docker build |

## Run it

```bash
pip install -r requirements-dev.txt
python -m pytest                          # everything (~20 s)
python scripts/run_evals.py               # AI scorecard
bash scripts/run_quality_gates.sh         # the CI pipeline, locally
python scripts/run_local.py               # web app on http://localhost:8000 + services on 8001-8006, no Docker
python scripts/demo_flow.py               # drive a full claim lifecycle against them
JWT_SECRET=$(openssl rand -hex 32) docker compose up --build   # full stack + RabbitMQ (ports 8001-8006, 15672)
```

OpenAPI docs: `http://localhost:800N/docs`. Bootstrap admin: `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD`.

## Key business rules and where they're enforced

| Rule | Enforced in | Test |
|---|---|---|
| Claims require an ACTIVE policy (BR-01) | `claim_service/domain/submission.py` via real policy-service lookup | `tests/integration/test_end_to_end.py::test_claims_require_active_policy_across_services` |
| > ₹50,000 needs FIR number at submit **and** a non-INVALID FIR document before approval (BR-02) | `submission.py`, `lifecycle.py`, `events.py` (document.uploaded) | `test_happy_path_claim_to_settlement` |
| Cancelled policies can't be renewed (BR-03) | `policy_service/domain/rules.py::renewal_term` | policy unit + e2e |
| Fraud review ≥ `FRAUD_REVIEW_THRESHOLD`; HIGH risk blocks approval (BR-04) | `submission.py`, `lifecycle.py::ensure_approvable` | `test_high_fraud_risk_blocks_approval_and_alerts_staff` |

## AI evaluation (rules mode, v1.0.0 baseline)

| Agent | Cases | Accuracy | Macro precision | p95 | Hallucinations | Regressions |
|---|---|---|---|---|---|---|
| Claim classification | 36 | 1.000 | 1.000 | < 1 ms | 0 | 0 |
| Fraud detection | 30 | 0.967 | 0.980 | < 1 ms | 0 | 0 |
| Document validation | 30 | 1.000 | 1.000 | < 1 ms | 0 | 0 |

Known miss: `fd-027` — SIU labelled MEDIUM, rules score 25 (LOW). Left visible rather than tuned away.
Datasets include prompt-injection, boundary-value and ambiguous cases. Gates live in `tests/ai-evals/eval_harness.py`.
Baselines change only via `scripts/run_evals.py --update-baseline --reason "..."`.

## Known limitations / roadmap
- SQLite + `create_all`; Postgres + Alembic is roadmap R1. Events are published after commit without an outbox (R3).
- Scanned images get `TEXT_NOT_EXTRACTABLE` → human review (OCR is R2).
- HS256 shared secret; RS256/JWKS planned (R4).
