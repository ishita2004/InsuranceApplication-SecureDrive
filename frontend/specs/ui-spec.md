# frontend — UI Specification

Single-page web app "SecureDrive Insurance" served by `frontend_app` on **port 8000**.
Plain HTML/CSS/ES modules — no build step, no third-party runtime code.

## Architecture
| Concern | Decision |
|---|---|
| Hosting | FastAPI serves `static/` and a same-origin API gateway (no CORS needed) |
| Gateway | `/api/{service}/{path}` → `<SERVICE_URL>/api/v1/{path}`; forwards `Authorization`, `Content-Type`, `X-Correlation-ID`; returns status, body, `Content-Type`, `Content-Disposition`, `X-Correlation-ID` |
| Services | `customer`, `policy`, `claim`, `document`, `fraud`, `notification` (URLs from env `*_SERVICE_URL`) |
| Routing | Hash routes (`#/claims/<id>`) |
| Session | JWT in `sessionStorage` (cleared when the tab closes); 401 from any call → back to login |

## Gateway rules
| ID | Rule |
|---|---|
| FE-GW-001 | Unknown service → 404 `UNKNOWN_SERVICE` |
| FE-GW-002 | Path containing `..` segments → 400 `INVALID_PATH` |
| FE-GW-003 | Upstream unreachable → 503 `UPSTREAM_UNAVAILABLE` in the shared error envelope |
| FE-GW-004 | Every response carries `Content-Security-Policy: default-src 'self'; img-src 'self' data: blob:; frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` |
| FE-GW-005 | Only allow-listed headers are forwarded in either direction |

## Screens
| Route | Roles | Content |
|---|---|---|
| `#/login`, `#/register` | public | Sign in (all roles) · customer registration with password policy hint |
| `#/dashboard` | all | Customer: active policies, open claims, unread notifications, quick actions. Staff: claim counts by status, queue needing action, HIGH-risk claims |
| `#/policies` | all | Customer: own policies with Cancel (ACTIVE) / Renew (ACTIVE ≤ 30 days to expiry, EXPIRED). Staff: all policies, read-only (admins may cancel) |
| `#/policies/new` | CUSTOMER | Vehicle + cover form → live quote with breakdown → Buy |
| `#/claims` | all | Table with status filter; staff see all claims |
| `#/claims/new` | CUSTOMER | Active policy picker, incident data, amount; FIR number becomes required above ₹50,000 |
| `#/claims/<id>` | owner, staff | Summary, AI classification, status timeline, documents (upload for owner while not CLOSED, download), staff: fraud panel + re-run analysis, customer details, lifecycle actions, "Ask the copilot" card (question box, suggested questions, answer with numbered sources from `POST /api/claim/assistant/ask` with this `claim_id`; "not enough support" shown as a warning) |
| `#/notifications` | all | List, unread highlight, mark read |
| `#/profile` | all | View/update name, phone, address |
| `#/admin/staff` | ADMIN | Create ADJUSTER/ADMIN accounts |

## UX rules
- Business-rule errors show a plain-language message plus the error code (e.g. "An FIR document must be uploaded before this claim can be approved · FIR_DOCUMENT_REQUIRED").
- Money is formatted `₹1,50,000.00` (en-IN). Dates are shown in local format.
- Fraud data is shown only to staff (the API returns `fraud: null` to customers, BR-CLM-017).
- Status badges: SUBMITTED blue, IN_REVIEW amber, APPROVED green, REJECTED red, CLOSED grey; validation VALID green, NEEDS_REVIEW amber, INVALID red; risk LOW green, MEDIUM amber, HIGH red.
- Works from 360 px wide upwards; keyboard accessible; visible focus; labelled form controls.

## Visual design (v1.1)
- Design tokens in `styles.css` with automatic dark mode (`prefers-color-scheme`); inline SVG icon set (`js/icons.js`).
- Claim page: 4-step progress tracker (Submitted → In review → Decision → Closed, rejection shown in red), AI triage card
  with confidence bar, drag-and-drop document upload, staff approval checklist (FIR document, fraud assessment, risk).
- Customer policies as vehicle cards with a validity bar; staff dashboard charts (claims by status and AI category);
  customer dashboard "Needs your attention" tasks (missing FIR, renewals due).
- Notifications: one row per event with its delivery channels (in-app + email copies merged); grouped by day.
- Below 820 px the sidebar becomes a drawer, tables become stacked cards and the status/actions column comes first.
- Skeleton loaders while pages load; relative times ("12 minutes ago"); amounts without trailing `.00`.
- Visual smoke test: `python scripts/ui_screenshots.py <dir>` (Playwright; fails on browser console errors).

## Security
- All dynamic text is HTML-escaped before rendering (no `innerHTML` with raw API data).
- No inline scripts or styles (enforced by the CSP).
- Downloads use an authenticated `fetch` → `Blob` → object URL.
