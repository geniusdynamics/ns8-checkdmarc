//
// Copyright (C) 2026 Genius Dynamics
// SPDX-License-Identifier: GPL-3.0-or-later
//

// The checks reported by checkdmarc, in display order
export const CHECKS = [
  { key: "spf", label: "SPF" },
  { key: "dmarc", label: "DMARC" },
  { key: "dnssec", label: "DNSSEC" },
  { key: "mx", label: "MX" },
  { key: "mta_sts", label: "MTA-STS" },
  { key: "smtp_tls_reporting", label: "TLS-RPT" },
  { key: "ns", label: "NS" },
  { key: "bimi", label: "BIMI" },
];

// Limits from RFC 7208 (SPF)
export const SPF_LOOKUP_LIMIT = 10;
export const SPF_VOID_LOOKUP_LIMIT = 2;

// Format a timestamp (ISO string, or epoch seconds/milliseconds)
export function formatTimestamp(value) {
  if (value === null || value === undefined || value === "") {
    return "-";
  }
  let date;
  if (typeof value === "number") {
    date = new Date(value < 1e12 ? value * 1000 : value);
  } else {
    date = new Date(value);
  }
  if (isNaN(date.getTime())) {
    return String(value);
  }
  return date.toLocaleString();
}
