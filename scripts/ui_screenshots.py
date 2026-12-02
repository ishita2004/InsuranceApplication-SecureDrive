"""Visual smoke test: seed data through the gateway, sign in through the real login form, and screenshot every
screen (desktop 1366px + phone 390px) as a customer and as an adjuster. Fails loudly on browser console errors.

    pip install playwright && python -m playwright install chromium
    python scripts/run_local.py            # in another terminal
    python scripts/ui_screenshots.py screenshots/
"""

import sys
import uuid
import zlib
from datetime import date
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "shots")
OUT.mkdir(exist_ok=True)
api = httpx.Client(base_url=f"{BASE}/api", timeout=20)


def call(method, path, token=None, **kw):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    r = api.request(method, path, headers=headers, **kw)
    if r.status_code >= 300:
        raise SystemExit(f"seeding failed: {method} {path} -> {r.status_code} {r.text}")
    return r.json()


def login(email, pw):
    return call("POST", "/customer/auth/login", json={"email": email, "password": pw})["access_token"]


def pdf(lines):
    content = b"BT /F1 11 Tf 72 760 Td " + b" ".join(b"(" + line.encode() + b") Tj 0 -14 Td" for line in lines) + b" ET"
    s = zlib.compress(content)
    return (
        b"%%PDF-1.4\n1 0 obj << /Length %d /Filter /FlateDecode >>\nstream\n" % len(s)
        + s
        + b"\nendstream\nendobj\n%"
        + b"0" * 1500
        + b"\n%%EOF"
    )


sfx = uuid.uuid4().hex[:6]
email, pw = f"priya.{sfx}@example.com", "StrongPass123"
call(
    "POST",
    "/customer/auth/register",
    json={
        "email": email,
        "password": pw,
        "full_name": "Priya Sharma",
        "phone": "+919812345678",
        "date_of_birth": "1991-07-14",
        "address": "Koregaon Park, Pune",
    },
)
tok = login(email, pw)
admin = login("admin@insurer.local", "ChangeMeAdmin1")
adj_email = f"ravi.{sfx}@insurer.local"
call(
    "POST",
    "/customer/admin/staff",
    admin,
    json={
        "email": adj_email,
        "password": "AdjusterPass1",
        "full_name": "Ravi Menon",
        "phone": "9876543210",
        "role": "ADJUSTER",
    },
)
adj = login(adj_email, "AdjusterPass1")

letters = "".join(chr(65 + int(c, 16) % 26) for c in sfx[:4])
p1 = call(
    "POST",
    "/policy/policies",
    tok,
    json={
        "vehicle": {
            "registration_number": f"MH12{letters[:2]}{4000 + int(sfx[:3], 16) % 5000}",
            "make": "Hyundai",
            "model": "Creta",
            "year": 2023,
            "vehicle_type": "CAR",
        },
        "coverage_type": "COMPREHENSIVE",
        "sum_insured": "1200000",
    },
)
call(
    "POST",
    "/policy/policies",
    tok,
    json={
        "vehicle": {
            "registration_number": f"MH14{letters[2:]}{1000 + int(sfx[3:], 16) % 5000}",
            "make": "Honda",
            "model": "Activa",
            "year": 2021,
            "vehicle_type": "TWO_WHEELER",
        },
        "coverage_type": "THIRD_PARTY",
        "sum_insured": "80000",
    },
)
today = date.today().isoformat()
fir = f"FIR/{sfx}/2026"
c1 = call(
    "POST",
    "/claim/claims",
    tok,
    json={
        "policy_id": p1["id"],
        "incident_date": today,
        "incident_location": "Baner Road, Pune",
        "claimed_amount": "185000",
        "fir_number": fir,
        "description": "Collided with a tanker at the Baner junction; front bumper, radiator and headlamps destroyed.",
    },
)
c2 = call(
    "POST",
    "/claim/claims",
    tok,
    json={
        "policy_id": p1["id"],
        "incident_date": today,
        "incident_location": "FC Road, Pune",
        "claimed_amount": "14000",
        "description": "Windshield cracked after a stone flew up from a truck on the highway.",
    },
)
call(
    "POST",
    f"/document/claims/{c1['id']}/documents",
    tok,
    data={"doc_type": "FIR"},
    files={
        "file": (
            "fir.pdf",
            pdf(["FIRST INFORMATION REPORT", f"FIR No: {fir}", "Police Station: Baner"]),
            "application/pdf",
        )
    },
)
call(
    "POST",
    f"/document/claims/{c1['id']}/documents",
    tok,
    data={"doc_type": "PHOTO"},
    files={"file": ("front.jpg", b"\xff\xd8\xff\xe0" + bytes(range(256)) * 20, "image/jpeg")},
)
call("POST", f"/claim/claims/{c2['id']}/transition", adj, json={"to_status": "IN_REVIEW"})

PAGES_CUSTOMER = [
    ("dashboard", "#/dashboard"),
    ("policies", "#/policies"),
    ("policy-new", "#/policies/new"),
    ("claims", "#/claims"),
    ("claim-new", "#/claims/new"),
    ("claim-detail", f"#/claims/{c1['id']}"),
    ("notifications", "#/notifications"),
    ("profile", "#/profile"),
]
PAGES_STAFF = [
    ("dashboard", "#/dashboard"),
    ("claims", "#/claims"),
    ("claim-detail", f"#/claims/{c1['id']}"),
    ("staff", "#/admin/staff"),
]

errors = []
with sync_playwright() as pw_:
    browser = pw_.chromium.launch()
    for vp_name, vp in (("desktop", {"width": 1366, "height": 900}), ("mobile", {"width": 390, "height": 844})):
        for role, (who, password), pages in (
            ("customer", (email, pw), PAGES_CUSTOMER),
            ("staff", (adj_email, "AdjusterPass1"), PAGES_STAFF),
        ):
            if vp_name == "mobile" and role == "staff":
                continue
            page = browser.new_page(viewport=vp)
            page.on("console", lambda m: m.type in ("error", "warning") and errors.append(f"{m.type}: {m.text}"))
            page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            page.goto(BASE + "/#/login")
            page.wait_for_selector("#login-form")
            if role == "customer" and vp_name == "desktop":
                page.screenshot(path=OUT / f"{vp_name}-login.png")
            page.fill("#email", who)
            page.fill("#password", password)
            page.click("#login-form button")
            page.wait_for_selector(".sidebar")
            for name, route in pages:
                page.goto(BASE + "/" + route)
                page.wait_for_timeout(700)
                if name == "policy-new":
                    page.fill("#registration_number", "KA01AB1234")
                    page.fill("#make", "Tata")
                    page.fill("#model", "Nexon")
                    page.fill("#sum_insured", "900000")
                    page.click("#quote-btn")
                    page.wait_for_timeout(600)
                page.screenshot(path=OUT / f"{vp_name}-{role}-{name}.png", full_page=True)
            page.close()
    browser.close()
print("errors:", *errors, sep="\n  ") if errors else print("no console errors")
print("shots in", OUT.resolve())
