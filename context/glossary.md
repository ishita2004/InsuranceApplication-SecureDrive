# Glossary

| Term | Meaning |
|---|---|
| Adjuster | Insurer employee who assesses claims and decides approval/rejection |
| Claim | Customer request for compensation for a loss covered by a policy |
| Comprehensive cover | Own-damage + third-party liability cover |
| Third-party (TP) cover | Covers only liability towards third parties (legally mandatory in India) |
| FIR | First Information Report — police report; mandatory here for claims > ₹50,000 |
| IDV | Insured Declared Value — the sum insured, roughly the vehicle's market value |
| Sum insured | Maximum payable under the policy (= IDV here) |
| Premium | Price paid for the policy term |
| Policy term | Period between `start_date` and `end_date` (inclusive) |
| Renewal | Extending a policy for another term; not allowed after cancellation |
| Fraud score | 0–100 probability-like indicator produced by the Fraud Detection Agent |
| Fraud review threshold | `FRAUD_REVIEW_THRESHOLD` — claim amount from which a fraud assessment is mandatory before approval |
| Signal | A coded reason contributing to a fraud score (e.g. `EARLY_CLAIM`) |
| Evidence | Input field names an AI agent relied on for an output; used to detect hallucinations |
| Hallucination (eval) | Agent output that cites evidence not present in its input, or emits a label/code outside the allowed catalogue |
| Regression (eval) | A dataset case that passed in the recorded baseline but fails now |
| Correlation ID | Request-scoped UUID propagated through logs, HTTP headers and events |
| Envelope | Standard event wrapper (`event_id`, `event_type`, `version`, `occurred_at`, `producer`, `correlation_id`, `payload`) |
| SDD | Specification-Driven Development: spec → tests → code |
| RC | Registration Certificate of the vehicle |
