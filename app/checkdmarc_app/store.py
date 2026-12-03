#
# Copyright (C) 2026 Genius Dynamics
# SPDX-License-Identifier: GPL-3.0-or-later
#

"""Results of the checks: SQLite at <data dir>/results.db, written by the
application, read by the NS8 actions and the metrics export (the data
directory is state/data on the host). Standard library only, so the module
code on the host can import it too.
"""

import contextlib
import datetime
import json
import os
import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    checked_ts INTEGER NOT NULL,
    checked_at TEXT NOT NULL,
    trigger TEXT NOT NULL DEFAULT 'scheduled',
    tls_tested INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    score INTEGER NOT NULL,
    summary TEXT NOT NULL,
    result TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS results_domain ON results (domain, checked_ts);
"""


def utc(ts):
    return datetime.datetime.fromtimestamp(int(ts), datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextlib.contextmanager
def connect(data_dir):
    os.makedirs(data_dir, exist_ok=True)
    path = os.path.join(data_dir, "results.db")
    conn = sqlite3.connect(path, timeout=30, isolation_level=None)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=30000")
        conn.executescript(SCHEMA)
        yield conn
    finally:
        conn.close()


def save(data_dir, domain, result, summary, trigger="scheduled", tls_tested=False, now=None):
    now = time.time() if now is None else now
    with connect(data_dir) as conn:
        cur = conn.execute(
            "INSERT INTO results (domain, checked_ts, checked_at, trigger, tls_tested, status, score, summary, result)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (domain, int(now), utc(now), trigger, int(bool(tls_tested)), summary["status"], int(summary["score"]),
             json.dumps(summary), json.dumps(result, default=str)))
        return cur.lastrowid


def _view(row, full=False):
    view = {"domain": row["domain"], "checked_at": row["checked_at"], "trigger": row["trigger"],
            "tls_tested": bool(row["tls_tested"]), "status": row["status"], "score": row["score"],
            "summary": json.loads(row["summary"])}
    if full:
        view["result"] = json.loads(row["result"])
    return view


def latest(data_dir, domains=None):
    """{domain: latest view} for every domain (or the given ones)"""
    with connect(data_dir) as conn:
        rows = conn.execute(
            "SELECT r.* FROM results r JOIN (SELECT domain, MAX(id) AS id FROM results GROUP BY domain) l"
            " ON r.id = l.id").fetchall()
    views = {row["domain"]: _view(row) for row in rows}
    if domains is not None:
        views = {d: v for d, v in views.items() if d in set(domains)}
    return views


def get(data_dir, domain):
    """Latest full result of a domain, or None"""
    with connect(data_dir) as conn:
        row = conn.execute("SELECT * FROM results WHERE domain = ? ORDER BY id DESC LIMIT 1",
                           (domain,)).fetchone()
    return _view(row, full=True) if row else None


def history(data_dir, domain, limit=50):
    limit = max(1, min(int(limit or 50), 1000))
    with connect(data_dir) as conn:
        rows = conn.execute("SELECT * FROM results WHERE domain = ? ORDER BY id DESC LIMIT ?",
                            (domain, limit)).fetchall()
    return [{k: v for k, v in _view(r).items() if k != "summary"} | {"problems": json.loads(r["summary"])["problems"]}
            for r in rows]


def purge(data_dir, retention_days, keep_domains=None, now=None):
    """Delete results older than the retention, and every result of the
    domains no longer monitored (keep_domains: monitored list; None keeps
    all). The latest result of a monitored domain is always kept."""
    now = time.time() if now is None else now
    limit = int(now - max(1, int(retention_days)) * 86400)
    with connect(data_dir) as conn:
        keep = {r["id"] for r in conn.execute("SELECT MAX(id) AS id FROM results GROUP BY domain")}
        removed = 0
        for row in conn.execute("SELECT id, domain, checked_ts FROM results").fetchall():
            gone = keep_domains is not None and row["domain"] not in keep_domains
            old = row["checked_ts"] < limit and row["id"] not in keep
            if gone or old:
                conn.execute("DELETE FROM results WHERE id = ?", (row["id"],))
                removed += 1
    return removed
