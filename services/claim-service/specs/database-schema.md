# claim-service — Database Schema

## claims
| Column | Type | Notes |
|---|---|---|
| id | VARCHAR(36) PK | |
| claim_number | VARCHAR(20) UNIQUE | `CLM-YYYY-XXXXXXXX` |
| customer_id | VARCHAR(36) idx | |
| policy_id | VARCHAR(36) idx | no FK (policy-service owns policies) |
| policy_number | VARCHAR(20) | snapshot |
| sum_insured | NUMERIC(12,2) | snapshot at submission |
| incident_date | DATE | |
| incident_location | VARCHAR(200) | |
| description | TEXT | |
| claimed_amount | NUMERIC(12,2) | |
| fir_number | VARCHAR(30) NULL | |
| status | VARCHAR(16) | lifecycle |
| category / severity | VARCHAR(32) / VARCHAR(8) | AI classification |
| classification_confidence | FLOAT | |
| classification_source | VARCHAR(16) | `rules` / `llm` |
| fraud_review_required | BOOLEAN | |
| fraud_score | INTEGER NULL | |
| fraud_risk_level | VARCHAR(8) NULL | |
| fraud_signals | JSON | list of codes |
| has_fir_document | BOOLEAN | |
| created_at / updated_at | DATETIME UTC | |

## claim_status_history
| id PK | claim_id idx | from_status NULL | to_status | actor_id | actor_role | reason NULL | created_at |

## processed_events
| event_id PK | event_type | processed_at |

## Knowledge index — separate database (`KNOWLEDGE_DATABASE_URL`, default `knowledge.db` beside claim.db)
Never joined with the tables above (BR-CLM-019). The prototype stores vectors as JSON; the production target is
PostgreSQL + pgvector.

### knowledge_sources
| Column | Type | Notes |
|---|---|---|
| id | VARCHAR(36) PK | |
| source_id | VARCHAR(80) idx | stable across versions; UNIQUE(source_id, version) |
| title | VARCHAR(200) | |
| version | VARCHAR(40) | |
| effective_date | DATE | not retrievable before this date |
| product | VARCHAR(16) | `ALL`, `CAR`, `TWO_WHEELER` |
| scope | VARCHAR(16) | `STAFF`, `ADMIN` |
| path | VARCHAR(500) | relative path in `knowledge/` |
| sha256 | VARCHAR(64) | change detection for idempotent re-ingest |
| content | TEXT | original document, kept for citations |
| ingested_at | DATETIME UTC | |

### knowledge_chunks
| Column | Type | Notes |
|---|---|---|
| id | VARCHAR(36) PK | cited as `chunk_id` |
| source_pk | VARCHAR(36) FK → knowledge_sources.id, idx | cascade delete |
| ordinal | INTEGER | order within the document |
| section | VARCHAR(200) | `##` heading the chunk came from |
| text | TEXT | ≤ 900 chars, never crosses a section |
| embedding_model | VARCHAR(64) | e.g. `hashing-v1-4096`; search only compares vectors of the active model |
| vector | JSON | L2-normalised; stored sparse as `{dim, idx[], val[]}` |
