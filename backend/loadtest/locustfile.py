"""Load test for the API (SRS NFR-8/9: 1,000 concurrent users, 2-3 s responses).

Run against STAGING only, never production: the authenticated tasks read real
Firestore data and every request is billed. Locust is not an app dependency:

    pip install locust
    LOAD_TOKENS=tokens.txt locust -f loadtest/locustfile.py --host https://api-staging.example \
        --users 1000 --spawn-rate 50 --run-time 10m --headless --csv loadtest/results

`tokens.txt` holds Firebase ID tokens for synthetic staging accounts, one per line, as
`role<TAB>token` (admin/teacher/therapist/parent). Tokens expire after an hour, so mint
them just before the run. Without the file only the public endpoints are exercised.

What is deliberately NOT exercised: AI endpoints (paid per call; their latency is the
provider's), panic alerts (they notify every staff member; see measure_panic_latency.py),
payments checkout and uploads. Most dashboard reads go browser -> Firestore directly, so
API load is a fraction of user load; dashboard load time is measured separately in the
browser (docs/TEST_RESULTS.md).
"""
import itertools
import os
import random

from locust import HttpUser, between, task

TOKENS = {}
if os.getenv("LOAD_TOKENS") and os.path.exists(os.environ["LOAD_TOKENS"]):
    with open(os.environ["LOAD_TOKENS"], encoding="utf-8") as handle:
        for line in handle:
            role, _, token = line.strip().partition("\t")
            if token:
                TOKENS.setdefault(role, []).append(token)
CYCLES = {role: itertools.cycle(tokens) for role, tokens in TOKENS.items()}


class Visitor(HttpUser):
    """Anyone: health checks, as the load balancer and uptime monitor do."""
    weight = 1
    wait_time = between(5, 15)

    @task
    def health(self):
        self.client.get("/health")


class SignedInUser(HttpUser):
    """A signed-in staff member or parent moving between dashboard pages."""
    weight = 9 if TOKENS else 0
    wait_time = between(2, 8)

    def on_start(self):
        self.role = random.choice(list(CYCLES)) if CYCLES else None
        self.headers = {"Authorization": f"Bearer {next(CYCLES[self.role])}"} if self.role else {}

    def get(self, path, name=None):
        self.client.get(path, headers=self.headers, name=name or path)

    @task(4)
    def push_config(self):  # every page load (notifications menu)
        self.get("/api/push/config")

    @task(2)
    def payments_config(self):  # fees page
        if self.role in ("admin", "parent"):
            self.get("/api/payments/config")

    @task(3)
    def therapy_sessions(self):  # therapy calendar
        if self.role in ("admin", "therapist"):
            self.get("/api/therapy-sessions")

    @task(2)
    def regression_alerts(self):  # regression panel
        if self.role in ("admin", "teacher", "therapist"):
            self.get("/api/regression/alerts")

    @task(1)
    def panic_history(self):  # admin alerts page (read only)
        if self.role == "admin":
            self.get("/api/panic/alerts?status=active", name="/api/panic/alerts")
