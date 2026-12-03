#
# Copyright (C) 2026 Genius Dynamics
# SPDX-License-Identifier: GPL-3.0-or-later
#

"""Summary of a checkdmarc result: one status per check, the key values
(SPF lookups, DMARC policy, MTA-STS mode...), the problems found and a
0-100 score. Stored next to each full result, read by the NS8 actions, the
metrics export and the UI. Pure functions: no I/O, no checkdmarc import, so
the module code on the host can use the same logic in its tests.
"""

# Checks and their weight in the score (sum: 100). A check missing from the
# result (no BIMI selector, MX TLS not tested) counts as passed.
WEIGHTS = {
    "spf": 25,
    "dmarc": 30,
    "dnssec": 5,
    "mx": 10,
    "mta_sts": 10,
    "smtp_tls_reporting": 10,
    "bimi": 5,
    "ns": 5,
}

STATUS_OK = "ok"
STATUS_WARNING = "warning"
STATUS_ERROR = "error"
STATUS_MISSING = "missing"
STATUSES = (STATUS_OK, STATUS_WARNING, STATUS_ERROR, STATUS_MISSING)

SPF_LOOKUP_LIMIT = 10
SPF_VOID_LIMIT = 2
DMARC_POLICIES = ("none", "quarantine", "reject")


def _tag(section, name):
    """Value of a parsed tag of a DMARC/BIMI/TLS-RPT section, or None"""
    tags = (section or {}).get("tags") or {}
    entry = tags.get(name)
    if isinstance(entry, dict):
        return entry.get("value")
    return entry


def _warnings(section):
    value = (section or {}).get("warnings") or []
    return [str(w) for w in value] if isinstance(value, list) else [str(value)]


def _missing(error):
    error = (error or "").lower()
    return "does not exist" in error or "no " in error[:4]


def _section_status(section):
    """ok, warning, error or missing from the usual valid/error/warnings"""
    if not isinstance(section, dict):
        return STATUS_MISSING
    if section.get("error"):
        return STATUS_MISSING if _missing(section["error"]) else STATUS_ERROR
    if section.get("valid") is False:
        return STATUS_ERROR
    return STATUS_WARNING if _warnings(section) else STATUS_OK


def summarize_spf(spf):
    spf = spf or {}
    status = _section_status(spf)
    lookups = spf.get("dns_lookups")
    void = spf.get("void_dns_lookups")
    problems = []
    if isinstance(lookups, int) and lookups > SPF_LOOKUP_LIMIT:
        status = STATUS_ERROR
        problems.append(f"SPF needs {lookups} DNS lookups (limit {SPF_LOOKUP_LIMIT})")
    if isinstance(void, int) and void > SPF_VOID_LIMIT:
        status = STATUS_ERROR
        problems.append(f"SPF has {void} void DNS lookups (limit {SPF_VOID_LIMIT})")
    return {"status": status, "record": spf.get("record"), "dns_lookups": lookups,
            "void_dns_lookups": void, "error": spf.get("error"), "warnings": _warnings(spf),
            "problems": problems}


def summarize_dmarc(dmarc):
    dmarc = dmarc or {}
    status = _section_status(dmarc)
    policy = _tag(dmarc, "p")
    sp = _tag(dmarc, "sp")
    rua = _tag(dmarc, "rua") or []
    problems = []
    if status in (STATUS_OK, STATUS_WARNING) and policy == "none":
        status = STATUS_WARNING
        problems.append("DMARC policy is p=none: monitoring only, no enforcement")
    addresses = []
    for item in rua if isinstance(rua, list) else []:
        if isinstance(item, dict):
            addresses.append(f"{item.get('scheme', 'mailto')}:{item.get('address', '')}")
        else:
            addresses.append(str(item))
    return {"status": status, "record": dmarc.get("record"), "location": dmarc.get("location"),
            "policy": policy, "subdomain_policy": sp, "rua": addresses,
            "error": dmarc.get("error"), "warnings": _warnings(dmarc), "problems": problems}


def summarize_mx(mx, tls_tested):
    mx = mx or {}
    hosts = mx.get("hosts") or []
    status = STATUS_ERROR if mx.get("error") else (STATUS_WARNING if _warnings(mx) else STATUS_OK)
    if not hosts and not mx.get("error"):
        status = STATUS_WARNING
    problems = []
    starttls = None
    if tls_tested and hosts:
        values = [h.get("starttls") for h in hosts if isinstance(h, dict) and "starttls" in h]
        if values:
            starttls = all(bool(v) for v in values)
            if not starttls:
                status = STATUS_ERROR
                problems.append("an MX host does not offer STARTTLS")
    return {"status": status, "hosts": [h.get("hostname") for h in hosts if isinstance(h, dict)],
            "starttls": starttls, "error": mx.get("error"), "warnings": _warnings(mx),
            "problems": problems}


def summarize_mta_sts(mta_sts):
    mta_sts = mta_sts or {}
    status = _section_status(mta_sts)
    policy = mta_sts.get("policy") or {}
    mode = policy.get("mode") if isinstance(policy, dict) else None
    problems = []
    if status in (STATUS_OK, STATUS_WARNING) and mode == "testing":
        status = STATUS_WARNING
        problems.append("MTA-STS is in testing mode: not enforced")
    return {"status": status, "mode": mode, "id": mta_sts.get("id"),
            "error": mta_sts.get("error"), "warnings": _warnings(mta_sts), "problems": problems}


def summarize_tlsrpt(tlsrpt):
    tlsrpt = tlsrpt or {}
    rua = _tag(tlsrpt, "rua") or []
    return {"status": _section_status(tlsrpt), "rua": [str(r) for r in rua] if isinstance(rua, list) else [],
            "error": tlsrpt.get("error"), "warnings": _warnings(tlsrpt), "problems": []}


def summarize_bimi(bimi):
    if bimi is None:
        return None
    status = _section_status(bimi)
    return {"status": status, "selector": bimi.get("selector"), "logo": _tag(bimi, "l"),
            "certificate": _tag(bimi, "a"), "error": bimi.get("error"),
            "warnings": _warnings(bimi), "problems": []}


def summarize_ns(ns):
    ns = ns or {}
    status = STATUS_ERROR if ns.get("error") else (STATUS_WARNING if _warnings(ns) else STATUS_OK)
    return {"status": status, "hostnames": ns.get("hostnames") or [], "error": ns.get("error"),
            "warnings": _warnings(ns), "problems": []}


def score(checks):
    """0-100: each check gives its full weight when ok, half when it has
    warnings, nothing when missing or failed. Missing optional checks
    (BIMI) give half: publishing them is recommended, not required."""
    total = 0.0
    for name, weight in WEIGHTS.items():
        check = checks.get(name)
        if check is None:
            total += weight
            continue
        status = check["status"]
        if status == STATUS_OK:
            total += weight
        elif status == STATUS_WARNING:
            total += weight / 2
        elif status == STATUS_MISSING and name == "bimi":
            total += weight / 2
    return int(round(total))


def summarize(result, tls_tested=False):
    """Summary of one checkdmarc domain result (a dict)"""
    soa = result.get("soa") or {}
    exists = not (isinstance(soa, dict) and "does not exist" in str(soa.get("error", "")).lower())
    dnssec = result.get("dnssec")
    checks = {
        "spf": summarize_spf(result.get("spf")),
        "dmarc": summarize_dmarc(result.get("dmarc")),
        "dnssec": {"status": STATUS_OK if dnssec else STATUS_MISSING, "valid": bool(dnssec),
                   "error": None, "warnings": [], "problems": []},
        "mx": summarize_mx(result.get("mx"), tls_tested),
        "mta_sts": summarize_mta_sts(result.get("mta_sts")),
        "smtp_tls_reporting": summarize_tlsrpt(result.get("smtp_tls_reporting")),
        "ns": summarize_ns(result.get("ns")),
    }
    bimi = summarize_bimi(result.get("bimi"))
    if bimi is not None:
        checks["bimi"] = bimi
    problems = []
    for name, check in checks.items():
        problems.extend(check["problems"])
        if check["status"] == STATUS_ERROR and check.get("error"):
            problems.append(f"{name}: {check['error']}")
    core = [checks["spf"]["status"], checks["dmarc"]["status"]]
    if not exists or STATUS_ERROR in core or STATUS_MISSING in core:
        overall = STATUS_ERROR
    elif any(c["status"] in (STATUS_ERROR, STATUS_WARNING) for c in checks.values()):
        overall = STATUS_WARNING
    else:
        overall = STATUS_OK
    return {
        "domain": result.get("domain"),
        "base_domain": result.get("base_domain"),
        "exists": exists,
        "status": overall,
        "score": score(checks) if exists else 0,
        "checks": checks,
        "problems": problems,
        "warnings": sum(len(c["warnings"]) for c in checks.values()),
    }
