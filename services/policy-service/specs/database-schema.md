# policy-service — Database Schema

## policies
| Column | Type | Constraints |
|---|---|---|
| id | VARCHAR(36) | PK |
| policy_number | VARCHAR(20) | UNIQUE |
| customer_id | VARCHAR(36) | NOT NULL, indexed (no FK — owned by customer-service) |
| registration_number | VARCHAR(12) | NOT NULL, indexed |
| vehicle_make | VARCHAR(50) | NOT NULL |
| vehicle_model | VARCHAR(50) | NOT NULL |
| vehicle_year | INTEGER | NOT NULL |
| vehicle_type | VARCHAR(16) | `CAR`/`TWO_WHEELER` |
| coverage_type | VARCHAR(16) | `COMPREHENSIVE`/`THIRD_PARTY` |
| sum_insured | NUMERIC(12,2) | NOT NULL |
| premium | NUMERIC(12,2) | NOT NULL |
| start_date | DATE | NOT NULL |
| end_date | DATE | NOT NULL |
| status | VARCHAR(16) | `ACTIVE`/`EXPIRED`/`CANCELLED` |
| renewal_count | INTEGER | default 0 |
| cancellation_reason | VARCHAR(200) | NULL |
| cancelled_at | DATETIME UTC | NULL |
| created_at / updated_at | DATETIME UTC | NOT NULL |
