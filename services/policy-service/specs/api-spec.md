# policy-service — API Specification

Base URL `http://policy-service:8002/api/v1` · Bearer JWT on all endpoints · shared error envelope.

## Shared request model `PolicyRequest`
| Field | Type | Constraints |
|---|---|---|
| vehicle.registration_number | string | `^[A-Z]{2}[0-9]{1,2}[A-Z]{0,3}[0-9]{4}$` (upper-cased, spaces removed) |
| vehicle.make | string | 1–50 |
| vehicle.model | string | 1–50 |
| vehicle.year | int | 1990 … current year |
| vehicle.vehicle_type | enum | `CAR`, `TWO_WHEELER` |
| coverage_type | enum | `COMPREHENSIVE`, `THIRD_PARTY` |
| sum_insured | decimal | 10,000 – 50,000,000 |
| start_date | date? | purchase only; default today; not in the past; ≤ 60 days ahead |

## POST /policies/quote — CUSTOMER
200 `{ "premium": "18000.00", "sum_insured": "600000.00", "breakdown": {"base_rate": "0.030", "age_factor": "1.00", "type_factor": "1.00"} }` · 422.

## POST /policies — CUSTOMER
201 `PolicyOut` (status ACTIVE) · 409 `VEHICLE_ALREADY_INSURED` · 422 `VALIDATION_ERROR` / `INVALID_START_DATE`. Emits `policy.purchased`.

## GET /policies?status=ACTIVE — any role
Customers get only their own; ADJUSTER/ADMIN get all. 200 `PolicyOut[]` (newest first).

## GET /policies/{policy_id} — owner, ADJUSTER, ADMIN
200 `PolicyOut` · 404 `POLICY_NOT_FOUND` (also for other customers' policies).

## POST /policies/{policy_id}/cancel — owner or ADMIN
Body `{ "reason": "string 3..200" }` → 200 `PolicyOut` (CANCELLED) · 404 · 409 `POLICY_NOT_ACTIVE`. Emits `policy.cancelled`.

## POST /policies/{policy_id}/renew — owner
200 `PolicyOut` (ACTIVE, new end_date, recalculated premium) · 404 · 409 `POLICY_CANCELLED_NOT_RENEWABLE`, `RENEWAL_WINDOW_NOT_OPEN`. Emits `policy.renewed`.

## `PolicyOut`
```json
{"id": "uuid", "policy_number": "POL-2026-1A2B3C4D", "customer_id": "uuid",
 "vehicle": {"registration_number": "MH12AB1234", "make": "Maruti", "model": "Swift", "year": 2022, "vehicle_type": "CAR"},
 "coverage_type": "COMPREHENSIVE", "sum_insured": "600000.00", "premium": "18000.00",
 "start_date": "2026-12-01", "end_date": "2027-11-30", "status": "ACTIVE",
 "renewal_count": 0, "cancellation_reason": null, "cancelled_at": null,
 "created_at": "…", "updated_at": "…"}
```
