<!--
  Copyright (C) 2026 Genius Dynamics
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <cv-grid fullWidth>
    <cv-row>
      <cv-column class="page-title">
        <h2>{{ $t("check.title") }}</h2>
      </cv-column>
    </cv-row>
    <cv-row>
      <cv-column>
        <cv-tile light>
          <p class="mg-bottom">{{ $t("check.description") }}</p>
          <cv-form @submit.prevent="checkDomain">
            <NsTextInput
              v-model.trim="domain"
              :label="$t('check.domain')"
              placeholder="example.com"
              :invalid-message="error.domain"
              :disabled="loading.check"
              class="mg-bottom field"
              ref="domain"
            />
            <NsCheckbox
              v-model="smtpTls"
              value="smtpTls"
              :label="$t('check.smtp_tls')"
              :disabled="loading.check || !smtpTlsAvailable"
              class="mg-bottom-sm"
            />
            <div class="hint mg-bottom">
              {{
                smtpTlsAvailable
                  ? $t("check.smtp_tls_helper")
                  : $t("check.smtp_tls_disabled")
              }}
              <cv-link
                v-if="!smtpTlsAvailable"
                @click="goToAppPage(instanceName, 'settings')"
                >{{ $t("check.go_to_settings") }}</cv-link
              >
            </div>
            <NsInlineNotification
              v-if="error.check"
              kind="error"
              :title="$t('action.check-domain')"
              :description="error.check"
              :showCloseButton="false"
            />
            <NsButton
              kind="primary"
              :icon="Search20"
              :loading="loading.check"
              :disabled="loading.check"
              >{{ $t("check.check") }}</NsButton
            >
          </cv-form>
        </cv-tile>
      </cv-column>
    </cv-row>
    <cv-row v-if="loading.check || result">
      <cv-column>
        <cv-tile light>
          <cv-skeleton-text
            v-if="loading.check"
            :paragraph="true"
            :line-count="10"
          />
          <DomainResultDetail v-else :result="result" />
        </cv-tile>
      </cv-column>
    </cv-row>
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
import DomainResultDetail from "@/components/DomainResultDetail";

const DOMAIN_RE =
  /^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/i;

export default {
  name: "CheckDomain",
  components: { DomainResultDetail },
  mixins: [
    TaskService,
    IconService,
    UtilService,
    QueryParamService,
    PageTitleService,
    moduleTask,
  ],
  pageTitle() {
    return this.$t("check.title") + " - " + this.appName;
  },
  data() {
    return {
      q: { page: "check" },
      urlCheckInterval: null,
      domain: "",
      smtpTls: false,
      smtpTlsAvailable: false,
      result: null,
      loading: { check: false, getConfiguration: false },
      error: { check: "", domain: "" },
    };
  },
  computed: {
    ...mapState(["instanceName", "core", "appName"]),
  },
  created() {
    this.getConfiguration();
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
    async getConfiguration() {
      this.loading.getConfiguration = true;
      try {
        const config = await this.runModuleTask("get-configuration");
        this.smtpTlsAvailable = !!config.smtp_tls_checks;
      } catch (failure) {
        // the form still works without the STARTTLS option
        this.smtpTlsAvailable = false;
      }
      if (!this.smtpTlsAvailable) {
        this.smtpTls = false;
      }
      this.loading.getConfiguration = false;
      this.focusElement("domain");
    },
    async checkDomain() {
      this.clearErrors(this);
      const domain = this.domain.toLowerCase().replace(/\.$/, "");
      if (!domain) {
        this.error.domain = this.$t("common.required");
        this.focusElement("domain");
        return;
      }
      if (!DOMAIN_RE.test(domain)) {
        this.error.domain = this.$t("validation.invalid_domain");
        this.focusElement("domain");
        return;
      }
      this.loading.check = true;
      this.result = null;
      const data = { domain };
      if (this.smtpTlsAvailable && this.smtpTls) {
        data.smtp_tls = true;
      }
      try {
        const output = await this.runModuleTask("check-domain", data, {
          title: this.$t("check.checking", { domain }),
        });
        const summary = (output && output.summary) || {};
        this.result = {
          domain: summary.domain || domain,
          status: summary.status,
          score: summary.score,
          summary,
          cached: !!(output && output.cached),
          tls_tested: !!data.smtp_tls,
          history: [],
        };
      } catch (failure) {
        this.error.check = this.taskErrorMessage(failure);
      }
      this.loading.check = false;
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
.field {
  max-width: 38rem;
}
.hint {
  color: #6f6f6f;
  font-size: 0.75rem;
}
</style>
