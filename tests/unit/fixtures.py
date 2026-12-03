#
# Copyright (C) 2026 Genius Dynamics
# SPDX-License-Identifier: GPL-3.0-or-later
#

"""checkdmarc results shaped like checkdmarc 6.0.4 output"""

import copy

GOOD = {
    "domain": "good.example",
    "base_domain": "good.example",
    "dnssec": True,
    "soa": {"record": "ns1.good.example. hostmaster.good.example. 1 7200 3600 1209600 3600", "values": {}},
    "ns": {"hostnames": ["ns1.good.example", "ns2.good.example"], "warnings": []},
    "mx": {"hosts": [{"preference": 10, "hostname": "mx.good.example", "addresses": ["192.0.2.25"],
                      "starttls": True, "tls": True}], "warnings": []},
    "mta_sts": {"id": "20260101", "policy": {"version": "STSv1", "mode": "enforce", "max_age": 604800,
                                              "mx": ["mx.good.example"]}, "valid": True, "warnings": []},
    "spf": {"record": "v=spf1 mx -all", "valid": True, "dns_lookups": 1, "void_dns_lookups": 0,
            "warnings": [], "parsed": {}},
    "dmarc": {"record": "v=DMARC1; p=reject; rua=mailto:dmarc@reports.example", "location": "good.example",
              "valid": True, "warnings": [],
              "tags": {"p": {"value": "reject"}, "sp": {"value": "reject"}, "adkim": {"value": "r"},
                       "aspf": {"value": "r"}, "fo": {"value": ["0"]},
                       "rua": {"value": [{"scheme": "mailto", "address": "dmarc@reports.example"}]}}},
    "smtp_tls_reporting": {"valid": True, "warnings": [],
                           "tags": {"rua": {"value": ["mailto:tls@reports.example"]}}},
    "bimi": {"record": None, "valid": False, "selector": "default",
             "error": "A BIMI record does not exist at the default selector.", "warnings": []},
}

BAD = {
    "domain": "bad.example",
    "base_domain": "bad.example",
    "dnssec": False,
    "soa": {"record": "x"},
    "ns": {"hostnames": ["ns.bad.example"], "warnings": []},
    "mx": {"hosts": [{"preference": 10, "hostname": "mx.bad.example", "starttls": False}], "warnings": []},
    "mta_sts": {"valid": False, "error": "An MTA-STS DNS record does not exist.", "warnings": []},
    "spf": {"record": "v=spf1 include:a include:b ~all", "valid": True, "dns_lookups": 12,
            "void_dns_lookups": 3, "warnings": []},
    "dmarc": {"record": None, "location": None, "valid": False, "error": "A DMARC record does not exist.",
              "warnings": []},
    "smtp_tls_reporting": {"valid": False, "error": "An SMTP TLS Reporting record does not exist.",
                           "warnings": []},
}

NXDOMAIN = {
    "domain": "nope.example", "base_domain": "nope.example", "dnssec": False,
    "soa": {"record": None, "error": "The domain nope.example does not exist."},
    "ns": {"hostnames": [], "warnings": []}, "mx": {"hosts": [], "warnings": []},
    "mta_sts": {"valid": False, "error": "An MTA-STS DNS record does not exist.", "warnings": []},
    "spf": {"record": None, "valid": False, "error": "An SPF record does not exist.", "warnings": []},
    "dmarc": {"record": None, "location": None, "valid": False, "error": "A DMARC record does not exist.",
              "warnings": []},
    "smtp_tls_reporting": {"valid": False, "error": "An SMTP TLS Reporting record does not exist.",
                           "warnings": []},
}


def result_for(domain):
    if domain.startswith("bad."):
        base = BAD
    elif domain.startswith("nope."):
        base = NXDOMAIN
    else:
        base = GOOD
    result = copy.deepcopy(base)
    result["domain"] = result["base_domain"] = domain
    return result
