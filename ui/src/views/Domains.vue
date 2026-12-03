<!--
  Copyright (C) 2026 Genius Dynamics
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <cv-grid fullWidth>
    <cv-row>
      <cv-column class="page-title">
        <h2>{{ $t("domains.title") }}</h2>
      </cv-column>
    </cv-row>
    <cv-row>
      <cv-column>
        <NsInlineNotification
          kind="info"
          :title="$t('domains.how_title')"
          :description="$t('domains.how_description')"
          :showCloseButton="false"
        />
      </cv-column>
    </cv-row>
    <cv-row v-if="error.page">
      <cv-column>
        <NsInlineNotification
          kind="error"
          :title="$t('action.list-domain-results')"
          :description="error.page"
          :showCloseButton="false"
        />
      </cv-column>
    </cv-row>
    <cv-row v-if="error.scan">
      <cv-column>
        <NsInlineNotification
          kind="error"
          :title="$t('action.scan-domains')"
          :description="error.scan"
          :showCloseButton="false"
        />
      </cv-column>
    </cv-row>
    <cv-row v-if="scheduledMessage">
      <cv-column>
        <NsInlineNotification
          kind="success"
          :title="$t('domains.scan_scheduled')"
          :description="scheduledMessage"
          :showCloseButton="true"
          @close="scheduledMessage = ''"
        />
      </cv-column>
    </cv-row>
    <cv-row>
      <cv-column class="toolbar">
        <NsButton
          kind="secondary"
          :icon="Add20"
          :disabled="loading.page"
          @click="openAddModal"
          >{{ $t("domains.add") }}</NsButton
        >
        <NsButton
          kind="tertiary"
          :icon="Restart20"
          :loading="loading.scanAll"
          :disabled="loading.page || loading.scanAll || !domains.length"
          @click="scanAll"
          >{{ $t("domains.check_all") }}</NsButton
        >
        <NsButton
          kind="ghost"
          :icon="Renew20"
          :disabled="loading.page"
          @click="load"
          >{{ $t("domains.refresh") }}</NsButton
        >
      </cv-column>
    </cv-row>
    <cv-row>
      <cv-column>
        <cv-tile light>
          <cv-skeleton-text
            v-if="loading.page && !domains.length"
            :paragraph="true"
            :line-count="6"
          />
          <NsEmptyState
            v-else-if="!domains.length"
            :title="$t('domains.empty')"
          >
            <template #description>{{
              $t("domains.empty_description")
            }}</template>
          </NsEmptyState>
          <cv-structured-list v-else class="domains-list">
            <template slot="headings">
              <cv-structured-list-heading>{{
                $t("domains.domain")
              }}</cv-structured-list-heading>
              <cv-structured-list-heading>{{
                $t("domains.sources")
              }}</cv-structured-list-heading>
              <cv-structured-list-heading>{{
                $t("domains.status")
              }}</cv-structured-list-heading>
              <cv-structured-list-heading>{{
                $t("domains.score")
              }}</cv-structured-list-heading>
              <cv-structured-list-heading>{{
                $t("domains.last_check")
              }}</cv-structured-list-heading>
              <cv-structured-list-heading>{{
                $t("domains.checks")
              }}</cv-structured-list-heading>
              <cv-structured-list-heading></cv-structured-list-heading>
            </template>
            <template slot="items">
              <cv-structured-list-item v-for="d in domains" :key="d.domain">
                <cv-structured-list-data class="domain-cell">
                  <cv-link @click="openDetail(d)">{{ d.domain }}</cv-link>
                  <div v-if="d.problems && d.problems.length" class="hint">
                    {{
                      $tc("domains.n_problems", d.problems.length, {
                        n: d.problems.length,
                      })
                    }}
                  </div>
                </cv-structured-list-data>
                <cv-structured-list-data>
                  <span
                    v-for="source in d.sources || []"
                    :key="source"
                    class="source-tag"
                  >
                    <NsTag
                      size="sm"
                      :kind="source === 'manual' ? 'blue' : 'teal'"
                      :label="sourceLabel(source)"
                    />
                  </span>
                </cv-structured-list-data>
                <cv-structured-list-data>
                  <StatusTag :status="d.status" />
                </cv-structured-list-data>
                <cv-structured-list-data>{{
                  d.score === null || d.score === undefined ? "-" : d.score
                }}</cv-structured-list-data>
                <cv-structured-list-data class="nowrap">{{
                  formatTimestamp(d.checked_at)
                }}</cv-structured-list-data>
                <cv-structured-list-data>
                  <div class="check-tags">
                    <StatusTag
                      v-for="check in CHECKS"
                      :key="check.key"
                      :label="check.label"
                      :status="(d.checks && d.checks[check.key]) || 'pending'"
                      small
                    />
                  </div>
                </cv-structured-list-data>
                <cv-structured-list-data class="actions">
                  <NsButton
                    kind="ghost"
                    size="small"
                    :icon="Restart20"
                    :loading="checking.includes(d.domain)"
                    :disabled="checking.includes(d.domain)"
                    @click="scanDomain(d.domain)"
                    >{{ $t("domains.check_now") }}</NsButton
                  >
                  <NsButton
                    kind="ghost"
                    size="small"
                    :icon="ZoomIn20"
                    @click="openDetail(d)"
                    >{{ $t("domains.details") }}</NsButton
                  >
                  <NsButton
                    v-if="isManual(d)"
                    kind="ghost"
                    size="small"
                    :icon="TrashCan20"
                    :disabled="loading.save"
                    @click="toRemove = d"
                    >{{ $t("domains.remove") }}</NsButton
                  >
                  <div v-else class="hint follows-source">
                    {{ $t("domains.follows_source") }}
                  </div>
                </cv-structured-list-data>
              </cv-structured-list-item>
            </template>
          </cv-structured-list>
        </cv-tile>
      </cv-column>
    </cv-row>

    <!-- add domain -->
    <NsModal
      size="default"
      :visible="addVisible"
      :primary-button-disabled="loading.save"
      :isLoading="loading.save"
      @modal-hidden="addVisible = false"
      @primary-click="addDomain"
    >
      <template slot="title">{{ $t("domains.add") }}</template>
      <template slot="content">
        <cv-form @submit.prevent="addDomain">
          <NsTextInput
            v-model.trim="newDomain"
            :label="$t('domains.domain')"
            placeholder="example.com"
            :helper-text="$t('domains.add_helper')"
            :invalid-message="error.domains"
            :disabled="loading.save"
            ref="domains"
          />
          <NsInlineNotification
            v-if="error.save"
            kind="error"
            :title="$t('action.configure-module')"
            :description="error.save"
            :showCloseButton="false"
          />
        </cv-form>
      </template>
      <template slot="secondary-button">{{ $t("common.cancel") }}</template>
      <template slot="primary-button">{{ $t("domains.add_button") }}</template>
    </NsModal>

    <!-- remove domain -->
    <NsModal
      kind="danger"
      size="default"
      :visible="!!toRemove"
      :primary-button-disabled="loading.save"
      :isLoading="loading.save"
      @modal-hidden="toRemove = null"
      @primary-click="removeDomain"
    >
      <template slot="title">{{ $t("domains.remove_title") }}</template>
      <template slot="content">
        <p class="mg-bottom">
          {{
            $t("domains.remove_description", {
              domain: toRemove ? toRemove.domain : "",
            })
          }}
        </p>
        <NsInlineNotification
          v-if="toRemove && toRemove.sources.length > 1"
          kind="info"
          :title="$t('domains.remove_still_synced')"
          :description="
            $t('domains.remove_still_synced_description', {
              sources: syncSourcesOf(toRemove).join(', '),
            })
          "
          :showCloseButton="false"
        />
        <NsInlineNotification
          v-if="error.save"
          kind="error"
          :title="$t('action.configure-module')"
          :description="error.save"
          :showCloseButton="false"
        />
      </template>
      <template slot="secondary-button">{{ $t("common.cancel") }}</template>
      <template slot="primary-button">{{ $t("domains.remove") }}</template>
    </NsModal>

    <!-- detail -->
    <NsModal
      size="large"
      :visible="detailVisible"
      :primary-button-disabled="checking.includes(detailDomain)"
      :isLoading="checking.includes(detailDomain)"
      @modal-hidden="detailVisible = false"
      @primary-click="scanDomain(detailDomain)"
    >
      <template slot="title">{{
        $t("domains.detail_title", { domain: detailDomain })
      }}</template>
      <template slot="content">
        <cv-skeleton-text
          v-if="loading.detail"
          :paragraph="true"
          :line-count="10"
        />
        <NsInlineNotification
          v-else-if="error.detail"
          :kind="detailNotChecked ? 'info' : 'error'"
          :title="
            detailNotChecked
              ? $t('domains.not_checked_yet')
              : $t('action.get-domain-result')
          "
          :description="error.detail"
          :showCloseButton="false"
        />
        <DomainResultDetail v-else-if="detail" :result="detail" />
      </template>
      <template slot="secondary-button">{{ $t("common.close") }}</template>
      <template slot="primary-button">{{ $t("domains.check_now") }}</template>
    </NsModal>
  </cv-grid>
</template>

<script>
import { mapState } from "vuex";
import {
  QueryParamService,
  UtilService,
  TaskService,
  IconService,
  PageTitleService,
} from "@nethserver/ns8-ui-lib";
import Renew20 from "@carbon/icons-vue/es/renew/20";
import moduleTask from "@/mixins/moduleTask";
import StatusTag from "@/components/StatusTag";
import DomainResultDetail from "@/components/DomainResultDetail";
import { CHECKS, formatTimestamp } from "@/components/checks";

const DOMAIN_RE =
  /^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/i;

export default {
  name: "Domains",
  components: { StatusTag, DomainResultDetail },
  mixins: [
    TaskService,
    IconService,
    UtilService,
    QueryParamService,
    PageTitleService,
    moduleTask,
  ],
  pageTitle() {
    return this.$t("domains.title") + " - " + this.appName;
  },
  data() {
    return {
      q: { page: "domains" },
      urlCheckInterval: null,
      Renew20,
      CHECKS,
      domains: [],
      monitored: [],
      checking: [],
      scheduledMessage: "",
      addVisible: false,
      newDomain: "",
      toRemove: null,
      detailVisible: false,
      detailDomain: "",
      detail: null,
      detailNotChecked: false,
      loading: {
        page: false,
        save: false,
        scanAll: false,
        detail: false,
      },
      error: {
        page: "",
        save: "",
        scan: "",
        detail: "",
        domains: "",
      },
    };
  },
  computed: {
    ...mapState(["instanceName", "core", "appName"]),
    manualDomains() {
      return this.monitored
        .filter((m) => (m.sources || []).includes("manual"))
        .map((m) => m.domain);
    },
  },
  created() {
    this.load();
  },
  beforeRouteEnter(to, from, next) {
    next((vm) => {
      vm.watchQueryData(vm);
      vm.urlCheckInterval = vm.initUrlBindingForApp(vm, vm.q.page);
    });
  },
  beforeRouteLeave(to, from, next) {
    clearInterval(this.urlCheckInterval);
    next();
  },
  methods: {
    formatTimestamp,
    async load() {
      this.loading.page = true;
      this.error.page = "";
      try {
        const [results, config] = await Promise.all([
          this.runModuleTask("list-domain-results"),
          this.runModuleTask("get-configuration"),
        ]);
        this.monitored = config.monitored_domains || [];
        const domains = results.domains || [];
        domains.sort(this.sortByProperty("domain"));
        this.domains = domains;
      } catch (failure) {
        this.error.page = this.taskErrorMessage(failure);
      }
      this.loading.page = false;
    },
    isManual(d) {
      return (d.sources || []).includes("manual");
    },
    syncSourcesOf(d) {
      return (d.sources || []).filter((s) => s !== "manual");
    },
    sourceLabel(source) {
      return source === "manual" ? this.$t("domains.source_manual") : source;
    },
    openAddModal() {
      this.clearErrors(this);
      this.newDomain = "";
      this.addVisible = true;
      this.focusElement("domains");
    },
    async saveManualDomains(domains) {
      this.loading.save = true;
      this.error.save = "";
      try {
        await this.runModuleTask(
          "configure-module",
          { domains },
          {
            title: this.$t("domains.saving_domains"),
            hidden: false,
          }
        );
        this.loading.save = false;
        return true;
      } catch (failure) {
        this.error.save = this.taskErrorMessage(failure);
        this.loading.save = false;
        return false;
      }
    },
    async addDomain() {
      this.clearErrors(this);
      const domain = this.newDomain.toLowerCase().replace(/\.$/, "");
      if (!domain) {
        this.error.domains = this.$t("common.required");
        this.focusElement("domains");
        return;
      }
      if (!DOMAIN_RE.test(domain)) {
        this.error.domains = this.$t("validation.invalid_domain");
        this.focusElement("domains");
        return;
      }
      if (this.manualDomains.includes(domain)) {
        this.error.domains = this.$t("domains.already_monitored");
        this.focusElement("domains");
        return;
      }
      const ok = await this.saveManualDomains([...this.manualDomains, domain]);
      if (ok) {
        this.addVisible = false;
        this.load();
      }
    },
    async removeDomain() {
      if (!this.toRemove) {
        return;
      }
      const domain = this.toRemove.domain;
      const ok = await this.saveManualDomains(
        this.manualDomains.filter((d) => d !== domain)
      );
      if (ok) {
        this.toRemove = null;
        this.load();
      }
    },
    async scanDomain(domain) {
      this.error.scan = "";
      this.checking.push(domain);
      try {
        await this.runModuleTask(
          "scan-domains",
          { domain },
          {
            title: this.$t("domains.checking_domain", { domain }),
            hidden: false,
          }
        );
        if (this.detailVisible && this.detailDomain === domain) {
          this.loadDetail(domain);
        }
        this.load();
      } catch (failure) {
        this.error.scan = this.taskErrorMessage(failure);
      }
      this.checking = this.checking.filter((d) => d !== domain);
    },
    async scanAll() {
      this.error.scan = "";
      this.scheduledMessage = "";
      this.loading.scanAll = true;
      try {
        const output = await this.runModuleTask(
          "scan-domains",
          {},
          { title: this.$t("domains.checking_all"), hidden: false }
        );
        const scheduled = (output && output.scheduled) || [];
        this.scheduledMessage = this.$tc(
          "domains.scan_scheduled_description",
          scheduled.length,
          { n: scheduled.length }
        );
        this.load();
      } catch (failure) {
        this.error.scan = this.taskErrorMessage(failure);
      }
      this.loading.scanAll = false;
    },
    openDetail(d) {
      this.detailDomain = d.domain;
      this.detailVisible = true;
      this.loadDetail(d.domain);
    },
    async loadDetail(domain) {
      this.loading.detail = true;
      this.error.detail = "";
      this.detailNotChecked = false;
      this.detail = null;
      try {
        this.detail = await this.runModuleTask("get-domain-result", {
          domain,
          history: 20,
        });
      } catch (failure) {
        const output = failure && failure.aborted && failure.aborted.output;
        const code =
          output && typeof output === "object" ? output.error : output;
        if (code === "no_result") {
          this.detailNotChecked = true;
          this.error.detail = this.$t("error.no_result");
        } else {
          this.error.detail = this.taskErrorMessage(failure);
        }
      }
      this.loading.detail = false;
    },
  },
};
</script>

<style scoped lang="scss">
@import "../styles/carbon-utils";
.mg-bottom {
  margin-bottom: $spacing-06;
}
.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: $spacing-03;
  margin-bottom: $spacing-05;
}
.domain-cell {
  word-break: break-all;
}
.hint {
  color: #6f6f6f;
  font-size: 0.75rem;
}
.follows-source {
  max-width: 12rem;
  margin-top: $spacing-03;
}
.source-tag {
  display: inline-block;
}
.check-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 0;
  max-width: 22rem;
}
.nowrap {
  white-space: nowrap;
}
.actions {
  white-space: nowrap;
}
</style>
