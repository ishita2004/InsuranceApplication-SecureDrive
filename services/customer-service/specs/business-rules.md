# customer-service — Business Rules

| ID | Rule | Error code | Canonical |
|---|---|---|---|
| BR-CUS-001 | Email is unique (case-insensitive) across customers and staff. | `EMAIL_ALREADY_REGISTERED` (409) | — |
| BR-CUS-002 | Password ≥ 10 chars with at least one upper-case letter, one lower-case letter and one digit. | `WEAK_PASSWORD` (422) | SEC-03 |
| BR-CUS-003 | Customers must be at least 18 years old on the registration date. | `UNDERAGE_CUSTOMER` (422) | — |
| BR-CUS-004 | Public registration always creates role CUSTOMER; staff roles only via `POST /admin/staff` by an ADMIN. | `FORBIDDEN` (403) | SEC-04 |
| BR-CUS-005 | Login failure returns the same error for unknown email and wrong password. | `INVALID_CREDENTIALS` (401) | SEC-08 |
| BR-CUS-006 | Inactive accounts cannot log in. | `ACCOUNT_DISABLED` (403) | — |
| BR-CUS-007 | Passwords are stored only as PBKDF2-SHA256 hashes. | — | SEC-02 |
| BR-CUS-008 | A customer can view/update only their own profile; staff can view any customer. | `FORBIDDEN` (403) | SEC-04 |
| BR-CUS-009 | On startup, if `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` are set and no such user exists, an ADMIN is created. | — | — |
| BR-CUS-010 | Successful registration publishes `customer.registered`. | — | AR-06 |
