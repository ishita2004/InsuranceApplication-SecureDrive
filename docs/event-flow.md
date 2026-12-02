# Event Flow

Exchange: `insurance.events` (topic, durable). Queues: one durable queue per consumer service
(`<service>.events`) bound to the routing keys it handles. Messages are persistent JSON with the shared envelope.

## Event catalogue

| Event | Payload fields |
|---|---|
| `customer.registered` | `customer_id, email, full_name` |
| `policy.purchased` | `policy_id, policy_number, customer_id, coverage_type, premium, sum_insured, start_date, end_date` |
| `policy.cancelled` | `policy_id, policy_number, customer_id, reason` |
| `policy.renewed` | `policy_id, policy_number, customer_id, end_date, premium` |
| `claim.submitted` | `claim_id, claim_number, customer_id, policy_id, claimed_amount, sum_insured, policy_start_date, incident_date, reported_at, description, category, severity, fir_number, prior_claims_count, fraud_review_required` |
| `claim.status_changed` | `claim_id, claim_number, customer_id, from_status, to_status, reason` |
| `document.uploaded` | `document_id, claim_id, customer_id, doc_type, validation_status, issues` |
| `fraud.assessed` | `assessment_id, claim_id, customer_id, score, risk_level, signals` |

## Claim submission

```mermaid
sequenceDiagram
    actor C as Customer
    participant CL as claim-service
    participant PO as policy-service
    participant MQ as RabbitMQ
    participant FR as fraud-service
    participant NO as notification-service
    C->>CL: POST /claims (JWT)
    CL->>PO: GET /policies/{id} (forward JWT)
    PO-->>CL: policy (status, sum_insured, start_date)
    CL->>CL: BR checks (active policy, FIR, amount ≤ sum insured)
    CL->>CL: Claim Classification Agent
    CL->>MQ: claim.submitted
    CL-->>C: 201 claim (SUBMITTED)
    MQ->>FR: claim.submitted
    FR->>FR: Fraud Detection Agent
    FR->>MQ: fraud.assessed
    MQ->>CL: fraud.assessed → store score, flag HIGH risk
    MQ->>NO: claim.submitted / fraud.assessed → notify
```

## Document upload

```mermaid
sequenceDiagram
    actor C as Customer
    participant DO as document-service
    participant CL as claim-service
    participant MQ as RabbitMQ
    C->>DO: POST /claims/{id}/documents (multipart)
    DO->>CL: GET /claims/{id} (forward JWT) → ownership + context
    DO->>DO: magic-byte / size checks, store file
    DO->>DO: Document Validation Agent
    DO->>MQ: document.uploaded
    MQ->>CL: FIR document received → has_fir_document = true (if VALID / NEEDS_REVIEW)
```

## Adjuster decision

```mermaid
sequenceDiagram
    actor A as Adjuster
    participant CL as claim-service
    participant MQ as RabbitMQ
    participant NO as notification-service
    A->>CL: POST /claims/{id}/transition {to_status: APPROVED}
    CL->>CL: guard: valid transition, FIR document (if > ₹50,000), fraud assessment (if required), risk ≠ HIGH
    CL->>MQ: claim.status_changed
    MQ->>NO: notify customer
```

## Delivery guarantees

- Publish is at-least-once (publisher confirms); consumers are idempotent via `processed_events`.
- Consumers ack after the DB commit; on handler exception the message is nacked without requeue and logged
  (dead-letter exchange `insurance.events.dlx` is configured on each queue).
- Ordering is not guaranteed; handlers are written to be order-tolerant (e.g. `fraud.assessed` for an unknown claim is stored as pending-ignored and logged).
