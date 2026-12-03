<!--
  Copyright (C) 2022 Nethesis S.r.l.
  Copyright (C) 2026 Genius Dynamics
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <cv-grid fullWidth>
    <cv-row>
      <cv-column class="page-title">
        <h2>{{ $t("settings.title") }}</h2>
      </cv-column>
    </cv-row>
    <cv-row v-if="error.getConfiguration">
      <cv-column>
        <NsInlineNotification
          kind="error"
          :title="$t('action.get-configuration')"
          :description="error.getConfiguration"
          :showCloseButton="false"
        />
      </cv-column>
    </cv-row>
    <cv-row>
      <cv-column>
        <cv-tile light>
          <cv-skeleton-text
            v-if="loading.getConfiguration && !loaded"
            :paragraph="true"
            :line-count="15"
          />
          <cv-form v-else @submit.prevent="configureModule">
            <!-- web access -->
            <h4 class="mg-bottom">{{ $t("settings.web_access") }}</h4>
            <ConfigField
              name="host"
              v-model="cfg.host"
              :label="$t('settings.host')"
              placeholder="checkdmarc.example.org"
              :helper="$t('settings.host_helper')"
              :invalid-message="error.host"
              :disabled="busy"
              ref="host"
            />
            <div class="mg-bottom config-width">
              <NsToggle
                value="letsEncrypt"
                :label="core.$t('apps_lets_encrypt.request_https_certificate')"
                v-model="cfg.lets_encrypt"
                :disabled="busy"
              >
                <template #tooltip>
                  <div class="mg-bottom-sm">
                    {{ core.$t("apps_lets_encrypt.lets_encrypt_tips") }}
                  </div>
                  <div class="mg-bottom-sm">
                    <cv-link @click="goToCertificates">
                      {{ core.$t("apps_lets_encrypt.go_to_tls_certificates") }}
                    </cv-link>
                  </div>
                </template>
                <template slot="text-left">{{
                  $t("common.disabled")
                }}</template>
                <template slot="text-right">{{
                  $t("common.enabled")
                }}</template>
              </NsToggle>
            </div>
            <NsInlineNotification
              v-if="isLetsEncryptCurrentlyEnabled && !cfg.lets_encrypt"
              kind="warning"
              :title="
                core.$t('apps_lets_encrypt.lets_encrypt_disabled_warning')
              "
              :description="
                core.$t(
                  'apps_lets_encrypt.lets_encrypt_disabled_warning_description',
                  {
                    node: status.node_ui_name
                      ? status.node_ui_name
                      : status.node,
                  }
                )
              "
              :showCloseButton="false"
            />
            <ConfigField
              name="http2https"
              type="toggle"
              v-model="cfg.http2https"
              :label="$t('settings.http_to_https')"
              :disabled="busy"
            />

            <!-- web frontend -->
            <h4 class="mg-bottom section-title">
              {{ $t("settings.web_frontend") }}
            </h4>
            <ConfigField
              name="web_enabled"
              type="toggle"
              v-model="cfg.web_enabled"
              :label="$t('settings.web_enabled')"
              :helper="$t('settings.web_enabled_helper')"
              :disabled="busy"
            />
            <template v-if="cfg.web_enabled">
              <ConfigField
                name="site_name"
                v-model="cfg.site_name"
                :label="$t('settings.site_name')"
                :helper="$t('settings.site_name_helper')"
                :invalid-message="error.site_name"
                :disabled="busy"
                ref="site_name"
              />
              <ConfigField
                name="site_owner"
                v-model="cfg.site_owner"
                :label="$t('settings.site_owner')"
                :invalid-message="error.site_owner"
                :disabled="busy"
                ref="site_owner"
              />
              <ConfigField
                name="site_owner_url"
                v-model="cfg.site_owner_url"
                :label="$t('settings.site_owner_url')"
                placeholder="https://www.example.org"
                :invalid-message="error.site_owner_url"
                :disabled="busy"
                ref="site_owner_url"
              />
              <ConfigField
                name="web_allowlist"
                type="textarea"
                v-model="cfg.web_allowlist"
                :label="$t('settings.web_allowlist')"
                :helper="$t('settings.allowlist_helper')"
                placeholder="192.168.1.0/24"
                :invalid-message="error.web_allowlist"
                :disabled="busy"
                ref="web_allowlist"
              />
            </template>

            <!-- API -->
            <h4 class="mg-bottom section-title">{{ $t("settings.api") }}</h4>
            <ConfigField
              name="api_enabled"
              type="toggle"
              v-model="cfg.api_enabled"
              :label="$t('settings.api_enabled')"
              :helper="$t('settings.api_enabled_helper')"
              :disabled="busy"
            />
            <template v-if="cfg.api_enabled">
              <ConfigField
                name="api_allowlist"
                type="textarea"
                v-model="cfg.api_allowlist"
                :label="$t('settings.api_allowlist')"
                :helper="$t('settings.allowlist_helper')"
                placeholder="192.168.1.0/24"
                :invalid-message="error.api_allowlist"
                :disabled="busy"
                ref="api_allowlist"
              />
              <ConfigField
                name="public_checks"
                type="toggle"
                v-model="cfg.public_checks"
                :label="$t('settings.public_checks')"
                :helper="$t('settings.public_checks_helper')"
                :disabled="busy"
              />
              <ConfigField
                v-if="cfg.public_checks"
                name="public_rate"
                type="number"
                v-model="cfg.public_rate"
                :label="$t('settings.public_rate')"
                :helper="$t('settings.public_rate_helper')"
                :invalid-message="error.public_rate"
                :disabled="busy"
                ref="public_rate"
              />
              <!-- API key -->
              <div class="mg-bottom config-width">
                <div class="label-like">{{ $t("settings.api_key") }}</div>
                <div class="mg-bottom-sm">
                  <NsTag
                    size="sm"
                    :kind="apiKeySet ? 'green' : 'gray'"
                    :label="
                      apiKeySet
                        ? $t('settings.api_key_set')
                        : $t('settings.api_key_not_set')
                    "
                  />
                </div>
                <NsCodeSnippet
                  v-if="revealedApiKey"
                  class="mg-bottom-sm"
                  :copyTooltip="core.$t('common.copy_to_clipboard')"
                  :copy-feedback="core.$t('common.copied_to_clipboard')"
                  :feedback-aria-label="core.$t('common.copied_to_clipboard')"
                  :wrap-text="true"
                  :moreText="core.$t('common.show_more')"
                  :lessText="core.$t('common.show_less')"
                  hideExpandButton
                  >{{ revealedApiKey }}</NsCodeSnippet
                >
                <div class="button-row">
                  <NsButton
                    v-if="!revealedApiKey"
                    kind="tertiary"
                    size="field"
                    :icon="Password20"
                    :loading="loading.reveal"
                    :disabled="busy || loading.reveal || !apiKeySet"
                    type="button"
                    @click.prevent="revealApiKey"
                    >{{ $t("settings.show_api_key") }}</NsButton
                  >
                  <NsButton
                    v-else
                    kind="tertiary"
                    size="field"
                    :icon="Locked20"
                    type="button"
                    @click.prevent="revealedApiKey = ''"
                    >{{ $t("settings.hide_api_key") }}</NsButton
                  >
                  <NsButton
                    kind="danger--tertiary"
                    size="field"
                    :icon="Restart20"
                    :disabled="busy"
                    type="button"
                    @click.prevent="regenerateVisible = true"
                    >{{ $t("settings.regenerate_api_key") }}</NsButton
                  >
                </div>
                <NsInlineNotification
                  v-if="error.reveal"
                  kind="error"
                  :title="$t('action.reveal-api-key')"
                  :description="error.reveal"
                  :showCloseButton="false"
                />
              </div>
            </template>

            <!-- checks -->
            <h4 class="mg-bottom section-title">
              {{ $t("settings.checks") }}
            </h4>
            <ConfigField
              name="smtp_tls_checks"
              type="toggle"
              v-model="cfg.smtp_tls_checks"
              :label="$t('settings.smtp_tls_checks')"
              :helper="$t('settings.smtp_tls_checks_helper')"
              :disabled="busy"
            />
            <ConfigField
              name="nameservers"
              type="textarea"
              v-model="cfg.nameservers"
              :label="$t('settings.nameservers')"
              :helper="$t('settings.nameservers_helper')"
              placeholder="1.1.1.1"
              :rows="3"
              :invalid-message="error.nameservers"
              :disabled="busy"
              ref="nameservers"
            />
            <ConfigField
              name="dns_timeout"
              type="number"
              v-model="cfg.dns_timeout"
              :label="$t('settings.dns_timeout')"
              :helper="$t('settings.dns_timeout_helper')"
              :invalid-message="error.dns_timeout"
              :disabled="busy"
              ref="dns_timeout"
            />
            <ConfigField
              name="bimi_selector"
              v-model="cfg.bimi_selector"
              :label="$t('settings.bimi_selector')"
              :helper="$t('settings.bimi_selector_helper')"
              placeholder="default"
              :invalid-message="error.bimi_selector"
              :disabled="busy"
              ref="bimi_selector"
            />
            <ConfigField
              name="cache_max_age"
              type="number"
              v-model="cfg.cache_max_age"
              :label="$t('settings.cache_max_age')"
              :helper="$t('settings.cache_max_age_helper')"
              :invalid-message="error.cache_max_age"
              :disabled="busy"
              ref="cache_max_age"
            />

            <!-- monitoring -->
            <h4 class="mg-bottom section-title">
              {{ $t("settings.monitoring") }}
            </h4>
            <ConfigField
              name="check_interval_hours"
              type="number"
              v-model="cfg.check_interval_hours"
              :label="$t('settings.check_interval_hours')"
              :helper="$t('settings.check_interval_hours_helper')"
              :invalid-message="error.check_interval_hours"
              :disabled="busy"
              ref="check_interval_hours"
            />
            <ConfigField
              name="retention_days"
              type="number"
              v-model="cfg.retention_days"
              :label="$t('settings.retention_days')"
              :helper="$t('settings.retention_days_helper')"
              :invalid-message="error.retention_days"
              :disabled="busy"
              ref="retention_days"
            />
            <div class="mg-bottom config-width">
              <div class="label-like">{{ $t("settings.sync_sources") }}</div>
              <div class="hint mg-bottom-sm">
                {{ $t("settings.sync_sources_helper") }}
              </div>
              <cv-skeleton-text
                v-if="loading.listSyncSources"
                :paragraph="true"
                :line-count="2"
              />
              <NsInlineNotification
                v-else-if="error.listSyncSources"
                kind="error"
                :title="$t('action.list-sync-sources')"
                :description="error.listSyncSources"
                :showCloseButton="false"
              />
              <div v-else-if="!syncSources.length" class="hint">
                {{ $t("settings.no_sync_sources") }}
              </div>
              <template v-else>
                <NsCheckbox
                  v-for="source in syncSources"
                  :key="source.module_id"
                  v-model="cfg.sync_sources"
                  :value="source.module_id"
                  :label="syncSourceLabel(source)"
                  :disabled="busy"
                />
              </template>
              <div v-if="error.sync_sources" class="invalid-text">
                {{ error.sync_sources }}
              </div>
            </div>
            <ConfigField
              name="metrics_enabled"
              type="toggle"
              v-model="cfg.metrics_enabled"
              :label="$t('settings.metrics_enabled')"
              :helper="$t('settings.metrics_enabled_helper')"
              :disabled="busy"
            />

            <NsInlineNotification
              v-if="error.configureModule"
              kind="error"
              :title="$t('action.configure-module')"
              :description="error.configureModule"
              :showCloseButton="false"
            />
            <NsInlineNotification
              v-if="error.getStatus"
              kind="error"
              :title="$t('action.get-status')"
              :description="error.getStatus"
              :showCloseButton="false"
            />
            <NsInlineNotification
              v-if="validationErrorDetails.length"
              kind="error"
              :title="core.$t('apps_lets_encrypt.cannot_obtain_certificate')"
              :showCloseButton="false"
            >
              <template #description>
                <div
                  v-for="(detail, index) in validationErrorDetails"
                  :key="index"
                >
                  {{ detail }}
                </div>
              </template>
            </NsInlineNotification>
            <NsButton
              kind="primary"
              :icon="Save20"
              :loading="loading.configureModule"
              :disabled="busy"
              >{{ $t("settings.save") }}</NsButton
            >
          </cv-form>
        </cv-tile>
      </cv-column>
    </cv-row>

    <!-- regenerate API key -->
    <NsModal
      kind="danger"
      size="default"
      :visible="regenerateVisible"
      :primary-button-disabled="loading.regenerate"
      :isLoading="loading.regenerate"
      @modal-hidden="regenerateVisible = false"
      @primary-click="regenerateApiKey"
    >
      <template slot="title">{{ $t("settings.regenerate_api_key") }}</template>
      <template slot="content">
        <NsInlineNotification
          kind="warning"
          :title="$t('settings.regenerate_warning_title')"
          :description="$t('settings.regenerate_warning_description')"
          :showCloseButton="false"
        />
        <NsInlineNotification
          v-if="error.regenerate"
          kind="error"
          :title="$t('action.configure-module')"
          :description="error.regenerate"
          :showCloseButton="false"
        />
      </template>
      <template slot="secondary-button">{{ $t("common.cancel") }}</template>
      <template slot="primary-button">{{
        $t("settings.regenerate_confirm")
      }}</template>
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
import moduleTask from "@/mixins/moduleTask";
import ConfigField from "@/components/ConfigField";

// Fields of configure-module edited by this form
const SCALAR_FIELDS = [
  "host",
  "lets_encrypt",
  "http2https",
  "web_enabled",
  "site_name",
  "site_owner",
  "site_owner_url",
  "api_enabled",
  "public_checks",
  "public_rate",
  "smtp_tls_checks",
  "dns_timeout",
  "bimi_selector",
  "cache_max_age",
  "check_interval_hours",
  "retention_days",
  "metrics_enabled",
];
// Array fields, edited one item per line
const LIST_FIELDS = ["web_allowlist", "api_allowlist", "nameservers"];

// [field, min, max, integer]
const NUMBER_RANGES = [
  ["public_rate", 1, 1000, true],
  ["dns_timeout", 0.5, 30, false],
  ["cache_max_age", 0, 86400, true],
  ["check_interval_hours", 0, 168, true],
  ["retention_days", 1, 3650, true],
];

function emptyConfig() {
  return {
    host: "",
    lets_encrypt: false,
    http2https: true,
    web_enabled: true,
    site_name: "",
    site_owner: "",
    site_owner_url: "",
    web_allowlist: "",
    api_enabled: true,
    api_allowlist: "",
    public_checks: false,
    public_rate: 10,
    smtp_tls_checks: false,
    nameservers: "",
    dns_timeout: 2,
    bimi_selector: "default",
    cache_max_age: 1800,
    check_interval_hours: 24,
    retention_days: 90,
    sync_sources: [],
    metrics_enabled: false,
  };
}

export default {
  name: "Settings",
  components: { ConfigField },
  mixins: [
    TaskService,
    IconService,
    UtilService,
    QueryParamService,
    PageTitleService,
    moduleTask,
  ],
  pageTitle() {
    return this.$t("settings.title") + " - " + this.appName;
  },
  data() {
    return {
      q: {
        page: "settings",
      },
      urlCheckInterval: null,
      loaded: false,
      status: {},
      cfg: emptyConfig(),
      apiKeySet: false,
      revealedApiKey: "",
      regenerateVisible: false,
      syncSources: [],
      isLetsEncryptCurrentlyEnabled: false,
      validationErrorDetails: [],
      loading: {
        getConfiguration: false,
        configureModule: false,
        getStatus: false,
        listSyncSources: false,
        reveal: false,
        regenerate: false,
      },
      error: {
        getConfiguration: "",
        configureModule: "",
        getStatus: "",
        listSyncSources: "",
        reveal: "",
        regenerate: "",
        host: "",
        lets_encrypt: "",
        http2https: "",
        site_name: "",
        site_owner: "",
        site_owner_url: "",
        web_allowlist: "",
        api_allowlist: "",
        public_rate: "",
        nameservers: "",
        dns_timeout: "",
        bimi_selector: "",
        cache_max_age: "",
        check_interval_hours: "",
        retention_days: "",
        sync_sources: "",
      },
    };
  },
  computed: {
    ...mapState(["instanceName", "core", "appName"]),
    busy() {
      return (
        this.loading.getConfiguration ||
        this.loading.configureModule ||
        this.loading.regenerate
      );
    },
  },
  created() {
    this.getConfiguration();
    this.getStatus();
    this.listSyncSources();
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
    goToCertificates() {
      this.core.$router.push("/settings/tls-certificates");
    },
    async getStatus() {
      this.loading.getStatus = true;
      this.error.getStatus = "";
      try {
        this.status = await this.runModuleTask("get-status");
      } catch (failure) {
        this.error.getStatus = this.taskErrorMessage(failure);
      }
      this.loading.getStatus = false;
    },
    async listSyncSources() {
      this.loading.listSyncSources = true;
      this.error.listSyncSources = "";
      try {
        const output = await this.runModuleTask("list-sync-sources");
        const sources = (output && output.sources) || [];
        sources.sort(this.sortByProperty("module_id"));
        this.syncSources = sources;
      } catch (failure) {
        this.error.listSyncSources = this.taskErrorMessage(failure);
      }
      this.loading.listSyncSources = false;
    },
    syncSourceLabel(source) {
      const kind = this.$te("settings.kind_" + source.kind)
        ? this.$t("settings.kind_" + source.kind)
        : source.kind;
      const name =
        source.ui_name && source.ui_name !== source.module_id
          ? `${source.ui_name} (${source.module_id})`
          : source.module_id;
      return this.$tc("settings.sync_source_label", source.domains || 0, {
        name,
        kind,
        n: source.domains || 0,
      });
    },
    async getConfiguration() {
      this.loading.getConfiguration = true;
      this.error.getConfiguration = "";
      try {
        const config = await this.runModuleTask("get-configuration");
        const cfg = emptyConfig();
        for (const key of SCALAR_FIELDS) {
          if (config[key] !== undefined && config[key] !== null) {
            cfg[key] = config[key];
          }
        }
        for (const key of LIST_FIELDS) {
          cfg[key] = (config[key] || []).join("\n");
        }
        cfg.sync_sources = [...(config.sync_sources || [])];
        this.cfg = cfg;
        this.apiKeySet = !!config.api_key_set;
        this.isLetsEncryptCurrentlyEnabled = !!config.lets_encrypt;
        this.loaded = true;
        this.loading.getConfiguration = false;
        this.focusElement("host");
      } catch (failure) {
        this.error.getConfiguration = this.taskErrorMessage(failure);
        this.loading.getConfiguration = false;
      }
    },
    validateConfigureModule() {
      this.clearErrors(this);
      this.validationErrorDetails = [];
      let firstInvalid = "";
      if (!this.cfg.host) {
        this.error.host = this.$t("common.required");
        firstInvalid = firstInvalid || "host";
      }
      for (const [field, min, max, integer] of NUMBER_RANGES) {
        const value = this.cfg[field];
        if (
          typeof value !== "number" ||
          isNaN(value) ||
          value < min ||
          value > max ||
          (integer && !Number.isInteger(value))
        ) {
          this.error[field] = this.$t("validation.out_of_range", { min, max });
          firstInvalid = firstInvalid || field;
        }
      }
      if (firstInvalid) {
        this.focusElement(firstInvalid);
        return false;
      }
      return true;
    },
    buildPayload() {
      const data = {};
      for (const key of SCALAR_FIELDS) {
        data[key] = this.cfg[key];
      }
      for (const key of LIST_FIELDS) {
        data[key] = this.linesToList(this.cfg[key]);
      }
      data.sync_sources = [...this.cfg.sync_sources];
      return data;
    },
    async configureModule() {
      if (!this.validateConfigureModule()) {
        return;
      }
      this.loading.configureModule = true;
      try {
        await this.runModuleTask("configure-module", this.buildPayload(), {
          title: this.$t("settings.instance_configuration", {
            instance: this.instanceName,
          }),
          description: this.$t("settings.configuring"),
          hidden: false,
        });
        this.loading.configureModule = false;
        this.revealedApiKey = "";
        this.getConfiguration();
        this.listSyncSources();
      } catch (failure) {
        this.loading.configureModule = false;
        const details = (failure.validationErrors || []).filter(
          (v) => v.details
        );
        if (details.length) {
          this.validationErrorDetails = details
            .map((v) => v.details.split("\n"))
            .flat()
            .filter((d) => d.trim() !== "");
          failure.validationErrors = failure.validationErrors.filter(
            (v) => !v.details
          );
          if (!failure.validationErrors.length) {
            return;
          }
        }
        this.error.configureModule = this.taskErrorMessage(failure);
      }
    },
    async revealApiKey() {
      this.loading.reveal = true;
      this.error.reveal = "";
      try {
        const output = await this.runModuleTask("reveal-api-key");
        this.revealedApiKey = (output && output.api_key) || "";
      } catch (failure) {
        this.error.reveal = this.taskErrorMessage(failure);
      }
      this.loading.reveal = false;
    },
    async regenerateApiKey() {
      this.loading.regenerate = true;
      this.error.regenerate = "";
      try {
        await this.runModuleTask(
          "configure-module",
          { regenerate_api_key: true },
          { title: this.$t("settings.regenerating_api_key"), hidden: false }
        );
        this.regenerateVisible = false;
        this.revealedApiKey = "";
        this.apiKeySet = true;
        this.loading.regenerate = false;
        this.revealApiKey();
      } catch (failure) {
        this.error.regenerate = this.taskErrorMessage(failure);
        this.loading.regenerate = false;
      }
    },
  },
};
</script>

<style scoped lang="scss">
@import "../styles/carbon-utils";
.mg-bottom {
  margin-bottom: $spacing-06;
}
.mg-bottom-sm {
  margin-bottom: $spacing-03;
}
.section-title {
  margin-top: $spacing-07;
}
.config-width {
  max-width: 38rem;
}
.label-like {
  font-size: 0.75rem;
  color: #525252;
  margin-bottom: $spacing-03;
}
.hint {
  font-size: 0.75rem;
  color: #6f6f6f;
}
.invalid-text {
  font-size: 0.75rem;
  color: #da1e28;
  margin-top: $spacing-02;
}
.button-row {
  display: flex;
  flex-wrap: wrap;
  gap: $spacing-03;
}
</style>
