# document-service — Database Schema

## documents
| Column | Type | Notes |
|---|---|---|
| id | VARCHAR(36) PK | |
| claim_id | VARCHAR(36) idx | |
| customer_id | VARCHAR(36) idx | owner snapshot from claim-service |
| doc_type | VARCHAR(32) | |
| filename | VARCHAR(100) | sanitised original name |
| content_type | VARCHAR(64) | detected from magic bytes |
| size_bytes | INTEGER | |
| sha256 | VARCHAR(64) idx | |
| storage_key | VARCHAR(255) | `<claim_id>/<document_id>.<ext>` (relative to `STORAGE_ROOT`) |
| validation_status | VARCHAR(16) | VALID / INVALID / NEEDS_REVIEW |
| validation_issues | JSON | `[{code, severity, message}]` |
| validation_confidence | FLOAT | |
| validation_source | VARCHAR(16) | rules / llm |
| created_at | DATETIME UTC | |

Unique: (`claim_id`, `sha256`).

## File storage
`STORAGE_ROOT/<claim_id>/<document_id>.<pdf|jpg|png>` — files are never executed or served inline.
