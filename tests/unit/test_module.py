#
# Copyright (C) 2026 Genius Dynamics
# SPDX-License-Identifier: GPL-3.0-or-later
#

"""Module code of ns8-checkdmarc (imageroot/pypkg/checkdmarc_ns8.py): the
container files, routes, domain sources, metrics, action schemas.

    python3 -m unittest discover -s tests/unit -v
"""

import json
import os
from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "imageroot/pypkg"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
agent_stub = types.ModuleType("agent")
agent_stub.SD_WARNING = "<4>"
agent_stub.tasks = MagicMock()
sys.modules.setdefault("agent", agent_stub)

import checkdmarc_ns8 as cd  # noqa: E402
from checkdmarc_app import store  # noqa: E402
from checkdmarc_app.summary import summarize  # noqa: E402
from fixtures import BAD, GOOD  # noqa: E402


class StateDir(unittest.TestCase):
    def setUp(self):
        self.cwd = os.getcwd()
        os.chdir(tempfile.mkdtemp(prefix="checkdmarc-"))
        self.env = patch.dict(os.environ, {"MODULE_ID": "checkdmarc1", "TCP_PORTS": "20010,20011"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        os.chdir(self.cwd)


class RenderTest(StateDir):
    def test_files_of_the_containers(self):
        settings = cd.load_settings()
        settings.update({"host": "check.example.org", "domains": ["Example.org", "b.example"],
                         "smtp_tls_checks": True})
        self.assertTrue(cd.render(settings))
        env = dict(line.split("=", 1) for line in open(cd.APP_ENV).read().splitlines())
        self.assertEqual(env["SMTP_TLS_CHECKS"], "true")
        self.assertEqual(env["BACKEND_URL"], "http://127.0.0.1:8080")
        self.assertEqual(env["SITE_OWNER_URL"], "https://check.example.org/")
        self.assertNotIn("API_KEY", env)
        self.assertEqual(oct(os.stat(cd.SECRET_ENV).st_mode & 0o777), "0o600")
        self.assertIn(f"API_KEY={cd.read_api_key()}", open(cd.SECRET_ENV).read())
        self.assertEqual(json.load(open(cd.DOMAINS_FILE))["domains"], ["b.example", "example.org"])
        self.assertFalse(cd.render(settings))
        old = cd.read_api_key()
        cd.ensure_api_key(regenerate=True)
        self.assertNotEqual(cd.read_api_key(), old)

    def test_routes_and_allowlists(self):
        settings = cd.load_settings()
        settings.update({"host": "check.example.org", "api_allowlist": ["10.0.0.0/8"]})
        routes = cd.routes(settings)
        self.assertEqual(routes["checkdmarc1"]["url"], "http://127.0.0.1:20011")
        self.assertEqual(routes["checkdmarc1"]["ip_allowlist"], [])
        self.assertEqual(routes["checkdmarc1-api"]["path"], "/api")
        self.assertEqual(routes["checkdmarc1-api"]["url"], "http://127.0.0.1:20010")
        self.assertEqual(routes["checkdmarc1-api"]["ip_allowlist"], ["10.0.0.0/8"])
        settings.update({"web_enabled": False})
        self.assertIsNone(cd.routes(settings)["checkdmarc1"])
        settings.update({"host": ""})
        self.assertEqual(cd.routes(settings), {"checkdmarc1": None, "checkdmarc1-api": None})


class SourcesTest(StateDir):
    def test_extract_domains_of_each_module(self):
        kumomta = {"domains": [{"domain": "send.example"}], "require_verified_domains": True}
        rules = {"rules": [{"domain": "alias.example", "id": "r1"}], "srs_domain": "x"}
        parsedmarc = {"tenants": [{"name": "acme", "domains": ["acme.example", "Bad Domain"]}]}
        mail = [{"domain": "mail.example", "addusers": True}]
        self.assertEqual(cd.extract_domains("kumomta1", kumomta), ["send.example"])
        self.assertEqual(cd.extract_domains("kumomta1", rules), ["alias.example"])
        self.assertEqual(cd.extract_domains("parsedmarc1", parsedmarc), ["acme.example"])
        self.assertEqual(cd.extract_domains("mail1", mail), ["mail.example"])
        self.assertEqual(cd.extract_domains("mail1", "junk"), [])

    def test_fetch_source_and_events(self):
        def runner(agent_id, action, data, extra):
            if action == "list-domains":
                return {"exit_code": 0, "output": {"domains": [{"domain": "send.example"}]}}
            return {"exit_code": 0, "output": {"rules": [{"domain": "alias.example"}]}}
        self.assertEqual(cd.fetch_source("kumomta1", runner), ["alias.example", "send.example"])
        with self.assertRaises(RuntimeError):
            cd.fetch_source("mail1", lambda **kw: {"exit_code": 1})
        settings = cd.load_settings()
        settings["domains"] = ["manual.example"]
        self.assertTrue(cd.apply_event({"domains": [{"domain": "k.example"}]}, "kumomta1"))
        self.assertFalse(cd.apply_event({"domains": [{"domain": "k.example"}]}, "kumomta1"))
        self.assertFalse(cd.apply_event({"domains": ["x.example"]}, "traefik1"))
        # Not monitored until the source is enabled
        self.assertEqual(cd.monitored_domains(settings), ["manual.example"])
        settings["sync_sources"] = ["kumomta1"]
        self.assertEqual(cd.monitored_domains(settings), ["k.example", "manual.example"])
        self.assertEqual(cd.domain_sources(settings)["k.example"], ["kumomta1"])

    def test_list_sources(self):
        rdb = MagicMock()
        rdb.hgetall.return_value = {"kumomta1": "1", "parsedmarc2": "1", "traefik1": "1", "mail1": "2"}
        rdb.get.return_value = ""
        kinds = [(s["module_id"], s["kind"]) for s in cd.list_sources(rdb)]
        self.assertEqual(kinds, [("kumomta1", "kumomta"), ("mail1", "mail"), ("parsedmarc2", "parsedmarc")])
        rdb.hgetall.return_value = {"mailcow1": "1", "carbonio1": "1", "postal3": "2"}
        kinds = [s["module_id"] for s in cd.list_sources(rdb)]
        self.assertEqual(kinds, ["carbonio1", "mailcow1", "postal3"])

    def test_mail_module_source(self):
        def runner(agent_id, action, data, extra):
            self.assertEqual((agent_id, action), ("module/mailcow1", "list-domains"))
            return {"exit_code": 0, "output": {"domains": [{"domain": "example.org", "records": []}],
                                               "settings": {}}}
        self.assertEqual(cd.fetch_source("mailcow1", runner), ["example.org"])

    def test_dns_host(self):
        rdb = MagicMock()
        rdb.get.return_value = ""
        self.assertEqual(cd.dns_host("example.org", rdb, MagicMock())["dnshelper"], "")
        rdb.get.return_value = "dnshelper1"

        def runner(agent_id, action, data, extra):
            if action == "has-zone":
                return {"exit_code": 0, "output": {"managed": True, "zone": "example.org", "allowed": True}}
            return {"exit_code": 0, "output": {"zone": "example.org", "owners": [
                {"name": "dkim._domainkey.mail", "type": "TXT", "callers": ["module/mailcow1"]},
                {"name": "_dmarc", "type": "TXT", "callers": ["module/mailcow1"]},
                {"name": "www", "type": "CNAME", "callers": ["module/web1"]}]}}
        out = cd.dns_host("mail.example.org", rdb, runner)
        self.assertEqual((out["managed"], out["zone"]), (True, "example.org"))
        self.assertEqual([o["name"] for o in out["owners"]], ["dkim._domainkey.mail.example.org"])
        out = cd.dns_host("example.org", rdb, runner)
        self.assertEqual(len(out["owners"]), 3)


class MetricsTest(StateDir):
    def test_export(self):
        settings = cd.load_settings()
        settings["domains"] = ["good.example", "bad.example", "new.example"]
        now = time.time()
        store.save(cd.DATA_DIR, "good.example", GOOD, summarize(GOOD, True), tls_tested=True, now=now)
        store.save(cd.DATA_DIR, "bad.example", BAD, summarize(BAD, True), tls_tested=True, now=now)
        text = cd.export_metrics(settings, store.latest(cd.DATA_DIR), now)
        self.assertIn("checkdmarc_monitored_domains 3", text)
        self.assertIn('checkdmarc_spf_dns_lookups{domain="bad.example"} 12', text)
        self.assertIn('checkdmarc_dmarc_policy{domain="good.example"} 2', text)
        self.assertIn('checkdmarc_mx_starttls{domain="bad.example"} 0', text)
        self.assertIn('checkdmarc_check_status{domain="bad.example",check="dmarc"} 2', text)
        self.assertIn('checkdmarc_domain_status{domain="bad.example"} 3', text)
        self.assertNotIn("new.example", text)
        for line in text.splitlines():
            if line and not line.startswith("#"):
                float(line.rsplit(" ", 1)[1])

    def test_rules_dashboard_and_publish(self):
        rules = json.loads(cd.alert_rules())
        names = [r["alert"] for r in rules["groups"][0]["rules"]]
        self.assertIn("CheckdmarcSpfTooManyLookups", names)
        dash = cd.dashboard("checkdmarc1")
        self.assertTrue(dash["uid"].startswith("checkdmarc-"))
        rdb = MagicMock()
        rdb.hget.return_value = None
        self.assertEqual(cd.publish_metrics(rdb, "checkdmarc1", True), (True, True))
        rdb.hdel.return_value = 1
        self.assertEqual(cd.publish_metrics(rdb, "checkdmarc1", False), (True, True))


class SchemaTest(unittest.TestCase):
    def test_examples_validate(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        actions = ROOT / "imageroot/actions"
        for path in sorted(actions.glob("*/validate-*.json")):
            schema = json.loads(path.read_text())
            jsonschema.Draft7Validator.check_schema(schema)
            for example in schema.get("examples", []):
                jsonschema.validate(example, schema)
        props = json.loads((actions / "configure-module/validate-input.json").read_text())["properties"]
        self.assertEqual(set(props) - {"regenerate_api_key"}, set(cd.DEFAULTS))

    def test_steps_are_executable(self):
        for path in (ROOT / "imageroot").glob("**/*"):
            if path.is_file() and path.parent.name not in ("pypkg", "user", "etc") and not path.suffix:
                self.assertTrue(os.access(path, os.X_OK), path)


if __name__ == "__main__":
    unittest.main()
