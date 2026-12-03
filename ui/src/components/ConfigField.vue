<!--
  Copyright (C) 2026 Genius Dynamics
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<!-- One settings field: text, number, toggle or textarea, bound with v-model -->
<template>
  <div class="mg-bottom config-field">
    <NsToggle
      v-if="type === 'toggle'"
      :value="name"
      :label="label"
      v-model="inner"
      :disabled="disabled"
    >
      <template v-if="tooltip" #tooltip>{{ tooltip }}</template>
      <template slot="text-left">{{ $t("common.disabled") }}</template>
      <template slot="text-right">{{ $t("common.enabled") }}</template>
    </NsToggle>
    <cv-text-area
      v-else-if="type === 'textarea'"
      :label="label"
      v-model="inner"
      :helper-text="helper"
      :invalid-message="invalidMessage"
      :placeholder="placeholder"
      :disabled="disabled"
      :rows="rows"
      ref="field"
    />
    <NsTextInput
      v-else
      :type="type"
      autocomplete="off"
      :label="label"
      v-model.trim="inner"
      :helper-text="helper"
      :invalid-message="invalidMessage"
      :placeholder="placeholder"
      :disabled="disabled"
      ref="field"
    />
    <div v-if="type === 'toggle' && helper" class="toggle-helper">
      {{ helper }}
    </div>
  </div>
</template>

<script>
export default {
  name: "ConfigField",
  props: {
    value: { type: [String, Number, Boolean], default: "" },
    name: { type: String, default: "" },
    type: { type: String, default: "text" },
    label: { type: String, default: "" },
    helper: { type: String, default: "" },
    tooltip: { type: String, default: "" },
    placeholder: { type: String, default: "" },
    invalidMessage: { type: String, default: "" },
    disabled: { type: Boolean, default: false },
    rows: { type: Number, default: 4 },
  },
  computed: {
    inner: {
      get() {
        return this.value;
      },
      set(val) {
        if (this.type === "number") {
          const num = Number(val);
          this.$emit("input", val === "" || isNaN(num) ? val : num);
        } else {
          this.$emit("input", val);
        }
      },
    },
  },
  methods: {
    focus() {
      const el = this.$refs.field;
      if (el && el.focus) {
        el.focus();
      } else if (el && el.$el) {
        const input = el.$el.querySelector("input, textarea");
        if (input) {
          input.focus();
        }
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
.config-field {
  max-width: 38rem;
}
.toggle-helper {
  margin-top: $spacing-02;
  font-size: 0.75rem;
  color: #525252;
}
</style>
