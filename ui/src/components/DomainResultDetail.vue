<!--
  Copyright (C) 2026 Genius Dynamics
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<!-- Detail of a domain check result. All values come from DNS and are
     untrusted: they are rendered as text only, never as HTML. -->
<template>
  <div class="domain-result-detail">
    <div class="result-header">
      <div class="score">
        <span class="score-value">{{ scoreText }}</span>
        <span class="score-max">/ 100</span>
      </div>
      <div class="header-info">
        <div class="header-domain">
          <strong>{{ domain }}</strong>
          <StatusTag :status="status" />
        </div>
        <div v-if="result.checked_at" class="hint">
          {{ $t("detail.checked_at") }}:
          {{ formatTimestamp(result.checked_at) }}
          <span v-if="result.trigger">
            ({{ triggerLabel(result.trigger) }})</span
          >
        </div>
        <div v-if="result.cached" class="hint">
          {{ $t("detail.cached") }}
        </div>
        <div v-if="result.tls_tested !== undefined" class="hint">
          {{
            result.tls_tested
              ? $t("detail.tls_tested")
              : $t("detail.tls_not_tested")
          }}
        </div>
      </div>
    </div>

    <NsInlineNotification
      v-if="summary.exists === false"
      kind="warning"
      :title="$t('detail.domain_not_found')"
      :description="$t('detail.domain_not_found_description')"
      :showCloseButton="false"
    />

    <!-- problems -->
    <NsInlineNotification
      v-if="problems.length"
      :kind="status === 'error' ? 'error' : 'warning'"
      :title="$tc('detail.problems', problems.length, { n: problems.length })"
      :showCloseButton="false"
    >
      <template #description>
        <ul class="text-list">
          <li v-for="(problem, index) in problems" :key="index">
            {{ problem }}
          </li>
        </ul>
      </template>
    </NsInlineNotification>
    <NsInlineNotification
      v-else-if="status === 'ok'"
      kind="success"
      :title="$t('detail.no_problems')"
      :showCloseButton="false"
    />

    <!-- warnings -->
    <div v-if="warnings.length" class="section">
      <h6 class="section-title">
        {{ $tc("detail.warnings", warnings.length, { n: warnings.length }) }}
      </h6>
      <ul class="text-list">
        <li v-for="(warning, index) in warnings" :key="index">
          <strong>{{ warning.check }}</strong
          >: {{ warning.text }}
        </li>
      </ul>
    </div>

    <!-- per check details -->
    <div class="checks-grid section">
      <div v-for="check in visibleChecks" :key="check.key" class="check-card">
        <div class="check-card-header">
          <strong>{{ check.label }}</strong>
          <StatusTag :status="checkStatus(check.key)" small />
        </div>
        <dl class="check-values">
          <template v-for="(row, index) in checkRows(check.key)">
            <dt :key="'dt-' + index">{{ row.label }}</dt>
            <dd
              :key="'dd-' + index"
              :class="{ 'value-bad': row.bad, 'value-code': row.code }"
            >
              <template v-if="Array.isArray(row.value)">
                <span v-if="!row.value.length">-</span>
                <div v-for="(item, i) in row.value" :key="i">
                  {{ item }}
                </div>
              </template>
              <template v-else>{{ row.value }}</template>
            </dd>
          </template>
        </dl>
      </div>
    </div>

    <!-- DNS host: ns8-dnshelper zone and the modules that wrote the records -->
    <div v-if="dnsHost && dnsHost.dnshelper" class="section">
      <h6 class="section-title">{{ $t("detail.dns_host") }}</h6>
      <p v-if="!dnsHost.managed" class="helper">
        {{ $t("detail.dns_host_unmanaged", { module: dnsHost.dnshelper }) }}
      </p>
      <template v-else>
        <p class="helper">
          {{
            $t("detail.dns_host_zone", {
              zone: dnsHost.zone,
              module: dnsHost.dnshelper,
            })
          }}
        </p>
        <cv-structured-list v-if="dnsHost.owners.length" condensed>
          <template slot="headings">
            <cv-structured-list-heading>{{
              $t("detail.record")
            }}</cv-structured-list-heading>
            <cv-structured-list-heading>{{
              $t("detail.dns_host_written_by")
            }}</cv-structured-list-heading>
          </template>
          <template slot="items">
            <cv-structured-list-item
              v-for="owner in dnsHost.owners"
              :key="owner.name + owner.type"
            >
              <cv-structured-list-data
                >{{ owner.type }} {{ owner.name }}</cv-structured-list-data
              >
              <cv-structured-list-data>{{
                owner.callers.map((c) => c.replace("module/", "")).join(", ")
              }}</cv-structured-list-data>
            </cv-structured-list-item>
          </template>
        </cv-structured-list>
        <p v-else-if="!dnsHost.allowed" class="helper">
          {{ $t("detail.dns_host_no_rule") }}
        </p>
      </template>
    </div>

    <!-- history -->
    <div v-if="history.length" class="section">
      <h6 class="section-title">{{ $t("detail.history") }}</h6>
      <cv-structured-list condensed>
        <template slot="headings">
          <cv-structured-list-heading>{{
            $t("detail.checked_at")
          }}</cv-structured-list-heading>
          <cv-structured-list-heading>{{
            $t("detail.status")
          }}</cv-structured-list-heading>
          <cv-structured-list-heading>{{
            $t("detail.score")
          }}</cv-structured-list-heading>
          <cv-structured-list-heading>{{
            $t("detail.trigger")
          }}</cv-structured-list-heading>
          <cv-structured-list-heading>{{
            $t("detail.problems_column")
          }}</cv-structured-list-heading>
        </template>
        <template slot="items">
          <cv-structured-list-item
            v-for="(entry, index) in history"
            :key="index"
          >
            <cv-structured-list-data>{{
              formatTimestamp(entry.checked_at)
            }}</cv-structured-list-data>
            <cv-structured-list-data>
              <StatusTag :status="entry.status" small />
            </cv-structured-list-data>
            <cv-structured-list-data>{{
              entry.score === null || entry.score === undefined
                ? "-"
                : entry.score
            }}</cv-structured-list-data>
            <cv-structured-list-data>{{
              triggerLabel(entry.trigger)
            }}</cv-structured-list-data>
            <cv-structured-list-data>{{
              (entry.problems || []).length
            }}</cv-structured-list-data>
          </cv-structured-list-item>
        </template>
      </cv-structured-list>
    </div>
  </div>
</template>

<script>
import StatusTag from "./StatusTag";
import {
  CHECKS,
  SPF_LOOKUP_LIMIT,
  SPF_VOID_LOOKUP_LIMIT,
  formatTimestamp,
} from "./checks";

export default {
  name: "DomainResultDetail",
  components: { StatusTag },
  props: {
    // { domain, checked_at, trigger, tls_tested, status, score, summary,
    //   history, cached }
    result: { type: Object, required: true },
  },
  computed: {
    summary() {
      return this.result.summary || {};
    },
    checks() {
      return this.summary.checks || {};
    },
    domain() {
      return this.result.domain || this.summary.domain || "";
    },
    status() {
      return this.result.status || this.summary.status || "pending";
    },
    scoreText() {
      const score =
        this.result.score !== undefined
          ? this.result.score
          : this.summary.score;
      return score === null || score === undefined ? "-" : String(score);
    },
    problems() {
      return (this.summary.problems || []).map((p) => this.asText(p));
    },
    warnings() {
      const list = [];
      for (const check of CHECKS) {
        const data = this.checks[check.key];
        if (data && Array.isArray(data.warnings)) {
          for (const w of data.warnings) {
            list.push({ check: check.label, text: this.asText(w) });
          }
        }
      }
      return list;
    },
    visibleChecks() {
      return CHECKS.filter((c) => this.checks[c.key]);
    },
    history() {
      return this.result.history || [];
    },
    dnsHost() {
      const host = this.result.dns_host;
      return host ? { owners: [], ...host } : null;
    },
  },
  methods: {
    formatTimestamp,
    checkStatus(key) {
      const data = this.checks[key];
      return (data && data.status) || "pending";
    },
    triggerLabel(trigger) {
      if (!trigger) {
        return "-";
      }
      const key = "detail.trigger_" + trigger;
      return this.$te(key) ? this.$t(key) : String(trigger);
    },
    // Convert any DNS value to plain text
    asText(value) {
      if (value === null || value === undefined || value === "") {
        return "-";
      }
      if (typeof value === "boolean") {
        return value ? this.$t("detail.yes") : this.$t("detail.no");
      }
      if (Array.isArray(value)) {
        return value.map((v) => this.asText(v)).join(", ");
      }
      if (typeof value === "object") {
        if (value.hostname) {
          return value.preference !== undefined
            ? `${value.preference} ${value.hostname}`
            : String(value.hostname);
        }
        return JSON.stringify(value);
      }
      return String(value);
    },
    list(value) {
      if (!value) {
        return [];
      }
      return (Array.isArray(value) ? value : [value]).map((v) =>
        this.asText(v)
      );
    },
    row(label, value, options = {}) {
      return {
        label,
        value: Array.isArray(value) ? value : this.asText(value),
        ...options,
      };
    },
    checkRows(key) {
      const d = this.checks[key] || {};
      const t = (k) => this.$t("detail." + k);
      const rows = [];
      switch (key) {
        case "spf": {
          rows.push(this.row(t("record"), d.record, { code: true }));
          const lookups = d.dns_lookups;
          const voids = d.void_dns_lookups;
          rows.push(
            this.row(
              t("dns_lookups"),
              lookups === null || lookups === undefined
                ? "-"
                : `${lookups} / ${SPF_LOOKUP_LIMIT}`,
              { bad: lookups > SPF_LOOKUP_LIMIT }
            )
          );
          rows.push(
            this.row(
              t("void_dns_lookups"),
              voids === null || voids === undefined
                ? "-"
                : `${voids} / ${SPF_VOID_LOOKUP_LIMIT}`,
              { bad: voids > SPF_VOID_LOOKUP_LIMIT }
            )
          );
          if (d.problems && d.problems.length) {
            rows.push(this.row(t("problems_column"), this.list(d.problems)));
          }
          break;
        }
        case "dmarc":
          rows.push(this.row(t("record"), d.record, { code: true }));
          rows.push(
            this.row(t("policy"), d.policy, { bad: d.policy === "none" })
          );
          rows.push(this.row(t("subdomain_policy"), d.subdomain_policy));
          rows.push(this.row(t("rua"), this.list(d.rua)));
          break;
        case "dnssec":
          rows.push(this.row(t("dnssec_valid"), d.valid, { bad: !d.valid }));
          break;
        case "mx":
          rows.push(this.row(t("mx_hosts"), this.list(d.hosts)));
          rows.push(
            this.row(
              t("starttls"),
              d.starttls === null || d.starttls === undefined
                ? t("not_tested")
                : d.starttls,
              { bad: d.starttls === false }
            )
          );
          break;
        case "mta_sts":
          rows.push(this.row(t("mta_sts_mode"), d.mode));
          rows.push(this.row(t("mta_sts_id"), d.id));
          break;
        case "smtp_tls_reporting":
          rows.push(this.row(t("rua"), this.list(d.rua)));
          break;
        case "ns":
          rows.push(this.row(t("nameservers"), this.list(d.hostnames)));
          break;
        case "bimi":
          rows.push(this.row(t("bimi_selector"), d.selector));
          rows.push(this.row(t("bimi_logo"), d.logo, { code: true }));
          rows.push(
            this.row(
              t("bimi_certificate"),
              d.certificate && typeof d.certificate === "object"
                ? t("present")
                : d.certificate
            )
          );
          break;
      }
      if (d.error) {
        rows.push(this.row(t("error"), d.error, { bad: true }));
      }
      return rows;
    },
  },
};
</script>

<style scoped lang="scss">
@import "../styles/carbon-utils";

.result-header {
  display: flex;
  align-items: center;
  gap: $spacing-06;
  margin-bottom: $spacing-05;
}
.score {
  white-space: nowrap;
}
.score-value {
  font-size: 2.5rem;
  font-weight: 300;
}
.score-max {
  margin-left: $spacing-02;
  color: #6f6f6f;
}
.header-domain {
  display: flex;
  align-items: center;
  gap: $spacing-03;
  word-break: break-all;
}
.hint {
  color: #6f6f6f;
  font-size: 0.875rem;
}
.section {
  margin-top: $spacing-05;
}
.section-title {
  margin-bottom: $spacing-03;
}
.text-list {
  list-style: disc;
  padding-left: $spacing-05;
  word-break: break-word;
}
.checks-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(18rem, 1fr));
  gap: $spacing-04;
}
.check-card {
  border: 1px solid #e0e0e0;
  padding: $spacing-04;
  min-width: 0;
}
.check-card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: $spacing-03;
}
.check-values {
  dt {
    font-size: 0.75rem;
    color: #6f6f6f;
    margin-top: $spacing-03;
  }
  dd {
    word-break: break-all;
  }
}
.value-code {
  font-family: "IBM Plex Mono", monospace;
  font-size: 0.8125rem;
}
.value-bad {
  color: #da1e28;
}
.helper {
  color: $text-02;
  font-size: 0.875rem;
  margin-bottom: $spacing-03;
}
</style>
