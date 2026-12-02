# customer-service — Test Scenarios & Traceability

| TS | Scenario | AC | BR | Test |
|---|---|---|---|---|
| TS-CUS-001 | Register happy path + event | AC-CUS-001 | BR-CUS-010 | `integration/test_api.py::test_register_creates_customer_and_publishes_event` |
| TS-CUS-002 | Duplicate email case-insensitive | AC-CUS-002 | BR-CUS-001 | `integration/test_api.py::test_register_duplicate_email_case_insensitive` |
| TS-CUS-003 | Weak password variants | AC-CUS-003 | BR-CUS-002 | `unit/test_domain.py::test_password_policy` |
| TS-CUS-004 | Age boundary 18 years exactly / one day short | AC-CUS-004 | BR-CUS-003 | `unit/test_domain.py::test_age_boundary` |
| TS-CUS-005 | Login success, token claims | AC-CUS-005 | — | `integration/test_api.py::test_login_returns_valid_jwt` |
| TS-CUS-006 | Login failure indistinguishable | AC-CUS-006 | BR-CUS-005 | `integration/test_api.py::test_login_failures_are_indistinguishable` |
| TS-CUS-007 | Profile read/update | AC-CUS-007/008 | BR-CUS-008 | `integration/test_api.py::test_get_and_update_profile` |
| TS-CUS-008 | Missing/tampered/expired token | AC-CUS-009 | SEC-01 | `integration/test_api.py::test_requires_valid_token` |
| TS-CUS-009 | RBAC on staff endpoints | AC-CUS-010/011 | BR-CUS-004 | `integration/test_api.py::test_staff_creation_rbac` |
| TS-CUS-010 | Bootstrap admin | AC-CUS-012 | BR-CUS-009 | `integration/test_api.py::test_bootstrap_admin` |
| TS-CUS-011 | Disabled account | AC-CUS-013 | BR-CUS-006 | `integration/test_api.py::test_disabled_account_cannot_login` |
| TS-CUS-012 | Mass-assignment of role | AC-CUS-014 | BR-CUS-004 | `integration/test_api.py::test_register_rejects_role_field` |
| TS-CUS-013 | Password hash format/verify | — | BR-CUS-007 | `unit/test_domain.py::test_password_hashing` |
| TS-CUS-014 | Password never logged / returned | — | SEC-07 | `integration/test_api.py::test_register_creates_customer_and_publishes_event` |
