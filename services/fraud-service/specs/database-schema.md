# fraud-service — Database Schema

## claim_facts (snapshot from `claim.submitted`)
| claim_id PK | customer_id | claimed_amount NUMERIC(12,2) | sum_insured NUMERIC(12,2) | policy_start_date DATE | incident_date DATE | reported_at DATETIME | description TEXT | category | fir_number NULL | prior_claims_count INT | received_at |

## fraud_assessments
| Column | Type |
|---|---|
| id | VARCHAR(36) PK |
| claim_id | VARCHAR(36) idx |
| score | INTEGER 0–100 |
| risk_level | VARCHAR(8) |
| signals | JSON `[{code, weight, detail}]` |
| narrative | TEXT NULL |
| source | VARCHAR(16) rules / llm |
| trigger | VARCHAR(8) EVENT / MANUAL |
| requested_by | VARCHAR(64) NULL |
| created_at | DATETIME UTC |

## processed_events
| event_id PK | event_type | processed_at |
