<!--
  Copyright (C) 2026 Genius Dynamics
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<!-- Colored tag for a domain or check status:
     ok (green), warning (yellow), error (red), missing and pending (gray).
     With "label" the tag shows that text (e.g. SPF) colored by status. -->
<template>
  <span class="status-tag" :title="title">
    <NsTag
      :kind="kind"
      :size="small ? 'sm' : undefined"
      :label="label || statusLabel"
      :class="{ 'tag-warning': normalized === 'warning' }"
    />
  </span>
</template>

<script>
const KINDS = {
  ok: "green",
  warning: "warm-gray",
  error: "red",
  missing: "cool-gray",
  pending: "gray",
};

export default {
  name: "StatusTag",
  props: {
    status: { type: String, default: "pending" },
    label: { type: String, default: "" },
    small: { type: Boolean, default: false },
  },
  computed: {
    normalized() {
      return KINDS[this.status] ? this.status : "pending";
    },
    kind() {
      return KINDS[this.normalized];
    },
    statusLabel() {
      return this.$t("status_values." + this.normalized);
    },
    title() {
      return this.label ? `${this.label}: ${this.statusLabel}` : null;
    },
  },
};
</script>

<style scoped lang="scss">
.status-tag {
  display: inline-block;
}
.tag-warning {
  background-color: #f1c21b;
  color: #161616;
}
</style>
