//
// Copyright (C) 2026 Genius Dynamics
// SPDX-License-Identifier: GPL-3.0-or-later
//

// Run a module action and resolve with its output. Validation errors
// reject with { validationErrors: [...] }, aborted tasks with { aborted }.
import to from "await-to-js";

export default {
  methods: {
    runModuleTask(action, data, options = {}) {
      return new Promise((resolve, reject) => {
        const eventId = this.getUuid();
        const root = this.core.$root;
        const cleanup = () => {
          root.$off(`${action}-completed-${eventId}`);
          root.$off(`${action}-aborted-${eventId}`);
          root.$off(`${action}-validation-failed-${eventId}`);
        };
        root.$once(
          `${action}-completed-${eventId}`,
          (taskContext, taskResult) => {
            cleanup();
            resolve(taskResult.output);
          }
        );
        root.$once(`${action}-aborted-${eventId}`, (taskResult) => {
          cleanup();
          reject({ aborted: taskResult });
        });
        root.$once(
          `${action}-validation-failed-${eventId}`,
          (validationErrors) => {
            cleanup();
            reject({ validationErrors });
          }
        );
        to(
          this.createModuleTaskForApp(this.instanceName, {
            action,
            data: data || {},
            extra: {
              title: options.title || this.$t("action." + action),
              description: options.description || "",
              isNotificationHidden: options.hidden !== false,
              eventId,
            },
          })
        ).then(([err]) => {
          if (err) {
            cleanup();
            reject({ error: this.getErrorMessage(err) });
          }
        });
      });
    },
    // Put the validation errors of a rejected runModuleTask() into
    // this.error (when the field exists) and return a message for the
    // generic notification of the form
    taskErrorMessage(failure) {
      if (failure && failure.validationErrors) {
        let first = "";
        let focused = false;
        for (const verr of failure.validationErrors) {
          const key = "validation." + verr.error;
          const msg =
            (this.$te(key) ? this.$t(key) : String(verr.error)) +
            (verr.value && typeof verr.value !== "object"
              ? ` (${verr.value})`
              : "");
          if (this.error && verr.parameter in this.error) {
            this.error[verr.parameter] = msg;
            if (!focused && this.$refs[verr.parameter]) {
              this.focusElement(verr.parameter);
              focused = true;
            }
          }
          if (!first) {
            first = verr.parameter + ": " + msg;
          }
        }
        return first;
      }
      if (failure && failure.error) {
        return failure.error;
      }
      if (failure && failure.aborted) {
        const output = failure.aborted.output;
        // actions may report a known error code in their output
        const code =
          output && typeof output === "object" ? output.error : output;
        if (typeof code === "string" && this.$te("error." + code)) {
          return this.$t("error." + code);
        }
      }
      return this.$t("error.generic_error");
    },
    linesToList(text) {
      return (text || "")
        .split(/[\n,\s]+/)
        .map((s) => s.trim())
        .filter((s) => s);
    },
  },
};
