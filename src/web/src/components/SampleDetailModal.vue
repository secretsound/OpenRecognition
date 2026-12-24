<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from "vue";
import {
  NModal,
  NDescriptions,
  NDescriptionsItem,
  NTag,
  NSpace,
  NButton,
  NPopconfirm,
  NDivider,
} from "naive-ui";
import { apiBlob } from "@/api/client";
import type { SampleOut } from "@/types/api";
import {
  formatFitPct,
  formatSampleDuration,
  formatSampleSize,
  sampleDisplayLabel,
  sampleFlagMeta,
  sampleSourceLabel,
} from "@/utils/sampleLabels";
import { formatAbsolute } from "@/utils/time";
import { t } from "@/i18n";

const show = defineModel<boolean>("show", { required: true });

const props = withDefaults(
  defineProps<{
    sample: SampleOut | null;
    deleting?: boolean;
    canDelete?: boolean;
  }>(),
  { canDelete: true },
);

const emit = defineEmits<{
  delete: [];
}>();

const title = computed(() =>
  props.sample ? sampleDisplayLabel(props.sample) : t("sample.details"),
);
const previewUrl = ref<string | null>(null);
const previewError = ref<string | null>(null);

function clearPreview() {
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value);
  previewUrl.value = null;
  previewError.value = null;
}

watch(
  () => [show.value, props.sample?.id, props.sample?.media_stored] as const,
  async ([open, sampleId, stored]) => {
    clearPreview();
    if (!open || !sampleId || !stored || !props.sample) return;
    try {
      const blob = await apiBlob(
        `/v1/enrollments/${props.sample.enrollment_id}/samples/${sampleId}/media`,
      );
      previewUrl.value = URL.createObjectURL(blob);
    } catch {
      previewError.value = t("sample.loadFailed");
    }
  },
);

onUnmounted(clearPreview);

function modalityLabel(mod: string): string {
  if (mod === "audio") return t("recognize.voice");
  if (mod === "image") return t("sample.face");
  return mod;
}
</script>

<template>
  <NModal
    v-model:show="show"
    preset="card"
    :title="title"
    class="sample-detail-modal or-modal or-modal--narrow"
    :mask-closable="true"
  >
    <template v-if="sample">
      <div v-if="previewUrl" class="sample-preview">
        <img
          v-if="sample.modality === 'image'"
          :src="previewUrl"
          :alt="sample.source_label"
        />
        <audio v-else-if="sample.modality === 'audio'" :src="previewUrl" controls />
        <video v-else :src="previewUrl" controls />
      </div>
      <p v-else-if="previewError" class="muted">{{ previewError }}</p>

      <NSpace align="center" :size="8" class="sample-detail-tags">
        <NTag size="small" :bordered="false" type="info">
          {{ sampleSourceLabel(sample.source) }}
        </NTag>
        <NTag size="small" :bordered="false">{{ modalityLabel(sample.modality) }}</NTag>
        <NTag
          v-if="sample.centroid_similarity != null"
          size="small"
          :bordered="false"
          :type="sample.centroid_similarity < 0.5 ? 'warning' : 'success'"
        >
          {{ t("sample.fit", { n: formatFitPct(sample.centroid_similarity) }) }}
        </NTag>
      </NSpace>

      <section v-if="sample.phrase_text" class="phrase-block">
        <h3 class="section-label">{{ t("sample.phrase") }}</h3>
        <p v-if="sample.phrase_index != null" class="phrase-index">
          {{ t("sample.phraseN", { n: sample.phrase_index + 1 }) }}
        </p>
        <p class="phrase-text">{{ sample.phrase_text }}</p>
      </section>

      <NDivider v-if="sample.phrase_text" style="margin: 14px 0" />

      <NDescriptions :column="1" label-placement="left" size="small" class="sample-desc">
        <NDescriptionsItem :label="t('sample.sourceLabel')">
          {{ sampleDisplayLabel(sample) }}
        </NDescriptionsItem>
        <NDescriptionsItem v-if="sample.original_filename" :label="t('sample.filename')">
          <code class="mono">{{ sample.original_filename }}</code>
        </NDescriptionsItem>
        <NDescriptionsItem v-if="sample.content_type" :label="t('sample.contentType')">
          {{ sample.content_type }}
        </NDescriptionsItem>
        <NDescriptionsItem :label="t('sample.duration')">
          {{
            sample.modality === "audio"
              ? formatSampleDuration(sample.duration_ms)
              : "—"
          }}
        </NDescriptionsItem>
        <NDescriptionsItem :label="t('sample.size')">
          {{ formatSampleSize(sample.size_bytes) }}
        </NDescriptionsItem>
        <NDescriptionsItem :label="t('sample.model')">
          <NTag
            size="tiny"
            :bordered="false"
            :type="sample.flags.includes('outdated_model') ? 'warning' : 'default'"
          >
            {{ sample.model_version }}
          </NTag>
        </NDescriptionsItem>
        <NDescriptionsItem :label="t('sample.fileKept')">
          {{
            sample.media_stored
              ? t("common.yes")
              : t("sample.fileKeptNo")
          }}
        </NDescriptionsItem>
        <NDescriptionsItem :label="t('sample.flags')">
          <NSpace v-if="sample.flags.length" size="small">
            <NTag
              v-for="f in sample.flags"
              :key="f"
              size="tiny"
              round
              :bordered="false"
              :type="sampleFlagMeta(f)?.type ?? 'default'"
            >
              {{ sampleFlagMeta(f)?.label ?? f }}
            </NTag>
          </NSpace>
          <span v-else class="muted">{{ t("sample.none") }}</span>
        </NDescriptionsItem>
        <NDescriptionsItem :label="t('sample.added')">
          {{ formatAbsolute(sample.created_at) }}
        </NDescriptionsItem>
        <NDescriptionsItem :label="t('sample.id')">
          <code class="mono">{{ sample.id }}</code>
        </NDescriptionsItem>
      </NDescriptions>
    </template>

    <template #footer>
      <NSpace justify="end">
        <NButton @click="show = false">{{ t("common.close") }}</NButton>
        <NPopconfirm v-if="sample && canDelete" @positive-click="emit('delete')">
          <template #trigger>
            <NButton type="error" :loading="deleting">{{ t("sample.delete") }}</NButton>
          </template>
          {{ t("sample.deleteConfirm") }}
        </NPopconfirm>
      </NSpace>
    </template>
  </NModal>
</template>

<style scoped>
.sample-preview {
  margin-bottom: 14px;
}

.sample-preview img,
.sample-preview video {
  display: block;
  width: 100%;
  max-height: 280px;
  object-fit: contain;
  border-radius: 8px;
  background: var(--n-action-color);
}

.sample-preview audio {
  width: 100%;
}

.sample-detail-tags {
  margin-bottom: 12px;
}

.section-label {
  margin: 0 0 6px;
  font-size: 0.8125rem;
  font-weight: 600;
  color: var(--n-text-color-2);
}

.phrase-block {
  padding: 12px 14px;
  border-radius: 8px;
  border: 1px solid var(--n-border-color);
  background: var(--n-action-color);
}

.phrase-index {
  margin: 0 0 6px;
  font-size: 0.75rem;
  color: var(--n-text-color-3);
}

.phrase-text {
  margin: 0;
  font-size: 0.9375rem;
  line-height: 1.5;
  color: var(--n-text-color-1);
  white-space: pre-wrap;
  word-break: break-word;
}

.sample-desc :deep(.n-descriptions-table-content) {
  word-break: break-word;
}

.mono {
  font-size: 0.75rem;
  word-break: break-all;
}

.muted {
  color: var(--n-text-color-3);
}
</style>
