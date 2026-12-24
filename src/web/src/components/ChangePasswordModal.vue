<script setup lang="ts">
import { ref, watch } from "vue";
import { NButton, NForm, NFormItem, NInput, NModal, useMessage } from "naive-ui";
import { api, ApiError } from "@/api/client";

const show = defineModel<boolean>("show", { required: true });

const message = useMessage();
const saving = ref(false);
const currentPassword = ref("");
const newPassword = ref("");
const confirmPassword = ref("");

watch(show, (open) => {
  if (!open) return;
  currentPassword.value = "";
  newPassword.value = "";
  confirmPassword.value = "";
});

async function submit() {
  if (newPassword.value.length < 8) {
    message.warning("Use at least 8 characters");
    return;
  }
  if (newPassword.value !== confirmPassword.value) {
    message.warning("The new passwords do not match");
    return;
  }
  saving.value = true;
  try {
    await api("/v1/auth/me/password", {
      method: "POST",
      json: {
        current_password: currentPassword.value,
        new_password: newPassword.value,
      },
    });
    message.success("Password updated");
    show.value = false;
  } catch (e) {
    message.error(e instanceof ApiError ? e.message : "Could not change the password");
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <NModal
    v-model:show="show"
    preset="card"
    title="Change password"
    class="or-modal"
    :mask-closable="!saving"
  >
    <NForm label-placement="top" @submit.prevent="submit">
      <NFormItem label="Current password">
        <NInput
          v-model:value="currentPassword"
          type="password"
          show-password-on="click"
          autocomplete="current-password"
        />
      </NFormItem>
      <NFormItem label="New password">
        <NInput
          v-model:value="newPassword"
          type="password"
          show-password-on="click"
          autocomplete="new-password"
        />
      </NFormItem>
      <NFormItem label="Confirm new password">
        <NInput
          v-model:value="confirmPassword"
          type="password"
          show-password-on="click"
          autocomplete="new-password"
        />
      </NFormItem>
    </NForm>
    <template #footer>
      <div class="or-modal-footer">
        <NButton @click="show = false">Cancel</NButton>
        <NButton type="primary" :loading="saving" @click="submit">Save</NButton>
      </div>
    </template>
  </NModal>
</template>
