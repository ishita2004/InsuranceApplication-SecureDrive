---
source_id: motor-claims-sop
title: Motor Claims Handling SOP
version: 2026.1
effective_date: 2026-04-01
product: ALL
scope: STAFF
approved: true
---
# Motor Claims Handling SOP

## Claim eligibility
A claim can only be registered against a policy that is ACTIVE on the date of submission and that belongs to the
person filing the claim. Claims against EXPIRED or CANCELLED policies are refused at submission. The incident date must
fall within the policy period and cannot be in the future. The claimed amount must be greater than zero and cannot
exceed the policy's sum insured (IDV).

## Claim lifecycle
Every claim moves through a fixed lifecycle. A SUBMITTED claim can move to IN_REVIEW or be REJECTED outright, for example
as a duplicate. An IN_REVIEW claim can be APPROVED or REJECTED. APPROVED and REJECTED claims are CLOSED once settlement
or communication is complete. CLOSED is terminal. A claim cannot jump from SUBMITTED straight to APPROVED. Every status
change is written to the immutable status history with the adjuster, the time and the reason.

## Rejecting a claim
A rejection always needs a written reason. The reason is shared with the customer, so it must be factual, refer to the
policy wording or missing evidence, and must not mention fraud scores or internal risk signals.

## Approval checklist
Before approving, confirm three things. First, if the claimed amount is above ₹50,000, a valid FIR document has been
uploaded. Second, if the claimed amount is at or above the fraud review threshold (₹1,00,000 by default), a fraud
assessment has been completed. Third, the fraud risk level is not HIGH. The system refuses approval when any of these
checks fails.

## Role of AI triage
The AI classification, fraud score and document validation are advisory. They help route and prioritise work, but only
an adjuster or admin changes a claim's status after submission. Never approve or reject a claim on an AI output alone.

## Service standards
Aim for first adjuster contact within 24 hours of submission. Work the oldest SUBMITTED claims first, and pick up claims
with HIGH severity or HIGH fraud risk ahead of routine claims of the same age.
