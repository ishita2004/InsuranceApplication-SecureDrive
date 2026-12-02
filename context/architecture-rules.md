# Architecture Rules (enforced in review and partly by tests)

| ID | Rule | Enforcement |
|---|---|---|
| AR-01 | A service never imports another service's package. | `tests/unit/test_architecture.py` |
| AR-02 | `domain/` modules import neither `fastapi` nor `sqlalchemy`. | `tests/unit/test_architecture.py` |
| AR-03 | `shared/insurance_shared` contains no business rules and never imports a service. | `tests/unit/test_architecture.py` |
| AR-04 | Each service owns its database; no cross-service joins or shared tables. | review |
| AR-05 | Cross-service reads go through REST clients in `clients.py` with timeouts (≤ 5 s) and forwarded JWT + correlation id. | review |
| AR-06 | State changes that other services care about are published as events from the shared catalogue (`docs/event-flow.md`). | review |
| AR-07 | Events are versioned (`version` field). Adding optional fields is non-breaking; removing/renaming requires a new version. | contract tests |
| AR-08 | Every endpoint has an entry in the service's `specs/api-spec.md` before it is implemented. | `tests/api-contract` |
| AR-09 | AI agents return Pydantic-validated results with `evidence[]`; they never mutate state. | ai-evals |
| AR-10 | Configuration only via environment variables (12-factor). | review |
| AR-11 | Every service exposes `/health` and `/ready`. | contract tests |
| AR-12 | Each service is independently buildable (`docker build -f services/<svc>/Dockerfile .`). | CI docker stage |
