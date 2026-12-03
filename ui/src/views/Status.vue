<!--
  Copyright (C) 2023 Nethesis S.r.l.
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <cv-grid fullWidth>
    <cv-row>
      <cv-column class="page-title">
        <h2>{{ $t("status.title") }}</h2>
      </cv-column>
    </cv-row>
    <cv-row v-if="error.getStatus">
      <cv-column>
        <NsInlineNotification
          kind="error"
          :title="$t('action.get-status')"
          :description="error.getStatus"
          :showCloseButton="false"
        />
      </cv-column>
    </cv-row>
    <cv-row v-if="error.listBackupRepositories">
      <cv-column>
        <NsInlineNotification
          kind="error"
          :title="$t('action.list-backup-repositories')"
          :description="error.listBackupRepositories"
          :showCloseButton="false"
        />
      </cv-column>
    </cv-row>
    <cv-row v-if="error.listBackups">
      <cv-column>
        <NsInlineNotification
          kind="error"
          :title="$t('action.list-backups')"
          :description="error.listBackups"
          :showCloseButton="false"
        />
      </cv-column>
    </cv-row>
    <cv-row>
      <!-- monitored domains summary -->
      <cv-column :md="4" :max="4">
        <cv-tile light class="min-height-card summary-card">
          <h3 class="summary-title">{{ $t("status.monitored_domains") }}</h3>
          <cv-skeleton-text
            v-if="loading.listDomainResults"
            :paragraph="true"
            :line-count="4"
          />
          <NsInlineNotification
            v-else-if="error.listDomainResults"
            kind="error"
            :title="$t('action.list-domain-results')"
            :description="error.listDomainResults"
            :showCloseButton="false"
            low-contrast
          />
          <template v-else>
            <div class="summary-total">{{ domainCount }}</div>
            <div class="summary-rows">
              <div v-for="s in summaryStatuses" :key="s" class="summary-row">
                <StatusTag :status="s" small />
                <span class="summary-count">{{ domainsByStatus[s] }}</span>
              </div>
            </div>
            <NsButton
              kind="ghost"
              :icon="ArrowRight20"
              @click="goToAppPage(instanceName, 'domains')"
            >
              {{ $t("status.go_to_domains") }}
            </NsButton>
          </template>
        </cv-tile>
      </cv-column>
      <!-- web frontend -->
      <cv-column :md="4" :max="4">
        <NsInfoCard
          light
          :title="$t('status.web_frontend')"
          :description="webDescription"
          :icon="Wikis32"
          :loading="loading.getConfiguration"
          :isErrorShown="!!error.getConfiguration"
          :errorTitle="$t('error.cannot_retrieve_configuration')"
          :errorDescription="error.getConfiguration"
          wrapTitle
          class="min-height-card"
        >
          <template slot="content">
            <NsButton
              v-if="endpoints.web"
              kind="ghost"
              :icon="Launch20"
              @click="openUrl(endpoints.web)"
            >
              {{ $t("status.open_web_frontend") }}
            </NsButton>
            <NsButton
              v-else-if="!host"
              kind="ghost"
              :icon="ArrowRight20"
              @click="goToAppPage(instanceName, 'settings')"
            >
              {{ $t("status.configure") }}
            </NsButton>
          </template>
        </NsInfoCard>
      </cv-column>
      <!-- API -->
      <cv-column :md="4" :max="4">
        <NsInfoCard
          light
          :title="$t('status.api')"
          :description="apiDescription"
          :icon="Connect32"
          :loading="loading.getConfiguration"
          :isErrorShown="!!error.getConfiguration"
          :errorTitle="$t('error.cannot_retrieve_configuration')"
          :errorDescription="error.getConfiguration"
          class="min-height-card"
        >
          <template slot="content">
            <div v-if="endpoints.api" class="endpoint">
              <NsCodeSnippet
                :copyTooltip="core.$t('common.copy_to_clipboard')"
                :copy-feedback="core.$t('common.copied_to_clipboard')"
                :feedback-aria-label="core.$t('common.copied_to_clipboard')"
                :wrap-text="true"
                hideExpandButton
                light
                >{{ endpoints.api }}</NsCodeSnippet
              >
              <div class="hint">
                {{
                  apiKeySet
                    ? $t("status.api_key_hint")
                    : $t("status.api_key_missing")
                }}
              </div>
            </div>
          </template>
        </NsInfoCard>
      </cv-column>
      <!-- cluster metrics -->
      <cv-column :md="4" :max="4">
        <NsInfoCard
          light
          :title="$t('status.cluster_metrics')"
          :description="metricsDescription"
          :icon="Events32"
          :loading="loading.getConfiguration"
          :isErrorShown="!!error.getConfiguration"
          :errorTitle="$t('error.cannot_retrieve_configuration')"
          :errorDescription="error.getConfiguration"
          wrapTitle
          class="min-height-card"
        >
          <template slot="content">
            <div v-if="grafanaPath && metricsEnabled" class="hint">
              {{ $t("status.grafana_hint") }}
              <cv-link :href="'/' + grafanaPath + '/'" target="_blank">{{
                "/" + grafanaPath + "/"
              }}</cv-link>
            </div>
          </template>
        </NsInfoCard>
      </cv-column>
      <cv-column :md="4" :max="4">
        <NsInfoCard
          light
          :title="status.instance || '-'"
          :description="$t('status.app_instance')"
          :icon="Application32"
          :loading="loading.getStatus || loading.getConfiguration"
          class="min-height-card"
        />
      </cv-column>
      <cv-column :md="4" :max="4">
        <NsInfoCard
          light
          :title="installationNodeTitle"
          :titleTooltip="installationNodeTitleTooltip"
          :description="$t('status.installation_node')"
          :icon="Chip32"
          :loading="loading.getStatus || loading.getConfiguration"
          class="min-height-card"
        />
      </cv-column>
      <cv-column :md="4" :max="4">
        <NsBackupCard
          :title="core.$t('backup.title')"
          :noBackupMessage="core.$t('backup.no_backup_configured')"
          :goToBackupLabel="core.$t('backup.go_to_backup')"
          :repositoryLabel="core.$t('backup.repository')"
          :statusLabel="core.$t('common.status')"
          :statusSuccessLabel="core.$t('common.success')"
          :statusNotRunLabel="core.$t('backup.backup_has_not_run_yet')"
          :statusErrorLabel="core.$t('error.error')"
          :completedLabel="core.$t('backup.completed')"
          :durationLabel="core.$t('backup.duration')"
          :totalSizeLabel="core.$t('backup.total_size')"
          :totalFileCountLabel="core.$t('backup.total_file_count')"
          :backupDisabledLabel="core.$t('common.disabled')"
          :showMoreLabel="core.$t('common.show_more')"
          :moduleId="instanceName"
          :moduleUiName="instanceLabel"
          :repositories="backupRepositories"
          :backups="backups"
          :loading="loading.listBackupRepositories || loading.listBackups"
          :coreContext="core"
          light
        />
      </cv-column>
      <cv-column :md="4" :max="4">
        <NsSystemLogsCard
          :title="core.$t('system_logs.card_title')"
          :description="
            core.$t('system_logs.card_description', {
              name: instanceLabel || instanceName,
            })
          "
          :buttonLabel="core.$t('system_logs.card_button_label')"
          :router="core.$router"
          context="module"
          :moduleId="instanceName"
          light
        />
      </cv-column>
    </cv-row>
    <!-- services -->
    <cv-row>
      <cv-column class="page-subtitle">
        <h4>{{ $tc("status.services", 2) }}</h4>
      </cv-column>
    </cv-row>
    <cv-row v-if="!loading.getStatus">
      <cv-column v-if="!status.services.length">
        <cv-tile light>
          <NsEmptyState :title="$t('status.no_services')"> </NsEmptyState>
        </cv-tile>
      </cv-column>
      <cv-column
        v-else
        v-for="(service, index) in status.services"
        :key="index"
        :md="4"
        :max="4"
      >
        <NsSystemdServiceCard
          light
          class="min-height-card"
          :serviceName="service.name"
          :active="service.active"
          :failed="service.failed"
          :enabled="service.enabled"
          :icon="Cube32"
        />
      </cv-column>
    </cv-row>
    <cv-row v-else>
      <cv-column :md="4" :max="4">
        <cv-tile light>
          <cv-skeleton-text
            :paragraph="true"
            :line-count="4"
          ></cv-skeleton-text>
        </cv-tile>
      </cv-column>
    </cv-row>
    <!-- images -->
    <cv-row>
      <cv-column class="page-subtitle">
        <h4>{{ $tc("status.app_images", 2) }}</h4>
      </cv-column>
    </cv-row>
    <cv-row>
      <cv-column>
        <cv-tile light>
          <div v-if="!loading.getStatus">
            <NsEmptyState
              v-if="!status.images.length"
              :title="$t('status.no_images')"
            >
            </NsEmptyState>
            <cv-structured-list v-else>
              <template slot="headings">
                <cv-structured-list-heading>{{
                  $t("status.name")
                }}</cv-structured-list-heading>
                <cv-structured-list-heading>{{
                  $t("status.size")
                }}</cv-structured-list-heading>
                <cv-structured-list-heading>{{
                  $t("status.created")
                }}</cv-structured-list-heading>
              </template>
              <template slot="items">
                <cv-structured-list-item
                  v-for="(image, index) in status.images"
                  :key="index"
                >
                  <cv-structured-list-data class="break-word">{{
                    image.name
                  }}</cv-structured-list-data>
                  <cv-structured-list-data>{{
                    image.size
                  }}</cv-structured-list-data>
                  <cv-structured-list-data class="break-word">{{
                    image.created
                  }}</cv-structured-list-data>
                </cv-structured-list-item>
              </template>
            </cv-structured-list>
          </div>
          <cv-skeleton-text
            v-else
            :paragraph="true"
            :line-count="5"
          ></cv-skeleton-text>
        </cv-tile>
      </cv-column>
    </cv-row>
    <!-- volumes -->
    <cv-row>
      <cv-column class="page-subtitle">
        <h4>{{ $tc("status.app_volumes", 2) }}</h4>
      </cv-column>
    </cv-row>
    <cv-row>
      <cv-column>
        <cv-tile light>
          <div v-if="!loading.getStatus">
            <NsEmptyState
              v-if="!status.volumes.length"
              :title="$t('status.no_volumes')"
            >
            </NsEmptyState>
            <cv-structured-list v-else>
              <template slot="headings">
                <cv-structured-list-heading>{{
                  $t("status.name")
                }}</cv-structured-list-heading>
                <cv-structured-list-heading>{{
                  $t("status.mount")
                }}</cv-structured-list-heading>
                <cv-structured-list-heading>{{
                  $t("status.created")
                }}</cv-structured-list-heading>
              </template>
              <template slot="items">
                <cv-structured-list-item
                  v-for="(volume, index) in status.volumes"
                  :key="index"
                >
                  <cv-structured-list-data>{{
                    volume.name
                  }}</cv-structured-list-data>
                  <cv-structured-list-data class="break-word">{{
                    volume.mount
                  }}</cv-structured-list-data>
                  <cv-structured-list-data>{{
                    volume.created
                  }}</cv-structured-list-data>
                </cv-structured-list-item>
              </template>
            </cv-structured-list>
          </div>
          <cv-skeleton-text
            v-else
            :paragraph="true"
            :line-count="5"
          ></cv-skeleton-text>
        </cv-tile>
      </cv-column>
    </cv-row>
  </cv-grid>
</template>

<script>
import to from "await-to-js";
import { mapState } from "vuex";
import {
  QueryParamService,
  TaskService,
  IconService,
  UtilService,
  PageTitleService,
} from "@nethserver/ns8-ui-lib";
import moduleTask from "@/mixins/moduleTask";
import StatusTag from "@/components/StatusTag";

const SUMMARY_STATUSES = ["ok", "warning", "error", "pending"];

export default {
  name: "Status",
  components: { StatusTag },
  mixins: [
    TaskService,
    QueryParamService,
    IconService,
    UtilService,
    PageTitleService,
    moduleTask,
  ],
  pageTitle() {
    return this.$t("status.title") + " - " + this.appName;
  },
  data() {
    return {
      q: {
        page: "status",
      },
      urlCheckInterval: null,
      isRedirectChecked: false,
      redirectTimeout: 0,
      host: "",
      webEnabled: false,
      apiEnabled: false,
      apiKeySet: false,
      metricsEnabled: false,
      endpoints: {},
      clusterMetrics: {},
      summaryStatuses: SUMMARY_STATUSES,
      domainResults: [],
      status: {
        instance: "",
        services: [],
        images: [],
        volumes: [],
      },
      backupRepositories: [],
      backups: [],
      loading: {
        getStatus: false,
        listBackupRepositories: false,
        listBackups: false,
        getConfiguration: false,
        listDomainResults: false,
      },
      error: {
        getStatus: "",
        listBackupRepositories: "",
        listBackups: "",
        getConfiguration: "",
        listDomainResults: "",
      },
    };
  },
  computed: {
    ...mapState(["instanceName", "instanceLabel", "core", "appName"]),
    domainCount() {
      return this.$tc("status.n_domains", this.domainResults.length, {
        n: this.domainResults.length,
      });
    },
    domainsByStatus() {
      const counts = { ok: 0, warning: 0, error: 0, pending: 0 };
      for (const d of this.domainResults) {
        const s = counts[d.status] !== undefined ? d.status : "pending";
        counts[s]++;
      }
      return counts;
    },
    webDescription() {
      if (!this.host) {
        return this.$t("status.not_configured");
      }
      if (!this.webEnabled) {
        return this.$t("status.disabled");
      }
      return this.endpoints.web || this.host;
    },
    apiDescription() {
      if (!this.host) {
        return this.$t("status.not_configured");
      }
      if (!this.apiEnabled) {
        return this.$t("status.disabled");
      }
      return this.$t("status.api_endpoint");
    },
    grafanaPath() {
      // only a plain URL path is accepted
      const path = String(this.clusterMetrics.grafana_path || "").replace(
        /^\/+|\/+$/g,
        ""
      );
      return /^[A-Za-z0-9._~/-]+$/.test(path) ? path : "";
    },
    metricsDescription() {
      if (!this.clusterMetrics.installed) {
        return this.$t("status.metrics_not_installed");
      }
      if (!this.metricsEnabled) {
        return this.$t("status.metrics_installed_disabled", {
          module: this.clusterMetrics.module_id || "",
        });
      }
      return this.$t("status.metrics_exported", {
        module: this.clusterMetrics.module_id || "",
      });
    },
    installationNodeTitle() {
      if (this.status && this.status.node) {
        if (this.status.node_ui_name) {
          return this.status.node_ui_name;
        } else {
          return this.$t("status.node") + " " + this.status.node;
        }
      } else {
        return "-";
      }
    },
    installationNodeTitleTooltip() {
      if (this.status && this.status.node_ui_name) {
        return this.$t("status.node") + " " + this.status.node;
      } else {
        return "";
      }
    },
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
  mounted() {
    this.redirectTimeout = setTimeout(
      () => (this.isRedirectChecked = true),
      200
    );
  },
  beforeUnmount() {
    clearTimeout(this.redirectTimeout);
  },
  created() {
    this.getConfiguration();
    this.getStatus();
    this.listDomainResults();
    this.listBackupRepositories();
  },
  methods: {
    openUrl(url) {
      // only open http(s) links
      if (/^https?:\/\//i.test(url)) {
        window.open(url, "_blank", "noopener");
      }
    },
    async listDomainResults() {
      this.loading.listDomainResults = true;
      this.error.listDomainResults = "";
      try {
        const output = await this.runModuleTask("list-domain-results");
        this.domainResults = (output && output.domains) || [];
      } catch (failure) {
        this.error.listDomainResults = this.taskErrorMessage(failure);
      }
      this.loading.listDomainResults = false;
    },
    async getConfiguration() {
      this.loading.getConfiguration = true;
      this.error.getConfiguration = "";
      const taskAction = "get-configuration";
      const eventId = this.getUuid();

      // register to task error
      this.core.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.getConfigurationAborted
      );

      // register to task completion
      this.core.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.getConfigurationCompleted
      );

      const res = await to(
        this.createModuleTaskForApp(this.instanceName, {
          action: taskAction,
          extra: {
            title: this.$t("action." + taskAction),
            isNotificationHidden: true,
            eventId,
          },
        })
      );
      const err = res[0];

      if (err) {
        console.error(`error creating task ${taskAction}`, err);
        this.error.getConfiguration = this.getErrorMessage(err);
        this.loading.getConfiguration = false;
        return;
      }
    },
    getConfigurationAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.getConfiguration = this.$t("error.generic_error");
      this.loading.getConfiguration = false;
    },
    getConfigurationCompleted(taskContext, taskResult) {
      const config = taskResult.output;
      this.host = config.host;
      this.webEnabled = !!config.web_enabled;
      this.apiEnabled = !!config.api_enabled;
      this.apiKeySet = !!config.api_key_set;
      this.metricsEnabled = !!config.metrics_enabled;
      this.endpoints = config.endpoints || {};
      this.clusterMetrics = config.cluster_metrics || {};
      this.loading.getConfiguration = false;
    },
    async getStatus() {
      this.loading.getStatus = true;
      this.error.getStatus = "";
      const taskAction = "get-status";
      const eventId = this.getUuid();

      // register to task error
      this.core.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.getStatusAborted
      );

      // register to task completion
      this.core.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.getStatusCompleted
      );

      const res = await to(
        this.createModuleTaskForApp(this.instanceName, {
          action: taskAction,
          extra: {
            title: this.$t("action." + taskAction),
            isNotificationHidden: true,
            eventId,
          },
        })
      );
      const err = res[0];

      if (err) {
        console.error(`error creating task ${taskAction}`, err);
        this.error.getStatus = this.getErrorMessage(err);
        this.loading.getStatus = false;
        return;
      }
    },
    getStatusAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.getStatus = this.$t("error.generic_error");
      this.loading.getStatus = false;
    },
    getStatusCompleted(taskContext, taskResult) {
      this.status = taskResult.output;
      this.loading.getStatus = false;
    },
    async listBackupRepositories() {
      this.loading.listBackupRepositories = true;
      this.error.listBackupRepositories = "";
      const taskAction = "list-backup-repositories";
      const eventId = this.getUuid();

      // register to task error
      this.core.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.listBackupRepositoriesAborted
      );

      // register to task completion
      this.core.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.listBackupRepositoriesCompleted
      );

      const res = await to(
        this.createClusterTaskForApp({
          action: taskAction,
          extra: {
            title: this.$t("action." + taskAction),
            isNotificationHidden: true,
            eventId,
          },
        })
      );
      const err = res[0];

      if (err) {
        console.error(`error creating task ${taskAction}`, err);
        this.error.listBackupRepositories = this.getErrorMessage(err);
        this.loading.listBackupRepositories = false;
        return;
      }
    },
    listBackupRepositoriesAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.listBackupRepositories = this.$t("error.generic_error");
      this.loading.listBackupRepositories = false;
    },
    listBackupRepositoriesCompleted(taskContext, taskResult) {
      let backupRepositories = taskResult.output.repositories.sort(
        this.sortByProperty("name")
      );
      this.backupRepositories = backupRepositories;
      this.loading.listBackupRepositories = false;
      this.listBackups();
    },
    async listBackups() {
      this.loading.listBackups = true;
      this.error.listBackups = "";
      const taskAction = "list-backups";
      const eventId = this.getUuid();

      // register to task error
      this.core.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.listBackupsAborted
      );

      // register to task completion
      this.core.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.listBackupsCompleted
      );

      const res = await to(
        this.createClusterTaskForApp({
          action: taskAction,
          extra: {
            title: this.$t("action." + taskAction),
            isNotificationHidden: true,
            eventId,
          },
        })
      );
      const err = res[0];

      if (err) {
        console.error(`error creating task ${taskAction}`, err);
        this.error.listBackups = this.getErrorMessage(err);
        this.loading.listBackups = false;
        return;
      }
    },
    listBackupsAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.listBackups = this.$t("error.generic_error");
      this.loading.listBackups = false;
    },
    listBackupsCompleted(taskContext, taskResult) {
      let backups = taskResult.output.backups;
      backups.sort(this.sortByProperty("name"));

      // get repository name
      for (const backup of backups) {
        const repo = this.backupRepositories.find(
          (r) => r.id == backup.repository
        );

        if (repo) {
          backup.repoName = repo.name;
        }
      }
      this.backups = backups;
      this.loading.listBackups = false;
    },
  },
};
</script>

<style scoped lang="scss">
@import "../styles/carbon-utils";

.break-word {
  word-wrap: break-word;
  max-width: 30vw;
}
.summary-title {
  font-size: 1rem;
  font-weight: 600;
  margin-bottom: $spacing-04;
}
.summary-total {
  font-size: 1.75rem;
  font-weight: 300;
  margin-bottom: $spacing-03;
}
.summary-rows {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: $spacing-02 $spacing-05;
  margin-bottom: $spacing-03;
}
.summary-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.summary-count {
  font-weight: 600;
}
.endpoint {
  width: 100%;
  word-break: break-all;
}
.hint {
  font-size: 0.75rem;
  color: #6f6f6f;
  margin-top: $spacing-03;
}
</style>
