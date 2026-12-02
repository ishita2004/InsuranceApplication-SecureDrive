# Service Map

| Service | Port | Package | DB | Publishes | Consumes | Calls (sync) |
|---|---|---|---|---|---|---|
| customer-service | 8001 | `customer_service` | customer.db | `customer.registered` | — | — |
| policy-service | 8002 | `policy_service` | policy.db | `policy.purchased`, `policy.cancelled`, `policy.renewed` | — | — |
| claim-service | 8003 | `claim_service` | claim.db | `claim.submitted`, `claim.status_changed` | `fraud.assessed`, `document.uploaded` | policy-service `GET /api/v1/policies/{id}` |
| document-service | 8004 | `document_service` | document.db + files | `document.uploaded` | — | claim-service `GET /api/v1/claims/{id}` |
| fraud-service | 8005 | `fraud_service` | fraud.db | `fraud.assessed` | `claim.submitted` | — |
| notification-service | 8006 | `notification_service` | notification.db | — | all events | — |
| frontend | 8000 | `frontend_app` | — (stateless) | — | — | all six services via `/api/<service>/…` gateway |

## Endpoint inventory

### customer-service
| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | /api/v1/auth/register | public | Register customer |
| POST | /api/v1/auth/login | public | Obtain JWT |
| GET | /api/v1/customers/me | any role | Own profile |
| PUT | /api/v1/customers/me | any role | Update own profile |
| GET | /api/v1/customers/{id} | ADJUSTER, ADMIN | View a customer |
| POST | /api/v1/admin/staff | ADMIN | Create adjuster/admin |

### policy-service
| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | /api/v1/policies/quote | CUSTOMER | Premium quote |
| POST | /api/v1/policies | CUSTOMER | Purchase policy |
| GET | /api/v1/policies | any | List (own for customers, all for staff) |
| GET | /api/v1/policies/{id} | owner / staff | Get policy |
| POST | /api/v1/policies/{id}/cancel | owner / ADMIN | Cancel |
| POST | /api/v1/policies/{id}/renew | owner | Renew |

### claim-service
| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | /api/v1/claims | CUSTOMER | Submit claim |
| GET | /api/v1/claims | any | List claims |
| GET | /api/v1/claims/{id} | owner / staff | Claim detail |
| GET | /api/v1/claims/{id}/history | owner / staff | Status history |
| POST | /api/v1/claims/{id}/transition | ADJUSTER, ADMIN | Change status |

### document-service
| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | /api/v1/claims/{claim_id}/documents | CUSTOMER (owner) | Upload |
| GET | /api/v1/claims/{claim_id}/documents | owner / staff | List |
| GET | /api/v1/documents/{id} | owner / staff | Metadata |
| GET | /api/v1/documents/{id}/content | owner / staff | Download |

### fraud-service
| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | /api/v1/fraud/analyze | ADJUSTER, ADMIN | Run fraud analysis on demand |
| GET | /api/v1/fraud/assessments/{claim_id} | ADJUSTER, ADMIN | Latest assessment |

### notification-service
| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | /api/v1/notifications | any | Own notifications |
| POST | /api/v1/notifications/{id}/read | owner | Mark read |
