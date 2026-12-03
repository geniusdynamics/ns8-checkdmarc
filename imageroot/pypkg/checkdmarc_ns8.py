#
# Copyright (C) 2026 Genius Dynamics
# SPDX-License-Identifier: GPL-3.0-or-later
#

"""Settings, secrets, Traefik routes, domain sources and cluster metrics of
the ns8-checkdmarc module. Runs on the host (actions, events, bin/), in the
state directory of the module.

Files under state/:
- settings.json             every setting, no secrets
- secrets/api_key           API key of the HTTP API (0600)
- app.env                   environment of the application container
- secrets/app-secrets.env   API_KEY for the containers (0600)
- data/domains.json         monitored domains, read by the application
- data/results.db           results of the checks (checkdmarc_app.store)
- synced-domains.json       domains received from other modules, per source
"""

import copy
import hashlib
import ipaddress
import json
import os
import re
import secrets
import sys
import urllib.error
import urllib.request

import agent

SETTINGS_FILE = "settings.json"
SECRETS_DIR = "secrets"
API_KEY_FILE = "secrets/api_key"
APP_ENV = "app.env"
SECRET_ENV = "secrets/app-secrets.env"
DATA_DIR = "data"
DOMAINS_FILE = "data/domains.json"
SYNC_FILE = "synced-domains.json"

DEFAULTS = {
    # Traefik: one host name for the web frontend (/) and the API (/api)
    "host": "",
    "lets_encrypt": False,
    "http2https": True,
    # Bundled web frontend (checkdmarc-web-frontend) at https://<host>/
    "web_enabled": True,
    "web_allowlist": [],            # empty: reachable from anywhere
    "site_name": "Domain checkup",
    "site_owner": "",
    "site_owner_url": "",
    # HTTP API at https://<host>/api/v1
    "api_enabled": True,
    "api_allowlist": [],
    "public_checks": True,          # on-demand checks without the key (rate limited)
    "public_rate": 30,              # public checks per minute and client
    # Checks
    "smtp_tls_checks": False,       # STARTTLS tests of the MX hosts (outbound port 25)
    "nameservers": [],              # empty: the resolver of the node
    "dns_timeout": 2.0,
    "bimi_selector": "default",
    "cache_max_age": 1800,          # seconds an on-demand result is reused
    # Monitoring
    "domains": [],                  # monitored domains entered here
    "sync_sources": [],             # module ids (kumomta1, parsedmarc1, mail1...) whose domains are monitored
    "check_interval_hours": 6,
    "retention_days": 90,
    # Cluster metrics module (ns8-metrics)
    "metrics_enabled": True,
}

SOURCE_RE = re.compile(r"^(kumomta|parsedmarc|mail|postal|mailcow|carbonio)[0-9]+$")
DOMAIN_RE = re.compile(r"^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$")
SYNC_EVENTS = ("kumomta-domains-changed", "dmarc-domains-changed")


def log(message):
    print(message, file=sys.stderr)


def write_file(path, content, mode=0o644):
    """Atomic write; returns True if the content changed"""
    if isinstance(content, str):
        content = content.encode()
    try:
        with open(path, "rb") as fp:
            if fp.read() == content:
                if (os.stat(path).st_mode & 0o777) != mode:
                    os.chmod(path, mode)
                return False
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "wb") as fp:
        fp.write(content)
    os.chmod(tmp, mode)
    os.replace(tmp, path)
    return True


def load_settings():
    settings = copy.deepcopy(DEFAULTS)
    try:
        with open(SETTINGS_FILE) as fp:
            settings.update(json.load(fp))
    except FileNotFoundError:
        pass
    return settings


def save_settings(settings):
    data = {k: v for k, v in settings.items() if k in DEFAULTS}
    write_file(SETTINGS_FILE, json.dumps(data, indent=2, sort_keys=True) + "\n", 0o644)


def configure_payload(settings):
    """configure-module input that recreates these settings (restore, clone)"""
    return {k: v for k, v in settings.items() if k in DEFAULTS}


def normalize_domain(value):
    value = str(value or "").strip().strip(".").lower()
    return value if DOMAIN_RE.match(value) and len(value) <= 253 else None


def valid_network(value):
    try:
        ipaddress.ip_network(str(value), strict=False)
        return True
    except ValueError:
        return False


# -- secrets -----------------------------------------------------------------

def read_api_key():
    try:
        with open(API_KEY_FILE) as fp:
            return fp.read().strip()
    except FileNotFoundError:
        return ""


def ensure_api_key(regenerate=False):
    """The API key, created once (or replaced with regenerate)"""
    key = read_api_key()
    if not key or regenerate:
        key = secrets.token_urlsafe(32)
        os.makedirs(SECRETS_DIR, mode=0o700, exist_ok=True)
        write_file(API_KEY_FILE, key, 0o600)
    return key


# -- domains -----------------------------------------------------------------

def load_synced():
    try:
        with open(SYNC_FILE) as fp:
            data = json.load(fp)
        return {k: sorted(set(v)) for k, v in data.items() if isinstance(v, list)}
    except (FileNotFoundError, ValueError):
        return {}


def save_synced(synced):
    write_file(SYNC_FILE, json.dumps(synced, indent=1, sort_keys=True) + "\n", 0o644)


def monitored_domains(settings, synced=None):
    """Manual domains plus the domains of the enabled sources"""
    synced = load_synced() if synced is None else synced
    domains = {d for d in (normalize_domain(x) for x in settings["domains"]) if d}
    for source in settings["sync_sources"]:
        domains |= {d for d in (normalize_domain(x) for x in synced.get(source, [])) if d}
    return sorted(domains)


def domain_sources(settings, synced=None):
    """{domain: [sources]} where a source is "manual" or a module id"""
    synced = load_synced() if synced is None else synced
    sources = {}
    for d in settings["domains"]:
        name = normalize_domain(d)
        if name:
            sources.setdefault(name, []).append("manual")
    for source in settings["sync_sources"]:
        for d in synced.get(source, []):
            name = normalize_domain(d)
            if name:
                sources.setdefault(name, []).append(source)
    return sources


def extract_domains(module_id, output):
    """Domains in the output of the reader actions of another module:
    kumomta list-domains / list-inbound-rules, parsedmarc get-configuration,
    mail list-domains. Unknown shapes give nothing."""
    found = set()

    def add(value):
        name = normalize_domain(value)
        if name:
            found.add(name)

    if isinstance(output, list):
        items = output
    elif isinstance(output, dict):
        items = output.get("domains") or output.get("rules") or []
        for tenant in output.get("tenants") or []:
            for d in tenant.get("domains") or []:
                add(d)
    else:
        items = []
    for item in items:
        if isinstance(item, str):
            add(item)
        elif isinstance(item, dict):
            add(item.get("domain") or item.get("name") or "")
    return sorted(found)


SOURCE_ACTIONS = {
    "kumomta": ["list-domains", "list-inbound-rules"],
    "parsedmarc": ["get-configuration"],
    "mail": ["list-domains"],
    # Mail domains of the mail modules (their list-domains action, pypkg/maildns.py)
    "mailcow": ["list-domains"],
    "carbonio": ["list-domains"],
    "postal": ["list-domains"],
}


def fetch_source(module_id, runner=None):
    """Domains of an installed module, through its reader actions.
    Raises RuntimeError when none of them answered."""
    runner = runner or (lambda **kw: agent.tasks.run(**kw))
    kind = re.sub(r"[0-9]+$", "", module_id)
    domains, answered = set(), False
    for action in SOURCE_ACTIONS.get(kind, []):
        response = runner(agent_id=f"module/{module_id}", action=action, data={},
                          extra={"isNotificationHidden": True})
        if response.get("exit_code") == 0:
            answered = True
            domains |= set(extract_domains(module_id, response.get("output")))
    if not answered:
        raise RuntimeError(f"{module_id} did not answer")
    return sorted(domains)


def list_sources(rdb):
    """Installed modules that can give domains"""
    nodes = rdb.hgetall("cluster/module_node") or {}
    found = []
    for module_id, node in sorted(nodes.items()):
        if SOURCE_RE.match(module_id) and re.sub(r"[0-9]+$", "", module_id) in SOURCE_ACTIONS:
            found.append({"module_id": module_id, "node": str(node),
                          "kind": re.sub(r"[0-9]+$", "", module_id),
                          "ui_name": rdb.get(f"module/{module_id}/ui_name") or ""})
    return found


def dns_host(domain, rdb=None, runner=None):
    """Whether ns8-dnshelper manages the zone of a domain, and which modules
    wrote the mail records it may read there (role dnsreader; dnshelper
    shows a module only the zones and records an access rule gives it).
    {"dnshelper": "", ...} when there is no dnshelper."""
    if runner is None or rdb is None:
        import agent
        import agent.tasks
        runner = runner or agent.tasks.run
        rdb = rdb or agent.redis_connect(use_replica=True)
    module_id = rdb.get("cluster/default_instance/dnshelper") or ""
    out = {"dnshelper": module_id, "managed": False, "zone": "", "allowed": False, "owners": []}
    if not module_id:
        return out
    result = runner(agent_id=f"module/{module_id}", action="has-zone", data={"name": domain},
                    extra={"isNotificationHidden": True})
    info = result.get("output") if result.get("exit_code") == 0 else None
    if not isinstance(info, dict):
        return out
    out.update(managed=bool(info.get("managed")), zone=info.get("zone") or "", allowed=bool(info.get("allowed")))
    if out["managed"] and out["allowed"]:
        result = runner(agent_id=f"module/{module_id}", action="list-owners", data={"zone": out["zone"]},
                        extra={"isNotificationHidden": True})
        owners = (result.get("output") or {}).get("owners") if result.get("exit_code") == 0 else None
        for item in owners or []:
            name = item.get("name") or "@"
            # The records of this domain: its apex, _dmarc, *._domainkey, _smtp._tls...
            full = out["zone"] if name == "@" else f"{name}.{out['zone']}"
            if (full == domain or full.endswith("." + domain)) and not item.get("removed"):
                out["owners"].append({"name": full, "type": item.get("type", ""),
                                      "callers": item.get("callers") or []})
    return out


def apply_event(event, source):
    """A domains event of another module: replace the domains of that
    source. Returns True if they changed. The source counts only when it is
    in sync_sources (the opt-in), checked by monitored_domains()."""
    if not source or not SOURCE_RE.match(source):
        return False
    domains = sorted({d for d in (normalize_domain(i.get("domain") if isinstance(i, dict) else i)
                                  for i in event.get("domains") or []) if d})
    synced = load_synced()
    if synced.get(source) == domains:
        return False
    synced[source] = domains
    save_synced(synced)
    return True


# -- rendering ---------------------------------------------------------------

def ports():
    values = [p for p in os.environ.get("TCP_PORTS", "").split(",") if p]
    if not values and os.environ.get("TCP_PORT"):
        values = [os.environ["TCP_PORT"]]
    return {"api": values[0] if values else "", "web": values[1] if len(values) > 1 else ""}


def render(settings):
    """Write app.env, the secrets env file and data/domains.json. Returns
    True if the containers must be restarted (environment changed)."""
    key = ensure_api_key()
    env = {
        "DATA_DIR": "/data",
        "PUBLIC_CHECKS": str(bool(settings["public_checks"])).lower(),
        "PUBLIC_RATE": str(int(settings["public_rate"])),
        "SMTP_TLS_CHECKS": str(bool(settings["smtp_tls_checks"])).lower(),
        "NAMESERVERS": ",".join(settings["nameservers"]),
        "DNS_TIMEOUT": str(float(settings["dns_timeout"])),
        "BIMI_SELECTOR": settings["bimi_selector"],
        "CACHE_MAX_AGE": str(int(settings["cache_max_age"])),
        "CHECK_INTERVAL_HOURS": str(int(settings["check_interval_hours"])),
        "RETENTION_DAYS": str(int(settings["retention_days"])),
        # The upstream frontend
        "SITE_NAME": settings["site_name"],
        "SITE_OWNER": settings["site_owner"] or settings["site_name"],
        "SITE_OWNER_URL": settings["site_owner_url"] or (f"https://{settings['host']}/" if settings["host"] else "/"),
        "BACKEND_URL": "http://127.0.0.1:8080",
        "CHECK_SMTP_TLS": str(bool(settings["smtp_tls_checks"])).lower(),
    }
    content = "".join(f"{k}={v}\n" for k, v in env.items())
    changed = write_file(APP_ENV, content, 0o644)
    os.makedirs(SECRETS_DIR, mode=0o700, exist_ok=True)
    changed |= write_file(SECRET_ENV, f"API_KEY={key}\nBACKEND_API_KEY={key}\n", 0o600)
    os.makedirs(DATA_DIR, exist_ok=True)
    write_file(DOMAINS_FILE, json.dumps({"domains": monitored_domains(settings)}, indent=1) + "\n", 0o644)
    return changed


def app_request(path, method="GET", timeout=120):
    """Call the API of the application container on the loopback"""
    port = ports()["api"]
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method,
                                     data=b"" if method != "GET" else None)
    request.add_header("Authorization", "Bearer " + read_api_key())
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read() or b"null")


# -- Traefik -----------------------------------------------------------------

ROUTE_SUFFIXES = ("", "-api")


def routes(settings):
    """{instance: route or None}: the web route (/) and the API route
    (/api), each with its allowlist; None deletes it"""
    module_id = os.environ["MODULE_ID"]
    p = ports()
    result = {module_id: None, f"{module_id}-api": None}
    if not settings["host"]:
        return result
    base = {"host": settings["host"], "http2https": bool(settings["http2https"]),
            "lets_encrypt": bool(settings["lets_encrypt"]), "strip_prefix": False}
    if settings["web_enabled"] and p["web"]:
        route = dict(base, instance=module_id, url=f"http://127.0.0.1:{p['web']}")
        # Always sent: set-route merges with the stored route, so an
        # omitted list would keep the previous allowlist
        route["ip_allowlist"] = list(settings["web_allowlist"] or [])
        result[module_id] = route
    if settings["api_enabled"] and p["api"]:
        route = dict(base, instance=f"{module_id}-api", url=f"http://127.0.0.1:{p['api']}", path="/api")
        # Always sent: set-route merges with the stored route, so an
        # omitted list would keep the previous allowlist
        route["ip_allowlist"] = list(settings["api_allowlist"] or [])
        result[f"{module_id}-api"] = route
    return result


def apply_routes(settings):
    traefik_id = None
    for instance, route in routes(settings).items():
        if route:
            agent.set_route(route)
        else:
            traefik_id = traefik_id or agent.resolve_agent_id("traefik@node")
            if traefik_id:
                agent.tasks.run(agent_id=traefik_id, action="delete-route", data={"instance": instance},
                                extra={"isNotificationHidden": True})


# -- cluster metrics (ns8-metrics) -------------------------------------------

RULES_FIELD = "checkdmarc"
DASHBOARD_FIELD = "checkdmarc"
CHECKS = ("spf", "dmarc", "dnssec", "mx", "mta_sts", "smtp_tls_reporting", "bimi", "ns")
STATUS_VALUE = {"ok": 0, "warning": 1, "missing": 2, "error": 3}
DMARC_POLICY_VALUE = {"none": 0, "quarantine": 1, "reject": 2}
MTA_STS_MODE_VALUE = {"none": 0, "testing": 1, "enforce": 2}


def _label(value):
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def export_metrics(settings, latest, now):
    """Prometheus text of the latest results of the monitored domains"""
    families = {
        "checkdmarc_up": ("gauge", "1 when the results could be read"),
        "checkdmarc_collect_timestamp_seconds": ("gauge", "Unix time of the collection"),
        "checkdmarc_monitored_domains": ("gauge", "Domains monitored by this instance"),
        "checkdmarc_domain_score": ("gauge", "0-100 score of the latest check of the domain"),
        "checkdmarc_domain_status": ("gauge", "Overall status: 0 ok, 1 warning, 3 error"),
        "checkdmarc_check_status": ("gauge", "Status of one check: 0 ok, 1 warning, 2 missing, 3 error"),
        "checkdmarc_spf_dns_lookups": ("gauge", "DNS lookups needed by the SPF record (limit 10)"),
        "checkdmarc_spf_void_dns_lookups": ("gauge", "Void DNS lookups of the SPF record (limit 2)"),
        "checkdmarc_dmarc_policy": ("gauge", "DMARC p= policy: 0 none, 1 quarantine, 2 reject"),
        "checkdmarc_mta_sts_mode": ("gauge", "MTA-STS mode: 0 none, 1 testing, 2 enforce"),
        "checkdmarc_mx_starttls": ("gauge", "1 if every MX host offers STARTTLS (only with smtp_tls_checks)"),
        "checkdmarc_domain_last_check_timestamp_seconds": ("gauge", "Unix time of the latest check"),
    }
    samples = {name: [] for name in families}
    samples["checkdmarc_up"].append(({}, 1))
    samples["checkdmarc_collect_timestamp_seconds"].append(({}, int(now)))
    domains = monitored_domains(settings)
    samples["checkdmarc_monitored_domains"].append(({}, len(domains)))
    import datetime
    for domain in domains:
        view = latest.get(domain)
        if not view:
            continue
        summary = view["summary"]
        labels = {"domain": domain}
        samples["checkdmarc_domain_score"].append((labels, view["score"]))
        samples["checkdmarc_domain_status"].append((labels, STATUS_VALUE.get(view["status"], 3)))
        ts = datetime.datetime.strptime(view["checked_at"], "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=datetime.timezone.utc).timestamp()
        samples["checkdmarc_domain_last_check_timestamp_seconds"].append((labels, int(ts)))
        checks = summary.get("checks", {})
        for name in CHECKS:
            if name in checks:
                samples["checkdmarc_check_status"].append(
                    (dict(labels, check=name), STATUS_VALUE.get(checks[name]["status"], 3)))
        spf = checks.get("spf", {})
        if isinstance(spf.get("dns_lookups"), int):
            samples["checkdmarc_spf_dns_lookups"].append((labels, spf["dns_lookups"]))
        if isinstance(spf.get("void_dns_lookups"), int):
            samples["checkdmarc_spf_void_dns_lookups"].append((labels, spf["void_dns_lookups"]))
        policy = checks.get("dmarc", {}).get("policy")
        if policy in DMARC_POLICY_VALUE:
            samples["checkdmarc_dmarc_policy"].append((labels, DMARC_POLICY_VALUE[policy]))
        mode = checks.get("mta_sts", {}).get("mode")
        samples["checkdmarc_mta_sts_mode"].append((labels, MTA_STS_MODE_VALUE.get(mode or "none", 0)))
        starttls = checks.get("mx", {}).get("starttls")
        if starttls is not None:
            samples["checkdmarc_mx_starttls"].append((labels, int(bool(starttls))))
    lines = []
    for name, (kind, help_text) in families.items():
        if not samples[name]:
            continue
        lines.append(f"# HELP {name} {help_text}")
        lines.append(f"# TYPE {name} {kind}")
        for labels, value in samples[name]:
            text = ",".join(f'{k}="{_label(v)}"' for k, v in labels.items())
            lines.append(f"{name}{{{text}}} {value}" if text else f"{name} {value}")
    return "\n".join(lines) + "\n"


def _rule(alert, expr, duration, severity, summary, description):
    return {"alert": alert, "expr": expr, "for": duration, "labels": {"severity": severity},
            "annotations": {"summary_en": summary, "description_en": description}}


def alert_rules():
    """Rule file for module/<id>/metrics_alert_rules (YAML is a JSON superset)"""
    rules = [
        _rule("CheckdmarcDomainError", "checkdmarc_domain_status == 3", "1h", "critical",
              "Email DNS records of {{ $labels.domain }} are broken",
              "The latest checkdmarc check of {{ $labels.domain }} found a missing or invalid SPF or DMARC "
              "record, or the domain does not exist."),
        _rule("CheckdmarcSpfTooManyLookups", "checkdmarc_spf_dns_lookups > 10", "1h", "critical",
              "SPF of {{ $labels.domain }} exceeds 10 DNS lookups",
              "Receivers treat the SPF record of {{ $labels.domain }} as a permanent error (permerror): "
              "{{ $value }} lookups."),
        _rule("CheckdmarcDmarcNotEnforced", "checkdmarc_dmarc_policy == 0", "7d", "info",
              "DMARC of {{ $labels.domain }} is p=none",
              "The DMARC policy of {{ $labels.domain }} only monitors: move to quarantine or reject once "
              "the reports show aligned mail."),
        _rule("CheckdmarcMxNoStarttls", "checkdmarc_mx_starttls == 0", "1h", "warning",
              "An MX host of {{ $labels.domain }} has no STARTTLS",
              "Mail to {{ $labels.domain }} can travel unencrypted."),
        _rule("CheckdmarcScoreLow", "checkdmarc_domain_score < 60", "6h", "warning",
              "Email security score of {{ $labels.domain }} below 60",
              "Score {{ $value }}: see the domain on the checkdmarc page of the module."),
        _rule("CheckdmarcCheckStale", "time() - checkdmarc_domain_last_check_timestamp_seconds > 86400",
              "1h", "warning", "{{ $labels.domain }} was not checked for a day",
              "The scheduler of the checkdmarc module did not check {{ $labels.domain }} for 24 hours."),
        _rule("CheckdmarcMetricsStale", "time() - checkdmarc_collect_timestamp_seconds > 1800", "5m", "warning",
              "checkdmarc metrics are not updated",
              "export-metrics of the module fails or times out (refresh-module-metrics in the node log)."),
    ]
    return json.dumps({"groups": [{"name": "checkdmarc", "rules": rules}]}, indent=1)


def dashboard(module_id):
    uid = "checkdmarc-" + hashlib.sha256(module_id.encode()).hexdigest()[:10]
    ds = {"type": "prometheus", "uid": "prometheus"}

    def panel(pid, title, expr, kind="table", grid=(0, 0, 12, 8), legend="{{domain}}"):
        return {"id": pid, "type": kind, "title": title, "datasource": ds,
                "gridPos": {"x": grid[0], "y": grid[1], "w": grid[2], "h": grid[3]},
                "targets": [{"refId": "A", "datasource": ds, "expr": expr, "legendFormat": legend,
                             "instant": kind == "table", "format": "table" if kind == "table" else "time_series"}]}

    sel = f'module_id="{module_id}"'
    return {
        "uid": uid, "title": f"checkdmarc ({module_id})", "tags": ["checkdmarc", "email", "dmarc"],
        "schemaVersion": 39, "time": {"from": "now-30d", "to": "now"}, "refresh": "1h",
        "panels": [
            panel(1, "Score by domain", f"checkdmarc_domain_score{{{sel}}}", "table", (0, 0, 12, 10)),
            panel(2, "Problems (status 3 = error, 2 = missing)", f"checkdmarc_check_status{{{sel}}} >= 2",
                  "table", (12, 0, 12, 10)),
            panel(3, "Score over time", f"checkdmarc_domain_score{{{sel}}}", "timeseries", (0, 10, 24, 8)),
            panel(4, "SPF DNS lookups", f"checkdmarc_spf_dns_lookups{{{sel}}}", "timeseries", (0, 18, 12, 8)),
            panel(5, "DMARC policy (0 none, 1 quarantine, 2 reject)", f"checkdmarc_dmarc_policy{{{sel}}}",
                  "table", (12, 18, 12, 8)),
        ],
    }


def _publish(rdb, module_id, event):
    rdb.publish(f"module/{module_id}/event/{event}", json.dumps({"module_id": module_id}))


def publish_metrics(rdb, module_id, enabled):
    rules_key = f"module/{module_id}/metrics_alert_rules"
    dash_key = f"module/{module_id}/metrics_dashboards"
    if enabled:
        rules = alert_rules()
        dash = json.dumps(dashboard(module_id), separators=(",", ":"))
        rules_changed = rdb.hget(rules_key, RULES_FIELD) != rules
        dash_changed = rdb.hget(dash_key, DASHBOARD_FIELD) != dash
        if rules_changed:
            rdb.hset(rules_key, RULES_FIELD, rules)
        if dash_changed:
            rdb.hset(dash_key, DASHBOARD_FIELD, dash)
    else:
        rules_changed = bool(rdb.hdel(rules_key, RULES_FIELD))
        dash_changed = bool(rdb.hdel(dash_key, DASHBOARD_FIELD))
    if rules_changed:
        _publish(rdb, module_id, "metrics-alert-rules-changed")
    if dash_changed:
        _publish(rdb, module_id, "metrics-dashboard-changed")
    return rules_changed, dash_changed


def cluster_metrics(rdb):
    module_id = rdb.get("cluster/default_instance/metrics") or ""
    info = {"installed": bool(module_id), "module_id": module_id, "grafana_path": ""}
    if module_id:
        info["grafana_path"] = (rdb.hget(f"module/{module_id}/settings", "grafana_path") or "").strip("/")
    return info
