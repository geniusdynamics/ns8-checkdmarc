#
# Copyright (C) 2026 Genius Dynamics
# SPDX-License-Identifier: GPL-3.0-or-later
#

"""HTTP API and scheduler of the checkdmarc module (port 8080 in the pod).

Endpoints (docs/api.md of the module):

  GET  /api/v1/health                       no authentication
  GET  /api/v1/check/<domain>               on-demand check (key, unless PUBLIC_CHECKS)
         ?smtp_tls=true   test STARTTLS of the MX hosts (key and SMTP_TLS_CHECKS)
         ?refresh=true    skip the cache
         ?format=summary  only the summary
  GET  /api/v1/domains                      monitored domains, latest summaries (key)
  GET  /api/v1/domains/<domain>             latest full result (key)
  GET  /api/v1/domains/<domain>/history     past checks (key)
  POST /api/v1/scan                         check every monitored domain now (key)
  POST /api/v1/domains/<domain>/check       check one monitored domain now (key)

  GET  /domain/<domain>                     the API of checkdmarc-web-backend, for the
                                            bundled frontend (pod-internal; not routed)

The key goes in "Authorization: Bearer <key>", "X-API-Key: <key>" or the
api_key query parameter (the frontend's way).
"""

import datetime
import hmac
import json
import logging
import os
import signal
import sys
import threading
import time

from flask import Flask, Response, jsonify, request

from . import store
from .summary import summarize

log = logging.getLogger("checkdmarc_app")


def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def env_int(name, default):
    try:
        return int(os.environ.get(name) or default)
    except ValueError:
        return default


class Config:
    def __init__(self, environ=None):
        env = environ if environ is not None else os.environ
        get = env.get
        self.data_dir = get("DATA_DIR", "/data")
        self.api_key = (get("API_KEY") or "").strip()
        self.public_checks = (get("PUBLIC_CHECKS", "true").lower() in ("1", "true", "yes", "on"))
        self.smtp_tls_checks = (get("SMTP_TLS_CHECKS", "false").lower() in ("1", "true", "yes", "on"))
        self.nameservers = [n.strip() for n in (get("NAMESERVERS") or "").split(",") if n.strip()] or None
        self.dns_timeout = float(get("DNS_TIMEOUT") or 2.0)
        self.cache_max_age = int(get("CACHE_MAX_AGE") or 1800)
        self.cache_max_len = int(get("CACHE_MAX_LEN") or 1000)
        self.check_interval = int(get("CHECK_INTERVAL_HOURS") or 6) * 3600
        self.retention_days = int(get("RETENTION_DAYS") or 90)
        self.bimi_selector = get("BIMI_SELECTOR") or "default"
        self.public_rate = int(get("PUBLIC_RATE") or 30)


def normalize_domain(value):
    value = (value or "").strip().strip(".").lower()
    for ch in ("​", "‌", "‍", "﻿"):
        value = value.replace(ch, "")
    if not value or "." not in value or len(value) > 253 or any(c in value for c in "/\\ @:?#"):
        return None
    return value


def monitored_domains(config):
    try:
        with open(os.path.join(config.data_dir, "domains.json")) as fp:
            data = json.load(fp)
        return sorted({d for d in (normalize_domain(x) for x in data.get("domains", [])) if d})
    except (FileNotFoundError, ValueError):
        return []


class Checker:
    """Runs checkdmarc with the configured resolver settings, with a short
    cache and one check at a time per domain"""

    def __init__(self, config, check_function=None):
        self.config = config
        self._check = check_function
        self._cache = {}
        self._lock = threading.Lock()
        self._domain_locks = {}

    def _checkdmarc(self, domain, tls):
        if self._check is not None:
            return self._check(domain, tls)
        import checkdmarc
        return checkdmarc.check_domains([domain], nameservers=self.config.nameservers,
                                        timeout=self.config.dns_timeout, check_mx_tls=tls,
                                        bimi_selector=self.config.bimi_selector)

    def check(self, domain, tls=False, refresh=False):
        """(result, summary, cached)"""
        key = (domain, bool(tls))
        now = time.time()
        with self._lock:
            hit = self._cache.get(key)
            if hit and not refresh and now - hit[0] < self.config.cache_max_age:
                return hit[1], hit[2], True
            lock = self._domain_locks.setdefault(domain, threading.Lock())
        with lock:
            with self._lock:
                hit = self._cache.get(key)
                if hit and not refresh and time.time() - hit[0] < self.config.cache_max_age:
                    return hit[1], hit[2], True
            result = self._checkdmarc(domain, tls)
            if isinstance(result, list):
                if not result:
                    raise ValueError("not a domain")
                result = result[0]
            result = json.loads(json.dumps(result, default=str))
            summary = summarize(result, tls_tested=tls)
            with self._lock:
                if len(self._cache) >= self.config.cache_max_len:
                    oldest = min(self._cache, key=lambda k: self._cache[k][0])
                    self._cache.pop(oldest, None)
                self._cache[key] = (time.time(), result, summary)
            return result, summary, False


class Scheduler(threading.Thread):
    """Checks the monitored domains every CHECK_INTERVAL_HOURS, and on
    demand; purges old results daily"""

    def __init__(self, config, checker, interval=60):
        super().__init__(daemon=True)
        self.config = config
        self.checker = checker
        self.interval = interval
        self.wake = threading.Event()
        self.force = set()
        self.force_all = False
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.last_purge = 0

    def request(self, domain=None):
        with self.lock:
            if domain:
                self.force.add(domain)
            else:
                self.force_all = True
        self.wake.set()

    def due(self, now=None):
        now = time.time() if now is None else now
        domains = monitored_domains(self.config)
        with self.lock:
            forced, force_all = set(self.force), self.force_all
            self.force.clear()
            self.force_all = False
        latest = store.latest(self.config.data_dir, domains)
        result = []
        for domain in domains:
            last = latest.get(domain)
            last_ts = 0
            if last:
                last_ts = datetime.datetime.strptime(last["checked_at"], "%Y-%m-%dT%H:%M:%SZ").replace(
                    tzinfo=datetime.timezone.utc).timestamp()
            interval_due = self.config.check_interval > 0 and now - last_ts >= self.config.check_interval
            if force_all or domain in forced or interval_due or not last:
                result.append((domain, "manual" if (force_all or domain in forced) else "scheduled"))
        return result, domains

    def run_once(self, now=None):
        due, domains = self.due(now)
        for domain, trigger in due:
            if self.stop_event.is_set():
                break
            try:
                result, summary, _ = self.checker.check(domain, tls=self.config.smtp_tls_checks, refresh=True)
                store.save(self.config.data_dir, domain, result, summary, trigger=trigger,
                           tls_tested=self.config.smtp_tls_checks)
            except Exception as ex:
                log.warning("check of %s failed: %r", domain, ex)
        if time.time() - self.last_purge > 86400:
            store.purge(self.config.data_dir, self.config.retention_days, keep_domains=set(domains))
            self.last_purge = time.time()
        return [d for d, _ in due]

    def run(self):
        while not self.stop_event.is_set():
            try:
                self.run_once()
            except Exception as ex:
                log.warning("scheduler: %r", ex)
            self.wake.wait(self.interval)
            self.wake.clear()


def create_app(config=None, checker=None, scheduler=None):
    config = config or Config()
    checker = checker or Checker(config)
    app = Flask(__name__)
    app.config["checker"] = checker
    app.config["scheduler"] = scheduler
    buckets = {}
    buckets_lock = threading.Lock()

    def provided_key():
        header = request.headers.get("Authorization", "")
        if header.lower().startswith("bearer "):
            return header[7:].strip()
        return (request.headers.get("X-API-Key") or request.args.get("api_key") or "").strip()

    def authorized():
        key = provided_key()
        return bool(config.api_key and key and hmac.compare_digest(key, config.api_key))

    def client():
        return (request.headers.get("X-Forwarded-For") or request.remote_addr or "").split(",")[0].strip()

    def rate_ok():
        now = time.monotonic()
        with buckets_lock:
            events = [t for t in buckets.get(client(), []) if now - t < 60]
            if len(events) >= config.public_rate:
                buckets[client()] = events
                return False
            events.append(now)
            buckets[client()] = events
            return True

    def error(code, name, detail=""):
        return jsonify({"error": name, "detail": detail}), code

    @app.after_request
    def headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/api/v1/health")
    def health():
        import importlib.metadata
        try:
            version = importlib.metadata.version("checkdmarc")
        except importlib.metadata.PackageNotFoundError:
            version = ""
        return jsonify({"status": "ok", "checkdmarc_version": version,
                        "monitored_domains": len(monitored_domains(config)),
                        "public_checks": config.public_checks, "smtp_tls_checks": config.smtp_tls_checks})

    @app.get("/api/v1/check/<domain>")
    def check(domain):
        name = normalize_domain(domain)
        if not name:
            return error(400, "invalid_domain", domain)
        auth = authorized()
        if not auth:
            if not config.public_checks:
                return error(401, "unauthorized", "an API key is required")
            if not rate_ok():
                return error(429, "rate_limited", f"more than {config.public_rate} checks per minute")
        tls = request.args.get("smtp_tls", "").lower() in ("1", "true", "yes")
        if tls and not (auth and config.smtp_tls_checks):
            return error(403, "smtp_tls_not_allowed",
                         "STARTTLS tests need an API key and smtp_tls_checks enabled")
        refresh = request.args.get("refresh", "").lower() in ("1", "true", "yes") and auth
        try:
            result, summary, cached = checker.check(name, tls=tls, refresh=refresh)
        except ValueError:
            return error(400, "invalid_domain", domain)
        if request.args.get("format") == "summary":
            return jsonify({"summary": summary, "cached": cached})
        return jsonify({"summary": summary, "result": result, "cached": cached})

    def need_key():
        if not authorized():
            return error(401, "unauthorized", "an API key is required")
        return None

    @app.get("/api/v1/domains")
    def domains():
        denied = need_key()
        if denied:
            return denied
        names = monitored_domains(config)
        latest = store.latest(config.data_dir, names)
        items = []
        for name in names:
            view = latest.get(name)
            items.append({"domain": name, "checked_at": view["checked_at"] if view else "",
                          "status": view["status"] if view else "pending",
                          "score": view["score"] if view else None,
                          "problems": view["summary"]["problems"] if view else []})
        return jsonify({"domains": items})

    @app.get("/api/v1/domains/<domain>")
    def domain_result(domain):
        denied = need_key()
        if denied:
            return denied
        name = normalize_domain(domain)
        view = store.get(config.data_dir, name) if name else None
        if not view:
            return error(404, "not_found", domain)
        return jsonify(view)

    @app.get("/api/v1/domains/<domain>/history")
    def domain_history(domain):
        denied = need_key()
        if denied:
            return denied
        name = normalize_domain(domain)
        if not name:
            return error(400, "invalid_domain", domain)
        return jsonify({"domain": name, "history": store.history(config.data_dir, name,
                                                                 request.args.get("limit") or 50)})

    @app.post("/api/v1/scan")
    def scan():
        denied = need_key()
        if denied:
            return denied
        if scheduler is None:
            return error(503, "scheduler_unavailable")
        scheduler.request()
        return jsonify({"scheduled": monitored_domains(config)}), 202

    @app.post("/api/v1/domains/<domain>/check")
    def check_monitored(domain):
        denied = need_key()
        if denied:
            return denied
        name = normalize_domain(domain)
        if not name or name not in monitored_domains(config):
            return error(404, "not_monitored", domain)
        result, summary, _ = checker.check(name, tls=config.smtp_tls_checks, refresh=True)
        store.save(config.data_dir, name, result, summary, trigger="manual", tls_tested=config.smtp_tls_checks)
        return jsonify({"domain": name, "summary": summary})

    # -- checkdmarc-web-backend compatibility, for the bundled frontend ------

    @app.get("/domain/<domain>")
    def legacy_domain(domain):
        name = normalize_domain(domain)
        if not name:
            return "Invalid domain", 400
        key_ok = authorized()
        if not key_ok and not config.public_checks:
            return "An api_key parameter must be provided.", 401
        tls = bool(request.args.get("check_smtp_tls")) and config.smtp_tls_checks
        if tls and not key_ok:
            return "An api_key parameter must be provided if check_smtp_tls is true.", 401
        try:
            result, _summary, _cached = checker.check(name, tls=tls)
        except ValueError:
            return "Invalid domain", 400
        result = dict(result)
        import importlib.metadata
        try:
            result["checkdmarc_version"] = importlib.metadata.version("checkdmarc")
        except importlib.metadata.PackageNotFoundError:
            result["checkdmarc_version"] = ""
        now = datetime.datetime.now(datetime.timezone.utc)
        expires = now + datetime.timedelta(seconds=config.cache_max_age)
        result.update({"timestamp": now.strftime("%Y-%m-%d %H:%M UTC"), "timestamp_epoch": now.timestamp(),
                       "cache_expires": expires.strftime("%Y-%m-%d %H:%M UTC"),
                       "cache_expires_epoch": expires.timestamp()})
        status = 200
        soa = result.get("soa") or {}
        if isinstance(soa, dict) and "does not exist" in str(soa.get("error", "")):
            status = 404
        return Response(json.dumps(result, indent=2), status=status, mimetype="application/json")

    return app


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    config = Config()
    if not config.api_key:
        log.warning("API_KEY is empty: only the public checks and the health endpoint work")
    checker = Checker(config)
    scheduler = Scheduler(config, checker)
    scheduler.start()
    app = create_app(config, checker, scheduler)
    # As PID 1 of its container the process gets no default SIGTERM action
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    from waitress import serve
    serve(app, host="0.0.0.0", port=int(os.environ.get("PORT") or 8080), threads=8, ident="checkdmarc")
