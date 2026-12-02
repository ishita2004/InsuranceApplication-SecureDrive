# customer-service — Acceptance Criteria

| ID | Given | When | Then |
|---|---|---|---|
| AC-CUS-001 | no account for `asha@example.com` | valid registration is posted | 201, role CUSTOMER, no password in body, `customer.registered` published |
| AC-CUS-002 | an account `asha@example.com` exists | registering `ASHA@example.com` | 409 `EMAIL_ALREADY_REGISTERED` |
| AC-CUS-003 | — | registering with password `password1` | 422 `WEAK_PASSWORD` |
| AC-CUS-004 | — | registering with a date of birth 17 years ago | 422 `UNDERAGE_CUSTOMER` |
| AC-CUS-005 | a registered customer | logging in with correct credentials | 200 with bearer JWT containing `sub`, `role`, `exp` |
| AC-CUS-006 | a registered customer | logging in with wrong password **or** unknown email | 401 `INVALID_CREDENTIALS`, identical message |
| AC-CUS-007 | a logged-in customer | GET /customers/me | 200 own profile |
| AC-CUS-008 | a logged-in customer | PUT /customers/me with new phone | 200 updated, `updated_at` changes |
| AC-CUS-009 | no token / tampered token | GET /customers/me | 401 `UNAUTHENTICATED` |
| AC-CUS-010 | a CUSTOMER token | GET /customers/{other id} or POST /admin/staff | 403 `FORBIDDEN` |
| AC-CUS-011 | an ADMIN token | POST /admin/staff role ADJUSTER | 201 role ADJUSTER; that user can log in |
| AC-CUS-012 | bootstrap admin env vars | service starts | admin exists and can log in |
| AC-CUS-013 | a deactivated account | login | 403 `ACCOUNT_DISABLED` |
| AC-CUS-014 | registration with `role: ADMIN` in body | POST /auth/register | 422 (unknown field rejected) |
