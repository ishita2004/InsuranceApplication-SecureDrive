# notification-service — Acceptance Criteria

| ID | Given | When | Then |
|---|---|---|---|
| AC-NOT-001 | — | `customer.registered` | IN_APP + EMAIL (SENT) welcome notifications; contact stored |
| AC-NOT-002 | a registered customer | `claim.status_changed` to APPROVED | IN_APP + EMAIL "Claim … is now APPROVED" |
| AC-NOT-003 | an unknown customer (no registration event) | `policy.purchased` | IN_APP SENT, EMAIL SKIPPED |
| AC-NOT-004 | — | `fraud.assessed` HIGH / LOW | one STAFF_ALERT / nothing; customer never sees it |
| AC-NOT-005 | — | `document.uploaded` INVALID | IN_APP "Action needed…" only |
| AC-NOT-006 | the email sender fails | event consumed | EMAIL stored FAILED; IN_APP still SENT |
| AC-NOT-007 | the same event twice | consumed | notifications created once |
| AC-NOT-008 | customer A | marks customer B's notification read | 404 |
| AC-NOT-009 | own unread notification | mark read, then list unread_only | `read_at` set; not in unread list |
