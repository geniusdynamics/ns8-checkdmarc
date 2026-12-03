# Integrations

## Domains from other modules (sync sources)

`sync_sources` lists the modules whose domains are monitored too
(`list-sync-sources` shows the installed ones). The module has the
`reader` role on them (`kumomta@any:reader parsedmarc@any:reader
mail@any:reader`) and reads:

| Module | Actions | Domains |
|---|---|---|
| ns8-kumomta | `list-domains`, `list-inbound-rules` | sending domains, alias domains of the address rules |
| ns8-parsedmarc | `get-configuration` | domains of the tenants |
| ns8-mail | `list-domains` | mail domains |

When: on `configure-module`, daily (`checkdmarc-sync.timer`), and at once on
the events below. Domains of a source stay listed with that source as their
origin (`get-configuration` `monitored_domains[].sources`); turning a source
off stops monitoring its domains (their results are purged after
`retention_days`).

### Events

- `kumomta-domains-changed`, raised by ns8-kumomta when its sending or
  inbound domains (or their tenants) change;
- `dmarc-domains-changed`, the generic event any module can raise (the
  ns8-parsedmarc domain sync contract,
  [ns8-parsedmarc docs/domain-sync.md](https://github.com/geniusdynamics/ns8-parsedmarc/blob/main/docs/domain-sync.md)).

The event's `module_id` is the source; its domains count only when that
source is in `sync_sources`, which is the opt-in.

## ns8-parsedmarc

The two modules answer different questions about the same domains:

| | checkdmarc | parsedmarc |
|---|---|---|
| Question | are the records published correctly? | what do receivers see when mail claims the domain? |
| Data | live DNS lookups | DMARC aggregate, failure and TLS reports |
| Delay | immediate | about a day |

Together: sync the parsedmarc tenants' domains here (`sync_sources:
["parsedmarc1"]`), so every domain that sends reports is also checked; the
DMARC check verifies the `rua` addresses and their external authorization
records, which is exactly what parsedmarc needs to receive the reports.
Both feed the cluster metrics module, so the cluster Grafana shows DMARC
pass rates (parsedmarc) next to record health (checkdmarc).

## ns8-kumomta

Sync the KumoMTA instance (`sync_sources: ["kumomta1"]`): every sending
domain of every customer, and every alias domain of the forwarding rules,
is monitored. KumoMTA validates the records it needs to send (SPF, DKIM,
DMARC, return path); checkdmarc adds what it does not check (SPF lookup
counts and void lookups, MTA-STS, TLS-RPT, DNSSEC, BIMI, MX STARTTLS) and
alerts through the cluster metrics module when a customer breaks a record.

## Cluster metrics (ns8-metrics)

See the README: metrics through `export-metrics`, alert rules and a
dashboard published for ns8-metrics, no listener or port.

## dmarc-metrics-exporter

[dmarc-metrics-exporter](https://pypi.org/project/dmarc-metrics-exporter/)
reads DMARC aggregate reports from an IMAP mailbox and exports Prometheus
counters. It is **not bundled**, on purpose:

- it needs the reports, which is parsedmarc's input: in this stack
  ns8-parsedmarc already reads them (IMAP, Microsoft Graph, Gmail API, or
  directly from ns8-kumomta) and already exports DMARC metrics to
  ns8-metrics, per tenant and domain;
- it would compete with parsedmarc for the same mailbox (it moves the
  messages it processed);
- checkdmarc never sees reports: it checks DNS records.

Where it can still help: a node without ns8-parsedmarc (OpenSearch is too
heavy for it) that only wants DMARC pass/fail counters in Prometheus. Run
it against a dedicated reports mailbox and scrape it from ns8-metrics; for
anything more (tenants, dashboards, failure and TLS reports), use
ns8-parsedmarc.
