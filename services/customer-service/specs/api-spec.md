# customer-service — API Specification

Base URL: `http://customer-service:8001/api/v1` · JSON · errors use the shared envelope (skill.md §6).

## POST /auth/register — public
Registers a CUSTOMER.

Request
| Field | Type | Constraints |
|---|---|---|
| email | string | valid email, ≤ 254, stored lower-case |
| password | string | BR-CUS-002 policy |
| full_name | string | 2–100 chars |
| phone | string | `^\+?[0-9]{10,15}$` |
| date_of_birth | date | customer must be ≥ 18 (BR-CUS-003) |
| address | string? | ≤ 300 |

Responses
| Status | Body / code |
|---|---|
| 201 | `CustomerOut` |
| 409 | `EMAIL_ALREADY_REGISTERED` |
| 422 | `VALIDATION_ERROR`, `WEAK_PASSWORD`, `UNDERAGE_CUSTOMER` |

Emits `customer.registered`.

## POST /auth/login — public
Request `{ "email", "password" }` → 200 `{ "access_token", "token_type": "bearer", "expires_in": 3600, "role" }`
· 401 `INVALID_CREDENTIALS` (identical for unknown email and wrong password) · 403 `ACCOUNT_DISABLED`.

## GET /customers/me — any authenticated role
200 `CustomerOut` · 401 `UNAUTHENTICATED` · 404 if the account was deleted.

## PUT /customers/me — any authenticated role
Request (all optional, at least one): `full_name`, `phone`, `address`. Email, role and password are not changeable here.
200 `CustomerOut` · 422 `VALIDATION_ERROR`.

## GET /customers/{customer_id} — ADJUSTER, ADMIN
200 `CustomerOut` · 403 `FORBIDDEN` for CUSTOMER · 404 `CUSTOMER_NOT_FOUND`.

## POST /admin/staff — ADMIN
Request: `email, password, full_name, phone, role ∈ {ADJUSTER, ADMIN}` → 201 `CustomerOut`
· 403 `FORBIDDEN` · 409 `EMAIL_ALREADY_REGISTERED` · 422.

## Schemas

`CustomerOut`
```json
{"id": "uuid", "email": "a@b.com", "full_name": "Asha Rao", "phone": "+919812345678",
 "date_of_birth": "1990-04-01", "address": "Pune", "role": "CUSTOMER", "is_active": true,
 "created_at": "2026-01-01T10:00:00+00:00", "updated_at": "2026-01-01T10:00:00+00:00"}
```

## Ops
`GET /health` 200 · `GET /ready` 200/503.
