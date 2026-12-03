#
# Copyright (C) 2026 Genius Dynamics
# SPDX-License-Identifier: GPL-3.0-or-later
#

"""The application of the checkdmarc image: summaries, store, API,
scheduler. checkdmarc itself is replaced by fixtures (no DNS).

    python3 -m unittest discover -s tests/unit -v      (needs flask)
"""

import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from checkdmarc_app import store  # noqa: E402
from checkdmarc_app.summary import summarize  # noqa: E402
from fixtures import BAD, GOOD, NXDOMAIN, result_for  # noqa: E402

try:
    import flask  # noqa: F401
    from checkdmarc_app import server
except ImportError:  # pragma: no cover
    server = None


class SummaryTest(unittest.TestCase):
    def test_good_domain(self):
        s = summarize(GOOD, tls_tested=True)
        self.assertEqual(s["status"], "ok")
        self.assertEqual(s["checks"]["dmarc"]["policy"], "reject")
        self.assertEqual(s["checks"]["dmarc"]["rua"], ["mailto:dmarc@reports.example"])
        self.assertEqual(s["checks"]["mta_sts"]["mode"], "enforce")
        self.assertTrue(s["checks"]["mx"]["starttls"])
        self.assertEqual(s["checks"]["bimi"]["status"], "missing")
        self.assertEqual(s["score"], 98)   # BIMI missing: half of its 5
        self.assertEqual(s["problems"], [])

    def test_bad_domain(self):
        s = summarize(BAD, tls_tested=True)
        self.assertEqual(s["status"], "error")
        self.assertEqual(s["checks"]["spf"]["status"], "error")
        self.assertIn("SPF needs 12 DNS lookups (limit 10)", s["problems"])
        self.assertIn("SPF has 3 void DNS lookups (limit 2)", s["problems"])
        self.assertEqual(s["checks"]["dmarc"]["status"], "missing")
        self.assertFalse(s["checks"]["mx"]["starttls"])
        self.assertLess(s["score"], 30)

    def test_policy_none_and_testing_mode_are_warnings(self):
        result = json.loads(json.dumps(GOOD))
        result["dmarc"]["tags"]["p"]["value"] = "none"
        result["mta_sts"]["policy"]["mode"] = "testing"
        s = summarize(result)
        self.assertEqual(s["status"], "warning")
        self.assertEqual(s["checks"]["dmarc"]["status"], "warning")
        self.assertEqual(s["checks"]["mta_sts"]["status"], "warning")
        self.assertIsNone(s["checks"]["mx"]["starttls"])   # not tested

    def test_nonexistent_domain(self):
        s = summarize(NXDOMAIN)
        self.assertFalse(s["exists"])
        self.assertEqual((s["status"], s["score"]), ("error", 0))


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def test_save_latest_history_purge(self):
        now = time.time()
        store.save(self.dir, "a.example", GOOD, summarize(GOOD), now=now - 100 * 86400)
        store.save(self.dir, "a.example", BAD, summarize(BAD), now=now)
        store.save(self.dir, "b.example", GOOD, summarize(GOOD), now=now)
        latest = store.latest(self.dir)
        self.assertEqual(latest["a.example"]["status"], "error")
        self.assertEqual(len(store.history(self.dir, "a.example")), 2)
        self.assertEqual(store.get(self.dir, "b.example")["result"]["domain"], "good.example")
        removed = store.purge(self.dir, 90, keep_domains={"a.example"}, now=now)
        self.assertEqual(removed, 2)   # the old a.example result and every b.example result
        self.assertEqual(list(store.latest(self.dir)), ["a.example"])


@unittest.skipIf(server is None, "flask is not installed")
class ApiTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        with open(os.path.join(self.dir, "domains.json"), "w") as fp:
            json.dump({"domains": ["good.example", "bad.example"]}, fp)
        self.calls = []

        def fake(domain, tls):
            self.calls.append((domain, tls))
            return result_for(domain)

        env = {"DATA_DIR": self.dir, "API_KEY": "k" * 32, "PUBLIC_CHECKS": "true", "SMTP_TLS_CHECKS": "true",
               "PUBLIC_RATE": "3", "CHECK_INTERVAL_HOURS": "6"}
        self.config = server.Config(env)
        self.checker = server.Checker(self.config, check_function=fake)
        self.scheduler = server.Scheduler(self.config, self.checker)
        self.client = server.create_app(self.config, self.checker, self.scheduler).test_client()
        self.auth = {"Authorization": "Bearer " + "k" * 32}

    def test_public_check_cache_and_rate_limit(self):
        r = self.client.get("/api/v1/check/Good.Example.")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json["summary"]["status"], "ok")
        self.assertFalse(r.json["cached"])
        self.assertTrue(self.client.get("/api/v1/check/good.example").json["cached"])
        self.assertEqual(len(self.calls), 1)
        self.client.get("/api/v1/check/good.example")
        self.assertEqual(self.client.get("/api/v1/check/good.example").status_code, 429)
        # The key is not rate limited
        self.assertEqual(self.client.get("/api/v1/check/good.example", headers=self.auth).status_code, 200)

    def test_smtp_tls_needs_the_key(self):
        self.assertEqual(self.client.get("/api/v1/check/good.example?smtp_tls=true").status_code, 403)
        r = self.client.get("/api/v1/check/good.example?smtp_tls=true&format=summary", headers=self.auth)
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("result", r.json)
        self.assertIn(("good.example", True), self.calls)

    def test_private_mode_and_bad_input(self):
        self.config.public_checks = False
        self.assertEqual(self.client.get("/api/v1/check/good.example").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/check/nodot", headers=self.auth).status_code, 400)
        self.assertEqual(self.client.get("/api/v1/domains").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/domains?api_key=wrong").status_code, 401)

    def test_scheduler_and_monitored_endpoints(self):
        r = self.client.get("/api/v1/domains", headers=self.auth)
        self.assertEqual([d["status"] for d in r.json["domains"]], ["pending", "pending"])
        checked = self.scheduler.run_once()
        self.assertEqual(sorted(checked), ["bad.example", "good.example"])
        self.assertEqual(self.scheduler.run_once(), [])          # not due yet
        self.scheduler.request("bad.example")
        self.assertEqual(self.scheduler.run_once(), ["bad.example"])
        r = self.client.get("/api/v1/domains", headers={"X-API-Key": "k" * 32})
        statuses = {d["domain"]: d["status"] for d in r.json["domains"]}
        self.assertEqual(statuses, {"bad.example": "error", "good.example": "ok"})
        r = self.client.get("/api/v1/domains/bad.example", headers=self.auth)
        self.assertEqual(r.json["result"]["spf"]["dns_lookups"], 12)
        r = self.client.get("/api/v1/domains/bad.example/history", headers=self.auth)
        self.assertEqual([h["trigger"] for h in r.json["history"]], ["manual", "scheduled"])
        self.assertEqual(self.client.post("/api/v1/scan", headers=self.auth).status_code, 202)
        self.assertEqual(self.client.post("/api/v1/domains/other.example/check", headers=self.auth).status_code,
                         404)
        r = self.client.post("/api/v1/domains/good.example/check", headers=self.auth)
        self.assertEqual(r.json["summary"]["status"], "ok")

    def test_backend_compatible_endpoint(self):
        r = self.client.get("/domain/good.example?api_key=" + "k" * 32)
        self.assertEqual(r.status_code, 200)
        body = r.json
        for key in ("checkdmarc_version", "timestamp", "cache_expires", "spf", "dmarc"):
            self.assertIn(key, body)
        self.assertEqual(self.client.get("/domain/nope.example").status_code, 404)
        self.assertEqual(self.client.get("/domain/good.example?check_smtp_tls=1").status_code, 401)


if __name__ == "__main__":
    unittest.main()
