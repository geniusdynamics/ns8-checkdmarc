# ns8-checkdmarc

[checkdmarc](https://domainaware.github.io/checkdmarc/) for NethServer 8: it
checks the email security records of domains (SPF, DMARC, DNSSEC, MX and
STARTTLS, MTA-STS, SMTP TLS reporting, BIMI, NS, SOA), and offers:

- the [checkdmarc web frontend](https://github.com/domainaware/checkdmarc-web-frontend)
  at `https://<host>/`, unchanged, can be turned off;
- an HTTP API at `https://<host>/api/v1`, with an API key
  ([docs/api.md](docs/api.md));
- monitoring: a list of domains checked every few hours, with a score,
  the problems found and a history;
- domains taken from other modules: ns8-kumomta (sending and alias
  domains), ns8-parsedmarc (tenant domains), ns8-mail (mail domains), and the
  `kumomta-domains-changed` / `dmarc-domains-changed` events
  ([docs/integrations.md](docs/integrations.md));
- metrics, alert rules and a dashboard for the cluster metrics module
  (ns8-metrics);
- an IP allowlist each for the web frontend and the API.

## Install

    add-module ghcr.io/geniusdynamics/checkdmarc:latest 1

Then open the module Settings page, or:

    api-cli run module/checkdmarc1/configure-module --data '{
      "host": "dmarc-check.example.org", "lets_encrypt": true,
      "web_enabled": true, "api_enabled": true,
      "api_allowlist": ["192.168.1.0/24"],
      "domains": ["example.org"], "sync_sources": ["kumomta1", "parsedmarc1"]
    }'

`get-configuration` returns every setting without secrets;
`reveal-api-key` returns the API key (administrators only).

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `host` | | host name of the frontend (`/`) and the API (`/api`); required when either is enabled |
| `lets_encrypt`, `http2https` | false, true | Traefik certificate and redirection |
| `web_enabled` | true | serve the web frontend |
| `web_allowlist` | `[]` | IP addresses or networks allowed to open the frontend; empty: everyone |
| `site_name`, `site_owner`, `site_owner_url` | `Domain checkup` | shown by the frontend |
| `api_enabled` | true | publish the API |
| `api_allowlist` | `[]` | IP addresses or networks allowed to use the API |
| `public_checks` | true | on-demand checks without the key (web frontend and `GET /api/v1/check`), limited to `public_rate` per minute and client |
| `public_rate` | 30 | |
| `smtp_tls_checks` | false | test STARTTLS of the MX hosts: needs outbound port 25, and the node's forward and reverse DNS must match |
| `nameservers` | `[]` | DNS resolvers to use; empty: the node resolver |
| `dns_timeout` | 2.0 | seconds |
| `bimi_selector` | `default` | |
| `cache_max_age` | 1800 | seconds an on-demand result is reused |
| `domains` | `[]` | monitored domains entered here |
| `sync_sources` | `[]` | modules whose domains are monitored too (`list-sync-sources`) |
| `check_interval_hours` | 6 | hours between two checks of a monitored domain; 0: no scheduled checks |
| `retention_days` | 90 | history kept per domain (the latest result is always kept) |
| `metrics_enabled` | true | metrics, alert rules and dashboard for ns8-metrics |
| `regenerate_api_key` | | in `configure-module` only: replace the API key |

## Actions

| Action | Role | Purpose |
|---|---|---|
| `configure-module` | admin | settings |
| `get-configuration` | reader | settings without secrets, monitored domains with their source, endpoints, cluster metrics |
| `reveal-api-key` | admin | the API key |
| `list-domain-results` | reader | latest status, score, problems and per-check status of each monitored domain |
| `get-domain-result` | reader | latest full checkdmarc result of a domain, with its summary and history |
| `check-domain` | admin | check any domain now (`{"domain", "smtp_tls"}`) |
| `scan-domains` | admin | check every monitored domain now (or `{"domain"}`) |
| `list-sync-sources` | reader | installed ns8-kumomta, ns8-parsedmarc and ns8-mail instances that can give domains |

Results are public DNS data: readers can see them; the API key never
leaves `reveal-api-key`.

## How it works

```
Traefik https://<host>/      ──▶ checkdmarc-web  (checkdmarc-web-frontend, port 8081)
                                        │ BACKEND_URL http://127.0.0.1:8080 (in the pod)
Traefik https://<host>/api   ──▶ checkdmarc-api  (API + scheduler, port 8080)
                                        │
                                   state/data/results.db  ◀── actions, export-metrics
```

- One pod (`checkdmarc.service`) with two containers of the same image,
  `ghcr.io/geniusdynamics/checkdmarc-app`: Python 3.13, checkdmarc (pinned,
  updated by Renovate), the API and scheduler of this module, and the
  frontend at a pinned tag.
- The API also answers the endpoint of the upstream
  [checkdmarc-web-backend](https://github.com/domainaware/checkdmarc-web-backend)
  (`GET /domain/<domain>`) inside the pod, so the upstream frontend works
  unchanged.
- The scheduler wakes every minute, checks the domains whose last check is
  older than `check_interval_hours`, stores the full result with a summary
  (status per check, SPF lookup counts, DMARC policy, MTA-STS mode,
  problems, a 0–100 score), and purges old results daily.
- `checkdmarc-sync.timer` refreshes the domains of the sync sources daily;
  their events refresh them at once.

### Score

Each check has a weight (SPF 25, DMARC 30, MX 10, MTA-STS 10, TLS-RPT 10,
DNSSEC 5, NS 5, BIMI 5). A check gives its full weight when it passes, half
with warnings (DMARC `p=none`, MTA-STS `testing`), nothing when missing or
broken; a missing BIMI record gives half. An SPF record over 10 DNS lookups
or 2 void lookups is broken. Overall status: `error` when SPF or DMARC is
missing or broken, or the domain does not exist; `warning` when anything
else is not clean; else `ok`.

## Cluster metrics (ns8-metrics)

With `metrics_enabled`, `bin/export-metrics` prints the latest results in
the Prometheus format; the node runs it every 5 minutes (core 3.24.0 or
later) and serves it through its node_exporter with the module label. The
alert rules and a Grafana dashboard are published in
`module/<id>/metrics_alert_rules` and `module/<id>/metrics_dashboards`
(field `checkdmarc`). Without ns8-metrics nothing changes.

| Metric | Labels | Meaning |
|---|---|---|
| `checkdmarc_up`, `checkdmarc_collect_timestamp_seconds` | | export health |
| `checkdmarc_monitored_domains` | | |
| `checkdmarc_domain_score` | domain | 0–100 |
| `checkdmarc_domain_status` | domain | 0 ok, 1 warning, 3 error |
| `checkdmarc_check_status` | domain, check | 0 ok, 1 warning, 2 missing, 3 error |
| `checkdmarc_spf_dns_lookups`, `checkdmarc_spf_void_dns_lookups` | domain | |
| `checkdmarc_dmarc_policy` | domain | 0 none, 1 quarantine, 2 reject |
| `checkdmarc_mta_sts_mode` | domain | 0 none, 1 testing, 2 enforce |
| `checkdmarc_mx_starttls` | domain | 1 when every MX offers STARTTLS (only with `smtp_tls_checks`) |
| `checkdmarc_domain_last_check_timestamp_seconds` | domain | |

| Alert | Condition | Severity |
|---|---|---|
| `CheckdmarcDomainError` | status error for 1 hour | critical |
| `CheckdmarcSpfTooManyLookups` | SPF over 10 lookups | critical |
| `CheckdmarcMxNoStarttls` | an MX without STARTTLS | warning |
| `CheckdmarcScoreLow` | score below 60 for 6 hours | warning |
| `CheckdmarcCheckStale` | a domain not checked for a day | warning |
| `CheckdmarcMetricsStale` | export-metrics not run for 30 minutes | warning |
| `CheckdmarcDmarcNotEnforced` | `p=none` for 7 days | info |

## Backup, restore, clone

The backup holds `settings.json`, the API key, the synced domains and a
consistent copy of the results (`module-dump-state`). Restore and clone
apply the settings again with Let's Encrypt off.

## Uninstall

    remove-module --no-preserve checkdmarc1

## Tests

- `tests/unit` (no node, no DNS): `python3 -m unittest discover -s tests/unit -v`
  with `flask` and `jsonschema` installed; the "Unit tests" workflow runs
  them on every push.
- `tests/` (Robot Framework, QEMU in CI): install, validation, API through
  Traefik with and without the key, public check, web frontend, scheduler,
  metrics, allowlist and frontend toggle, domain sources and events,
  removal.

## Credits

checkdmarc, checkdmarc-web-frontend and checkdmarc-web-backend are by Sean
Whalen (domainaware), Apache-2.0.
