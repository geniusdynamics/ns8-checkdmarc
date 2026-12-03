# HTTP API

Base URL `https://<host>/api/v1` (routed with `api_enabled`, limited to
`api_allowlist`). The key is returned by the `reveal-api-key` action and
replaced with `configure-module {"regenerate_api_key": true}`. Send it as
`Authorization: Bearer <key>` (or `X-API-Key: <key>`).

| Method and path | Key | Purpose |
|---|---|---|
| `GET /health` | no | status, checkdmarc version, number of monitored domains |
| `GET /check/<domain>` | no with `public_checks` (rate limited), else yes | check a domain now |
| `GET /domains` | yes | monitored domains: status, score, last check, problems |
| `GET /domains/<domain>` | yes | latest full result and summary |
| `GET /domains/<domain>/history?limit=` | yes | past checks |
| `POST /domains/<domain>/check` | yes | check a monitored domain now and store it |
| `POST /scan` | yes | check every monitored domain now (background) |

`GET /check/<domain>` parameters:

- `smtp_tls=true`: test STARTTLS of the MX hosts; needs the key and
  `smtp_tls_checks`;
- `refresh=true`: skip the cache (key only); results are otherwise reused
  for `cache_max_age` seconds;
- `format=summary`: only the summary.

Response:

```json
{
  "cached": false,
  "summary": {
    "domain": "example.org", "exists": true, "status": "warning", "score": 83,
    "problems": ["DMARC policy is p=none: monitoring only, no enforcement"],
    "warnings": 0,
    "checks": {
      "spf": {"status": "ok", "record": "v=spf1 mx -all", "dns_lookups": 1, "void_dns_lookups": 0},
      "dmarc": {"status": "warning", "policy": "none", "rua": ["mailto:dmarc@example.org"]},
      "dnssec": {"status": "missing", "valid": false},
      "mx": {"status": "ok", "hosts": ["mx.example.org"], "starttls": null},
      "mta_sts": {"status": "missing", "mode": null},
      "smtp_tls_reporting": {"status": "missing", "rua": []},
      "ns": {"status": "ok", "hostnames": ["ns1.example.org"]},
      "bimi": {"status": "missing", "selector": "default"}
    }
  },
  "result": {"domain": "example.org", "spf": {}, "dmarc": {}}
}
```

`result` is the full checkdmarc output
([checkdmarc documentation](https://domainaware.github.io/checkdmarc/)).
Check statuses: `ok`, `warning`, `missing`, `error`.

Errors: `{"error": "<code>", "detail": "..."}` with `400 invalid_domain`,
`401 unauthorized`, `403 smtp_tls_not_allowed`, `404 not_found` /
`not_monitored`, `429 rate_limited`.

Examples:

```
KEY=$(api-cli run module/checkdmarc1/reveal-api-key | jq -r .api_key)
curl -s https://dmarc-check.example.org/api/v1/check/example.org?format=summary
curl -s -H "Authorization: Bearer $KEY" https://dmarc-check.example.org/api/v1/domains
curl -s -X POST -H "Authorization: Bearer $KEY" https://dmarc-check.example.org/api/v1/scan
```

Inside the pod the API also serves `GET /domain/<domain>`, the endpoint of
checkdmarc-web-backend that the bundled frontend uses; it is not routed by
Traefik.
