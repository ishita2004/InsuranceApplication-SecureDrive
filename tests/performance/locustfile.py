"""Load test against the docker-compose stack (not collected by pytest).

    pip install locust
    docker compose up -d --build
    locust -f tests/performance/locustfile.py --headless -u 50 -r 10 -t 2m --host http://localhost

Each simulated customer registers, buys a policy and repeatedly reads/submits claims.
Pass criteria (skill.md §3): p95 < 200 ms for CRUD endpoints, error rate < 1 %.
"""

import random
import string
import uuid
from datetime import UTC, datetime

from locust import HttpUser, between, task

CUSTOMER, POLICY, CLAIM = "http://localhost:8001", "http://localhost:8002", "http://localhost:8003"


def _registration_number() -> str:
    return "MH" + str(random.randint(10, 99)) + "".join(random.choices(string.ascii_uppercase, k=2)) + \
        str(random.randint(1000, 9999))


class Customer(HttpUser):
    wait_time = between(0.5, 2)

    def on_start(self) -> None:
        email = f"load-{uuid.uuid4().hex[:10]}@example.com"
        self.client.post(f"{CUSTOMER}/api/v1/auth/register", json={
            "email": email, "password": "StrongPass123", "full_name": "Load Tester", "phone": "9812345678",
            "date_of_birth": "1990-01-01"}, name="register")
        token = self.client.post(f"{CUSTOMER}/api/v1/auth/login", json={
            "email": email, "password": "StrongPass123"}, name="login").json()["access_token"]
        self.headers = {"Authorization": f"Bearer {token}"}
        policy = self.client.post(f"{POLICY}/api/v1/policies", headers=self.headers, name="buy policy", json={
            "vehicle": {"registration_number": _registration_number(), "make": "Maruti", "model": "Swift",
                        "year": 2023, "vehicle_type": "CAR"},
            "coverage_type": "COMPREHENSIVE", "sum_insured": "600000"}).json()
        self.policy_id = policy["id"]

    @task(5)
    def list_claims(self) -> None:
        self.client.get(f"{CLAIM}/api/v1/claims", headers=self.headers, name="list claims")

    @task(3)
    def list_policies(self) -> None:
        self.client.get(f"{POLICY}/api/v1/policies", headers=self.headers, name="list policies")

    @task(1)
    def submit_claim(self) -> None:
        self.client.post(f"{CLAIM}/api/v1/claims", headers=self.headers, name="submit claim", json={
            "policy_id": self.policy_id, "incident_date": datetime.now(UTC).date().isoformat(),
            "incident_location": "Pune", "claimed_amount": str(random.randint(5000, 45000)),
            "description": "Minor collision in city traffic, bumper and headlamp damaged."})
