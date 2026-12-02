"""Drive a full claim lifecycle against the services running on localhost (run_local.py or docker compose).

    python scripts/demo_flow.py
"""

import os
import sys
import uuid
import zlib
from datetime import date

import httpx

HOST = os.environ.get("HOST", "127.0.0.1")
CUSTOMER, POLICY, CLAIM, DOCUMENT, FRAUD, NOTIFY = (f"http://{HOST}:{p}/api/v1" for p in range(8001, 8007))
ADMIN = (os.environ.get("BOOTSTRAP_ADMIN_EMAIL", "admin@insurer.local"),
         os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "ChangeMeAdmin1"))
http = httpx.Client(timeout=15)


def call(method: str, url: str, expected: int, **kwargs) -> dict:
    response = http.request(method, url, **kwargs)
    if response.status_code != expected:
        sys.exit(f"FAILED {method} {url}: {response.status_code} {response.text}")
    return response.json() if response.headers.get("content-type", "").startswith("application/json") else {}


def login(email: str, password: str) -> dict[str, str]:
    token = call("POST", f"{CUSTOMER}/auth/login", 200, json={"email": email, "password": password})["access_token"]
    return {"Authorization": f"Bearer {token}"}


def fir_pdf(fir_number: str) -> bytes:
    content = f"BT /F1 11 Tf 72 760 Td (FIRST INFORMATION REPORT) Tj 0 -14 Td (FIR No: {fir_number}) Tj ET".encode()
    stream = zlib.compress(content)
    return (b"%%PDF-1.4\n1 0 obj << /Length %d /Filter /FlateDecode >>\nstream\n" % len(stream) + stream +
            b"\nendstream\nendobj\n%" + b"0" * 1500 + b"\n%%EOF")


def step(text: str) -> None:
    print(f"\n> {text}")


def main() -> None:
    suffix = uuid.uuid4().hex[:6]
    email = f"asha.{suffix}@example.com"

    step("Register customer and log in")
    customer = call("POST", f"{CUSTOMER}/auth/register", 201, json={
        "email": email, "password": "StrongPass123", "full_name": "Asha Rao", "phone": "+919812345678",
        "date_of_birth": "1990-04-01"})
    me = login(email, "StrongPass123")
    print(f"  customer {customer['id']} ({email})")

    step("Admin creates an adjuster")
    admin = login(*ADMIN)
    adjuster_email = f"adjuster.{suffix}@insurer.local"
    call("POST", f"{CUSTOMER}/admin/staff", 201, headers=admin, json={
        "email": adjuster_email, "password": "AdjusterPass1", "full_name": "Ravi Adjuster", "phone": "9876543210",
        "role": "ADJUSTER"})
    adjuster = login(adjuster_email, "AdjusterPass1")

    step("Quote and buy a comprehensive policy")
    series = "".join(chr(ord("A") + int(ch, 16) % 26) for ch in suffix[:2])
    vehicle = {"registration_number": f"MH12{series}{1000 + int(suffix, 16) % 9000}",
               "make": "Hyundai", "model": "Creta", "year": 2024, "vehicle_type": "CAR"}
    body = {"vehicle": vehicle, "coverage_type": "COMPREHENSIVE", "sum_insured": "600000"}
    print(f"  quote: ₹{call('POST', f'{POLICY}/policies/quote', 200, headers=me, json=body)['premium']}")
    policy = call("POST", f"{POLICY}/policies", 201, headers=me, json=body)
    print(f"  policy {policy['policy_number']} {policy['status']} {policy['start_date']} → {policy['end_date']}")

    step("Submit a ₹1,50,000 collision claim with an FIR number")
    fir_number = f"FIR/{suffix}/2026"
    claim = call("POST", f"{CLAIM}/claims", 201, headers=me, json={
        "policy_id": policy["id"], "incident_date": date.today().isoformat(), "incident_location": "Baner, Pune",
        "claimed_amount": "150000", "fir_number": fir_number,
        "description": "Collided with a tanker at the junction; front end and radiator destroyed."})
    c = claim["classification"]
    print(f"  {claim['claim_number']}: AI classified {c['category']} / {c['severity']} (confidence {c['confidence']})")

    step("Fraud service scored the claim from the claim.submitted event")
    claim = call("GET", f"{CLAIM}/claims/{claim['id']}", 200, headers=me)
    assessment = call("GET", f"{FRAUD}/fraud/assessments/{claim['id']}", 200, headers=adjuster)
    print(f"  score {assessment['score']} → {assessment['risk_level']}: "
          f"{', '.join(s['code'] for s in assessment['signals']) or 'no signals'}")

    step("Adjuster starts review; approval is blocked until an FIR document is uploaded (BR-02)")
    call("POST", f"{CLAIM}/claims/{claim['id']}/transition", 200, headers=adjuster, json={"to_status": "IN_REVIEW"})
    blocked = call("POST", f"{CLAIM}/claims/{claim['id']}/transition", 422, headers=adjuster,
                   json={"to_status": "APPROVED"})
    print(f"  approval rejected: {blocked['error']['code']}")

    step("Customer uploads the FIR; the Document Validation Agent checks it")
    document = call("POST", f"{DOCUMENT}/claims/{claim['id']}/documents", 201, headers=me,
                    data={"doc_type": "FIR"}, files={"file": ("fir.pdf", fir_pdf(fir_number), "application/pdf")})
    print(f"  document {document['validation']['status']} {document['validation']['issues'] or ''}")

    step("Adjuster approves and closes the claim")
    for status in ("APPROVED", "CLOSED"):
        claim = call("POST", f"{CLAIM}/claims/{claim['id']}/transition", 200, headers=adjuster,
                     json={"to_status": status})
        print(f"  → {claim['status']}")

    step("Customer notifications")
    for n in reversed(call("GET", f"{NOTIFY}/notifications", 200, headers=me)):
        print(f"  [{n['channel']:<6} {n['status']:<7}] {n['subject']}")
    print("\nDemo complete.")


if __name__ == "__main__":
    main()
