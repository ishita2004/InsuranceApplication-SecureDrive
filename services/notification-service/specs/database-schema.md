# notification-service — Database Schema

## notifications
| Column | Type |
|---|---|
| id | VARCHAR(36) PK |
| recipient_id | VARCHAR(64) idx (customer id or `fraud-team`) |
| channel | VARCHAR(16) IN_APP / EMAIL / STAFF_ALERT |
| event_type | VARCHAR(64) |
| source_event_id | VARCHAR(36) |
| subject | VARCHAR(200) |
| body | TEXT |
| status | VARCHAR(16) SENT / FAILED / SKIPPED |
| read_at | DATETIME UTC NULL |
| created_at | DATETIME UTC |

## contacts
| customer_id PK | email | full_name | updated_at |

## processed_events
| event_id PK | event_type | processed_at |
