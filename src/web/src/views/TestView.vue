<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  NButton,
  NForm,
  NFormItem,
  NSelect,
  NSlider,
  NSwitch,
  NAlert,
  NModal,
  NInput,
  useMessage,
} from "naive-ui";
import type { SelectOption } from "naive-ui";
import PageHeader from "@/components/kit/PageHeader.vue";
import SegmentedControl from "@/components/kit/SegmentedControl.vue";
import ProfileMark from "@/components/kit/ProfileMark.vue";
import ConfidenceMeter from "@/components/kit/ConfidenceMeter.vue";
import Chip from "@/components/kit/Chip.vue";
import AudioTestSource from "@/components/AudioTestSource.vue";
import ImageTestSource from "@/components/ImageTestSource.vue";
import VideoTestSource from "@/components/VideoTestSource.vue";
import { createVideoJob, pollJob, recognizeFile, recognizeImageUrl } from "@/api/recognize";
import { api, apiForm, ApiError } from "@/api/client";
import type {
  AppSettingsOut,
  CapabilitiesOut,
  EnrollmentOut,
  EnrollmentType,
  EntityResult,
  RecognizeResponse,
} from "@/types/api";
import { canWrite } from "@/utils/roles";
import { useAuth } from "@/composables/useAuth";
import {
  DEFAULT_VIDEO_LIMITS,
  videoModalitiesParam,
  type VideoModalityChoice,
} from "@/utils/videoClip";
import { verdictFromRecognize } from "@/utils/verdict";
import { pct } from "@/utils/confidence";
import { t } from "@/i18n";

const route = useRoute();
const router = useRouter();
const message = useMessage();
const { role } = useAuth();

const modality = ref<"audio" | "image" | "video">("audio");
const audioTestFile = ref<File | null>(null);
const imageTestFile = ref<File | null>(null);
const imageTestUrl = ref("");
const videoTestFile = ref<File | null>(null);
const creatingProfile = ref(false);
const showCreateProfile = ref(false);
const createLabel = ref("");
const createType = ref<EnrollmentType>("person");
const videoTestSourceRef = ref<InstanceType<typeof VideoTestSource> | null>(null);
const running = ref(false);
const listening = ref(false);
const jobStatus = ref<string | null>(null);
const savingSample = ref(false);
const result = ref<RecognizeResponse | null>(null);
const showOptions = ref(false);
const showDetails = ref(false);

const audioMode = ref("full");
const customMinConfidence = ref(false);
const minConfidence = ref(0.75);
const serverDefaultConfidence = ref(0.75);
const enrollmentThreshold = ref<number | null>(null);
const dryRun = ref(true);
const videoLimits = ref({ ...DEFAULT_VIDEO_LIMITS });
const resultPreviewUrl = ref<string | null>(null);
const previewNatural = ref<{ width: number; height: number } | null>(null);

const expectedLabel = computed(() => {
  const q = route.query.expect;
  return typeof q === "string" ? q : null;
});

const enrollmentIdFromQuery = computed(() => {
  const q = route.query.enrollmentId;
  return typeof q === "string" ? q : null;
});

const audioModeOptions = computed<SelectOption[]>(() => [
  { label: t("recognize.mode.full"), value: "full" },
  { label: t("recognize.mode.identify"), value: "identify" },
  { label: t("recognize.mode.gate"), value: "gate" },
]);

const modalityOptions = computed(() => [
  { value: "audio" as const, label: t("recognize.voice"), hint: t("recognize.hint.voice") },
  { value: "image" as const, label: t("recognize.photo"), hint: t("recognize.hint.photo") },
  { value: "video" as const, label: t("recognize.video"), hint: t("recognize.hint.video") },
]);

watch(modality, (next) => {
  audioTestFile.value = null;
  imageTestFile.value = null;
  imageTestUrl.value = "";
  videoTestFile.value = null;
  result.value = null;
  if (route.query.modality === next) return;
  router.replace({ query: { ...route.query, modality: next } });
});

watch(
  () => route.query.modality,
  (m) => {
    if ((m === "audio" || m === "image" || m === "video") && modality.value !== m) {
      modality.value = m;
    }
  },
);

const hasTestInput = computed(() => {
  if (modality.value === "audio") return audioTestFile.value != null || listening.value;
  if (modality.value === "image") return imageTestFile.value != null || imageTestUrl.value.trim().length > 0;
  return videoTestFile.value != null;
});

const initialModality = route.query.modality;
if (initialModality === "audio" || initialModality === "image" || initialModality === "video") {
  modality.value = initialModality;
}

const requestMinConfidence = computed(() =>
  customMinConfidence.value ? minConfidence.value : undefined,
);

const thresholdHint = computed(() => {
  if (customMinConfidence.value) {
    return t("recognize.threshold.custom");
  }
  const serverPct = Math.round(serverDefaultConfidence.value * 100);
  if (enrollmentThreshold.value != null) {
    return t("recognize.threshold.enrollment", {
      own: Math.round(enrollmentThreshold.value * 100),
      server: serverPct,
    });
  }
  return t("recognize.threshold.default", { n: serverPct });
});

const verdict = computed(() =>
  result.value
    ? verdictFromRecognize(result.value, { minConfidence: requestMinConfidence.value })
    : null,
);

async function loadThresholdContext() {
  try {
    const settings = await api<AppSettingsOut>("/v1/admin/settings");
    serverDefaultConfidence.value = settings.default_min_confidence;
    if (!customMinConfidence.value) {
      minConfidence.value = settings.default_min_confidence;
    }
  } catch {
    /* Keep the built-in 75% fallback if settings are unavailable. */
  }
  try {
    const caps = await api<CapabilitiesOut>("/v1/capabilities");
    if (caps.video_limits) {
      videoLimits.value = { ...DEFAULT_VIDEO_LIMITS, ...caps.video_limits };
    }
  } catch {
    /* Keep built-in video limits if capabilities are unavailable. */
  }
  const id = enrollmentIdFromQuery.value;
  if (!id) {
    enrollmentThreshold.value = null;
    return;
  }
  try {
    const enrollment = await api<EnrollmentOut>(`/v1/enrollments/${id}`);
    enrollmentThreshold.value = enrollment.threshold;
  } catch {
    enrollmentThreshold.value = null;
  }
}

const lastCurl = ref("");

function buildCurl(path: string, file: File, params: Record<string, string | number | boolean>) {
  const flags = Object.entries(params)
    .map(([k, v]) => `-F ${k}=${v}`)
    .join(" ");
  return `curl -sS ${path} ${flags} -F file=@${file.name}`;
}

async function runTest(opts?: { silent?: boolean }) {
  let file: File | null = null;
  if (modality.value === "audio") file = audioTestFile.value;
  else if (modality.value === "image") file = imageTestFile.value;
  else file = videoTestFile.value;
  const imageUrl = modality.value === "image" ? imageTestUrl.value.trim() : "";

  if (!file && !imageUrl) {
    if (!opts?.silent) {
      message.warning(
        modality.value === "audio"
          ? t("recognize.needAudio")
          : modality.value === "image"
            ? t("recognize.needPhoto")
            : t("recognize.needVideo"),
      );
    }
    return;
  }

  running.value = true;
  jobStatus.value = null;
  if (!opts?.silent) result.value = null;
  try {
    const params: Record<string, string | number | boolean> = {
      dry_run: dryRun.value,
      return_unknown: true,
      include_candidates: true,
    };
    if (requestMinConfidence.value != null) {
      params.min_confidence = requestMinConfidence.value;
    }
    let path = "/v1/recognize/image";
    if (modality.value === "audio") {
      path = "/v1/recognize/audio";
      params.mode = audioMode.value;
    } else if (modality.value === "video") {
      path = "/v1/recognize/video";
      const mod = videoTestSourceRef.value?.getModality() ?? "both";
      params.video_modalities = videoModalitiesParam(mod as VideoModalityChoice);
    }

    const clipSec = videoTestSourceRef.value?.getClipDuration?.() ?? 0;
    const useJob =
      modality.value === "video" && clipSec > videoLimits.value.recognize_sync_max_sec;

    if (useJob && file) {
      jobStatus.value = t("recognize.working");
      lastCurl.value = buildCurl("/v1/jobs", file, params);
      const job = await createVideoJob(file, params);
      jobStatus.value = t("recognize.stillWorking");
      result.value = await pollJob(job.id, {
        timeoutMs: (videoLimits.value.recognize_async_max_sec + 30) * 1000,
      });
    } else if (imageUrl && !file) {
      lastCurl.value = `curl -sS -X POST '/v1/recognize/image/url' -H 'Content-Type: application/json' -d '${JSON.stringify({ url: imageUrl })}'`;
      result.value = await recognizeImageUrl(imageUrl, params);
    } else if (file) {
      lastCurl.value = buildCurl(path, file, params);
      result.value = await recognizeFile<RecognizeResponse>(path, file, params);
    }
    if (result.value) setResultPreview();

    if (enrollmentIdFromQuery.value) {
      sessionStorage.setItem(`or-tested-${enrollmentIdFromQuery.value}`, "1");
    }
  } catch (e) {
    if (!opts?.silent) {
      message.error(e instanceof ApiError ? e.message : t("recognize.failed"));
    }
  } finally {
    running.value = false;
    jobStatus.value = null;
  }
}

function onListenWindow(next: File) {
  audioTestFile.value = next;
  if (running.value) return;
  void runTest({ silent: true });
}

async function attachSample(enrollmentId: string, file: File | null, imageUrl: string) {
  if (file) {
    const form = new FormData();
    form.append("files", file);
    await apiForm<EnrollmentOut>(`/v1/enrollments/${enrollmentId}/samples`, form);
    return true;
  }
  if (imageUrl) {
    await api<EnrollmentOut>(`/v1/enrollments/${enrollmentId}/samples/url`, {
      method: "POST",
      json: { url: imageUrl },
    });
    return true;
  }
  return false;
}

async function saveAsSample() {
  const id = enrollmentIdFromQuery.value ?? verdict.value?.entityId;
  const file =
    modality.value === "audio"
      ? audioTestFile.value
      : modality.value === "image"
        ? imageTestFile.value
        : videoTestFile.value;
  const imageUrl = modality.value === "image" ? imageTestUrl.value.trim() : "";
  if (!id || (!file && !imageUrl)) {
    message.warning(t("recognize.saveNeedProfile"));
    return;
  }
  savingSample.value = true;
  try {
    await attachSample(id, file, imageUrl);
    message.success(t("recognize.saved"));
  } catch (e) {
    message.error(e instanceof ApiError ? e.message : t("recognize.saveFailed"));
  } finally {
    savingSample.value = false;
  }
}

const canCreateFromResult = computed(() => {
  if (!canWrite(role.value) || !verdict.value) return false;
  return verdict.value.kind === "unknown" || verdict.value.kind === "empty";
});

function currentSampleFile(): File | null {
  if (modality.value === "audio") return audioTestFile.value;
  if (modality.value === "image") return imageTestFile.value;
  return videoTestFile.value;
}

function openCreateProfile() {
  createLabel.value = "";
  createType.value = modality.value === "audio" ? "person" : modality.value === "video" ? "person" : "person";
  showCreateProfile.value = true;
}

async function createProfileFromResult() {
  const label = createLabel.value.trim();
  if (!label) {
    message.warning(t("recognize.nameRequired"));
    return;
  }
  creatingProfile.value = true;
  try {
    const file = currentSampleFile();
    const imageUrl = modality.value === "image" ? imageTestUrl.value.trim() : "";
    const form = new FormData();
    form.append("type", createType.value);
    form.append("label", label);
    form.append("enabled", "true");
    if (file) form.append("files", file);
    const created = await apiForm<EnrollmentOut>("/v1/enrollments", form);
    let attached = Boolean(file);
    if (!attached && imageUrl) {
      try {
        await attachSample(created.id, null, imageUrl);
        attached = true;
      } catch (e) {
        message.warning(
          e instanceof ApiError
            ? t("recognize.createdPhotoFailed", { name: created.label, error: e.message })
            : t("recognize.createdAddSample", { name: created.label }),
        );
      }
    }
    showCreateProfile.value = false;
    if (attached) message.success(t("recognize.createdReady", { name: created.label }));
    else if (!imageUrl) message.success(t("recognize.createdAddSample", { name: created.label }));
    void router.push(`/enrollments/${created.id}`);
  } catch (e) {
    message.error(e instanceof ApiError ? e.message : t("recognize.createFailed"));
  } finally {
    creatingProfile.value = false;
  }
}

async function copyCurl() {
  if (!lastCurl.value) return;
  try {
    await navigator.clipboard.writeText(lastCurl.value);
    message.success(t("recognize.copied"));
  } catch {
    message.error(t("recognize.copyFailed"));
  }
}

const candidates = computed(() => {
  const list = result.value?.diagnostics?.candidates ?? [];
  return [...list].sort((a, b) => b.confidence - a.confidence);
});

const knownMatches = computed(() => {
  const list = result.value?.entities ?? [];
  return list.filter((item) => item.entity_id && item.label !== "unknown");
});

const boxedMatches = computed(() =>
  knownMatches.value.filter((item) => Array.isArray(item.bbox) && item.bbox.length === 4),
);

function setResultPreview() {
  if (resultPreviewUrl.value?.startsWith("blob:")) {
    URL.revokeObjectURL(resultPreviewUrl.value);
  }
  previewNatural.value = null;
  if (modality.value !== "image") {
    resultPreviewUrl.value = null;
    return;
  }
  if (imageTestFile.value) {
    resultPreviewUrl.value = URL.createObjectURL(imageTestFile.value);
    return;
  }
  const url = imageTestUrl.value.trim();
  resultPreviewUrl.value = url || null;
}

function onPreviewLoad(event: Event) {
  const img = event.target as HTMLImageElement;
  previewNatural.value = { width: img.naturalWidth, height: img.naturalHeight };
}

function boxStyle(entity: EntityResult): Record<string, string> {
  const box = entity.bbox;
  const natural = previewNatural.value;
  if (!box || box.length < 4 || !natural?.width || !natural.height) {
    return { display: "none" };
  }
  const longest = Math.max(natural.width, natural.height);
  const scale = longest > 1024 ? longest / 1024 : 1;
  const x1 = box[0] * scale;
  const y1 = box[1] * scale;
  const x2 = box[2] * scale;
  const y2 = box[3] * scale;
  return {
    left: `${(x1 / natural.width) * 100}%`,
    top: `${(y1 / natural.height) * 100}%`,
    width: `${((x2 - x1) / natural.width) * 100}%`,
    height: `${((y2 - y1) / natural.height) * 100}%`,
  };
}

watch(enrollmentIdFromQuery, () => {
  void loadThresholdContext();
});

onMounted(() => {
  void loadThresholdContext();
});
</script>

<template>
  <div class="or-page">
    <PageHeader
      :title="t('recognize.title')"
      :description="
        expectedLabel
          ? t('recognize.checking', { name: expectedLabel })
          : t('recognize.lead')
      "
    >
      <template #action>
        <NButton type="primary" :loading="running" :disabled="!hasTestInput || listening" @click="() => runTest()">
          {{ listening ? t("recognize.listening") : t("recognize.run") }}
        </NButton>
      </template>
    </PageHeader>

    <div class="recognize-grid">
      <section class="recognize-input or-stack">
        <SegmentedControl v-model="modality" :aria-label="t('recognize.title')" :options="modalityOptions" />

        <AudioTestSource
          v-if="modality === 'audio'"
          v-model="audioTestFile"
          @window="onListenWindow"
          @listening="listening = $event"
        />
        <ImageTestSource v-else-if="modality === 'image'" v-model="imageTestFile" v-model:url="imageTestUrl" />
        <VideoTestSource v-else ref="videoTestSourceRef" v-model="videoTestFile" />

        <div class="run-row">
          <NButton type="primary" :loading="running" :disabled="!hasTestInput || listening" @click="() => runTest()">
            {{ listening ? t("recognize.listening") : t("recognize.run") }}
          </NButton>
          <NButton quaternary @click="showOptions = !showOptions">
            {{ showOptions ? t("recognize.hideOptions") : t("recognize.options") }}
          </NButton>
        </div>

        <div v-if="showOptions" class="or-surface or-surface--sm">
          <NForm label-placement="top">
            <NFormItem v-if="modality === 'audio'" :label="t('recognize.audioMode')">
              <NSelect v-model:value="audioMode" :options="audioModeOptions" />
            </NFormItem>
            <NFormItem :label="t('recognize.customMin')">
              <NSwitch v-model:value="customMinConfidence" />
            </NFormItem>
            <p class="or-muted or-small">{{ thresholdHint }}</p>
            <NFormItem
              v-if="customMinConfidence"
              :label="t('recognize.minConfidence', { n: Math.round(minConfidence * 100) })"
            >
              <NSlider v-model:value="minConfidence" :min="0.3" :max="0.99" :step="0.01" />
            </NFormItem>
            <NFormItem :label="t('recognize.practice')">
              <NSwitch v-model:value="dryRun" />
            </NFormItem>
            <p class="or-muted or-small">{{ t("recognize.practiceHint") }}</p>
          </NForm>
        </div>
      </section>

      <section class="recognize-result">
        <div v-if="!result" class="result-placeholder or-surface or-surface--md">
          <p class="or-caps">{{ t("recognize.result") }}</p>
          <p v-if="jobStatus" class="or-muted">{{ jobStatus }}</p>
          <p v-else-if="listening" class="or-muted">{{ t("recognize.listeningWait") }}</p>
          <p v-else class="or-muted">{{ t("recognize.placeholder") }}</p>
        </div>
        <div v-else class="or-stack">
          <article class="verdict or-surface or-surface--md" :class="`verdict--${verdict?.kind}`">
            <div class="verdict__who">
              <ProfileMark
                v-if="verdict?.label"
                :label="verdict.label"
                :type="verdict.type ?? undefined"
                size="lg"
              />
              <div>
                <p class="or-caps">{{ verdict?.kind === "match" ? t("recognize.matchThis") : t("recognize.verdict") }}</p>
                <h2 class="or-heading">{{ verdict?.sentence }}</h2>
              </div>
            </div>
            <ConfidenceMeter
              v-if="verdict?.confidence != null"
              :value="verdict.confidence"
              :threshold="verdict.threshold"
              size="lg"
            />
            <div class="verdict__actions">
              <NButton
                v-if="verdict?.entityId"
                text
                type="primary"
                @click="router.push(`/enrollments/${verdict.entityId}`)"
              >
                {{ t("recognize.openProfile") }}
              </NButton>
              <NButton
                v-if="verdict?.kind === 'match'"
                text
                :loading="savingSample"
                @click="saveAsSample"
              >
                {{ t("recognize.saveSample") }}
              </NButton>
              <NButton
                v-if="canCreateFromResult"
                text
                type="primary"
                @click="openCreateProfile"
              >
                {{ t("recognize.createProfile") }}
              </NButton>
              <NButton v-if="lastCurl" text @click="copyCurl">{{ t("recognize.copyCurl") }}</NButton>
            </div>
          </article>

          <div v-if="resultPreviewUrl && boxedMatches.length" class="match-preview or-surface or-surface--sm">
            <div class="match-preview__stage">
              <img
                :src="resultPreviewUrl"
                alt=""
                class="match-preview__img"
                @load="onPreviewLoad"
              />
              <div
                v-for="item in boxedMatches"
                :key="`${item.entity_id}-${item.bbox?.join(',')}`"
                class="match-preview__box"
                :style="boxStyle(item)"
              >
                <span>{{ item.label }} {{ pct(item.confidence) }}</span>
              </div>
            </div>
          </div>

          <div v-if="knownMatches.length > 1" class="or-surface or-surface--sm">
            <p class="or-caps" style="margin-bottom: 10px">{{ t("recognize.matches") }}</p>
            <ul class="cand-list">
              <li v-for="row in knownMatches" :key="`${row.entity_id}-${row.recognition_type}`">
                <ProfileMark :label="row.label" :type="row.type" size="sm" />
                <span class="cand-list__name">{{ row.label }}</span>
                <Chip tone="success">{{ pct(row.confidence) }}</Chip>
              </li>
            </ul>
          </div>

          <div v-if="candidates.length" class="or-surface or-surface--sm">
            <p class="or-caps" style="margin-bottom: 10px">{{ t("recognize.candidates") }}</p>
            <ul class="cand-list">
              <li v-for="row in candidates" :key="row.entity_id">
                <ProfileMark :label="row.label" :type="row.type" size="sm" />
                <span class="cand-list__name">{{ row.label }}</span>
                <Chip :tone="row.accepted ? 'success' : 'default'">
                  {{ row.accepted ? t("recognize.wouldMatch") : t("recognize.below") }}
                </Chip>
                <ConfidenceMeter
                  :value="row.confidence"
                  :threshold="row.threshold_used ?? requestMinConfidence"
                  size="sm"
                />
              </li>
            </ul>
          </div>

          <button type="button" class="details-toggle" @click="showDetails = !showDetails">
            {{ showDetails ? t("recognize.hideDetails") : t("recognize.details") }}
          </button>
          <div v-if="showDetails" class="or-surface or-surface--sm or-stack">
            <p v-if="result.gate" class="or-small">
              {{ t("recognize.speechCheck") }}: <strong>{{ result.gate }}</strong>
              <span v-if="result.reason"> — {{ result.reason }}</span>
            </p>
            <p v-if="result.diagnostics?.pipelines.length" class="or-small or-muted">
              {{ t("recognize.pipelines") }}: {{ result.diagnostics.pipelines.join(", ") }}
            </p>
            <p class="or-small or-muted">
              {{ result.meta.latency_ms.toFixed(0) }} ms
              <span v-if="result.meta.dry_run"> · {{ t("recognize.practiceShort") }}</span>
              <span v-if="result.meta.request_id"> · {{ result.meta.request_id }}</span>
            </p>
            <ul v-if="result.diagnostics?.notes.length" class="or-muted or-small">
              <li v-for="(note, i) in result.diagnostics.notes" :key="i">{{ note }}</li>
            </ul>
            <p v-if="result.entities.length" class="or-small or-muted">
              {{ t("recognize.apiReturned") }}
              {{ result.entities.map((e) => `${e.label} ${pct(e.confidence)}`).join(" · ") }}
            </p>
          </div>
        </div>
      </section>
    </div>

    <NAlert
      v-if="result && expectedLabel && verdict"
      :type="verdict.kind === 'match' && verdict.label?.toLowerCase() === expectedLabel.toLowerCase() ? 'success' : 'warning'"
      :bordered="false"
    >
      {{
        verdict.kind === "match" && verdict.label?.toLowerCase() === expectedLabel.toLowerCase()
          ? t("recognize.matchesName", { name: expectedLabel })
          : t("recognize.notMatchName", { name: expectedLabel })
      }}
    </NAlert>

    <NModal
      v-model:show="showCreateProfile"
      preset="card"
      :title="t('recognize.createTitle')"
      class="or-modal"
      :mask-closable="!creatingProfile"
    >
      <NForm label-placement="top">
        <NFormItem :label="t('common.name')">
          <NInput v-model:value="createLabel" placeholder="Ada" />
        </NFormItem>
        <NFormItem :label="t('recognize.type')">
          <NSelect
            v-model:value="createType"
            :options="[
              { label: t('recognize.person'), value: 'person' },
              { label: t('recognize.pet'), value: 'pet' },
              { label: t('recognize.object'), value: 'object' },
              { label: t('recognize.sound'), value: 'sound' },
            ]"
          />
        </NFormItem>
      </NForm>
      <template #footer>
        <div class="or-modal-footer">
          <NButton @click="showCreateProfile = false">{{ t("common.cancel") }}</NButton>
          <NButton type="primary" :loading="creatingProfile" @click="createProfileFromResult">
            {{ t("common.create") }}
          </NButton>
        </div>
      </template>
    </NModal>
  </div>
</template>

<style scoped>
.recognize-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: var(--or-space-6);
  align-items: start;
}

.recognize-result {
  position: sticky;
  top: var(--or-space-4);
}

.result-placeholder {
  min-height: 180px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 8px;
}

.run-row {
  display: flex;
  align-items: center;
  gap: var(--or-space-2);
}

.verdict__who {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  margin-bottom: 16px;
}

.verdict__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}

.match-preview__stage {
  position: relative;
  display: inline-block;
  max-width: 100%;
}

.match-preview__img {
  display: block;
  max-width: 100%;
  max-height: 320px;
  border-radius: var(--or-radius-sm);
}

.match-preview__box {
  position: absolute;
  border: 2px solid var(--or-accent);
  box-sizing: border-box;
  pointer-events: none;
}

.match-preview__box span {
  position: absolute;
  left: 0;
  top: 0;
  transform: translateY(-100%);
  background: var(--or-accent);
  color: var(--or-on-accent);
  font-size: 11px;
  padding: 1px 6px;
  white-space: nowrap;
}

.verdict--match {
  background: color-mix(in oklab, var(--or-success) 8%, var(--or-surface));
}

.cand-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.cand-list li {
  display: grid;
  grid-template-columns: auto 1fr auto minmax(90px, 140px);
  align-items: center;
  gap: 8px;
}

.cand-list__name {
  font-weight: 500;
}

.details-toggle {
  appearance: none;
  border: 0;
  background: none;
  color: var(--or-accent);
  font: inherit;
  font-weight: 500;
  cursor: pointer;
  padding: 0;
  text-align: left;
}

@media (max-width: 1199px) {
  .recognize-grid {
    grid-template-columns: 1fr;
  }

  .recognize-result {
    position: static;
  }
}

@media (max-width: 639px) {
  .cand-list li {
    grid-template-columns: auto 1fr;
  }
}
</style>
