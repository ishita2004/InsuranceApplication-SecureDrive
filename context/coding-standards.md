# Coding Standards

## General
- PEP 8 via `ruff` (line length 110). `ruff check .` must pass with zero findings.
- Full type hints on public functions. No `Any` in domain code.
- Small functions (< 40 lines), no global mutable state except the composition root.
- Names: modules `snake_case`, classes `PascalCase`, constants `UPPER_SNAKE`, enums are `StrEnum`.
- Comments explain *why*, not *what*. Reference rule IDs: `# BR-CLM-002: FIR above ₹50,000`.

## FastAPI
- Routers in `api/routes.py`; no business logic in route functions — they call domain/service functions.
- Request models `extra="forbid"`, explicit `Field(min_length=…, max_length=…)`.
- Response models declared with `response_model=`; never return ORM objects directly.
- Correct status codes: 201 create, 200 read/update, 204 no content, 400 malformed, 401 unauthenticated,
  403 wrong role, 404 not found / not yours, 409 state conflict, 413 too large, 415 unsupported media, 422 validation / business rule violation.
- Raise `DomainError` subclasses (`NotFoundError`, `ConflictError`, `BusinessRuleViolation`, `ForbiddenError`); never `HTTPException` in domain code.

## Persistence
- Repository functions take a `Session`; routes commit via the `get_session` dependency.
- Money: `Decimal` + `Numeric(12, 2)`; quantize with `ROUND_HALF_UP`.
- Datetimes: timezone-aware UTC (`datetime.now(UTC)`).

## Events
- Publish **after** the DB commit.
- Handlers are pure functions `(event, session) -> None`, idempotent through `processed_events`.

## Logging
- `logger = logging.getLogger(__name__)`; log with `extra={...}` structured fields; use `mask_email()` for emails.

## Testing
- Arrange / Act / Assert; one behaviour per test; test names `test_<behaviour>` with spec ID in docstring.
- No network in unit tests; integration tests use TestClient + in-memory SQLite + `InMemoryEventBus` + fake clients.
- Use fixtures from `conftest.py`; do not share state between tests.
