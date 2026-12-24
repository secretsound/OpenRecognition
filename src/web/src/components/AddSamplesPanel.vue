<script setup lang="ts">
import { computed, ref, watch } from "vue";
import {
  NButton,
  NButtonGroup,
  NUpload,
  NUploadDragger,
  NTag,
  NSpace,
  NIcon,
  NInput,
  useMessage,
} from "naive-ui";
import type { UploadFileInfo } from "naive-ui";
import {
  MicOutline,
  CloudUploadOutline,
  CameraOutline,
  FolderOpenOutline,
  VideocamOutline,
  ImagesOutline,
} from "@vicons/ionicons5";
import CameraCapture from "@/components/CameraCapture.vue";
import SegmentedControl from "@/components/kit/SegmentedControl.vue";
import { api, ApiError } from "@/api/client";
import type { EnrollmentOut, EnrollmentType, QualityInfo } from "@/types/api";
import { mediaConfigFor, modalitySampleCount } from "@/utils/enrollmentMedia";
import { t } from "@/i18n";

type TeachKind = "voice" | "photo" | "video";

const fileList = defineModel<UploadFileInfo[]>("fileList", { required: true });

const props = withDefaults(
  defineProps<{
    enrollmentType: EnrollmentType;
    uploading?: boolean;
    quality?: QualityInfo | null;
    chrome?: boolean;
    enrollmentId?: string;
  }>(),
  { chrome: true },
);

const emit = defineEmits<{
  upload: [];
  done: [];
  "open-voice-wizard": [];
  "open-face-wizard": [];
  "open-photo-wizard": [];
  "open-video-wizard": [];
  "url-added": [EnrollmentOut];
}>();

const message = useMessage();
const uploadMode = ref<"files" | "camera">("files");
const cameraRef = ref<InstanceType<typeof CameraCapture> | null>(null);
const sampleUrl = ref("");
const addingUrl = ref(false);

const kind = ref<TeachKind>(
  props.enrollmentType === "pet" || props.enrollmentType === "object" ? "photo" : "voice",
);

const kindOptions = computed(() => {
  if (props.enrollmentType === "person") {
    return [
      { value: "voice" as const, label: t("recognize.voice"), hint: t("teach.spoken") },
      { value: "photo" as const, label: t("recognize.photo"), hint: t("teach.facePhotos") },
      { value: "video" as const, label: t("recognize.video"), hint: t("teach.shortClip") },
    ];
  }
  if (props.enrollmentType === "sound") {
    return [
      { value: "voice" as const, label: t("recognize.sound"), hint: t("teach.audioClips") },
      { value: "video" as const, label: t("recognize.video"), hint: t("teach.shortClip") },
    ];
  }
  return [
    { value: "photo" as const, label: t("recognize.photo"), hint: t("teach.stillPhotos") },
    { value: "video" as const, label: t("recognize.video"), hint: t("teach.shortClip") },
  ];
});

const mediaConfig = computed(() => mediaConfigFor(props.enrollmentType));
const pendingCount = computed(() => fileList.value.length);

const voiceCount = computed(() => modalitySampleCount(props.quality?.modalities, "audio") ?? 0);
const photoCount = computed(() => modalitySampleCount(props.quality?.modalities, "image") ?? 0);

const accept = computed(() => {
  if (kind.value === "voice") return "audio/*,.wav,.mp3,.flac,.ogg,.m4a,.aac,.webm";
  if (kind.value === "photo") return "image/*,.jpg,.jpeg,.png,.webp";
  return "video/*,.mp4,.webm,.mov";
});

const formatTags = computed(() => {
  if (kind.value === "voice") return ["WAV", "MP3", "FLAC", "OGG"];
  if (kind.value === "photo") return ["JPEG", "PNG", "WebP"];
  return ["MP4", "WebM", "MOV"];
});

const copy = computed(() => {
  if (kind.value === "voice" && props.enrollmentType === "sound") {
    return {
      title: t("teach.soundTitle"),
      body: t("teach.soundBody"),
      guided: t("teach.soundGuided"),
      upload: t("teach.soundUpload"),
    };
  }
  if (kind.value === "voice") {
    return {
      title: voiceCount.value > 0 ? t("teach.voiceImprove") : t("teach.voiceTeach"),
      body: voiceCount.value > 0 ? t("teach.voiceImproveBody") : t("teach.voiceTeachBody"),
      guided: voiceCount.value > 0 ? t("teach.voiceMore") : t("teach.voiceStart"),
      upload: t("teach.voiceUpload"),
    };
  }
  if (kind.value === "photo" && props.enrollmentType === "person") {
    return {
      title: t("teach.faceTitle"),
      body: photoCount.value > 0 ? t("teach.faceMoreBody") : t("teach.faceBody"),
      guided: photoCount.value > 0 ? t("teach.faceMore") : t("teach.faceStart"),
      upload: t("teach.faceUpload"),
    };
  }
  if (kind.value === "photo") {
    return {
      title: props.enrollmentType === "pet" ? t("teach.petTitle") : t("teach.objectTitle"),
      body: photoCount.value > 0 ? t("teach.photoMoreBody") : mediaConfig.value.detail,
      guided: photoCount.value > 0 ? t("teach.photoMore") : t("teach.photoStart"),
      upload: t("teach.photoUpload"),
    };
  }
  return {
    title: t("teach.videoTitle"),
    body: t("teach.videoBody"),
    guided: t("teach.videoGuided"),
    upload: t("teach.videoUpload"),
  };
});

function clearFiles() {
  fileList.value = [];
  cameraRef.value?.stopCamera();
}

watch(kind, () => {
  clearFiles();
  uploadMode.value = "files";
});

function startGuided() {
  if (kind.value === "voice") emit("open-voice-wizard");
  else if (kind.value === "video") emit("open-video-wizard");
  else if (props.enrollmentType === "person") emit("open-face-wizard");
  else emit("open-photo-wizard");
}

async function addFromUrl() {
  const url = sampleUrl.value.trim();
  if (!props.enrollmentId || !url) {
    message.warning(t("teach.needUrl"));
    return;
  }
  addingUrl.value = true;
  try {
    const updated = await api<EnrollmentOut>(`/v1/enrollments/${props.enrollmentId}/samples/url`, {
      method: "POST",
      json: { url },
    });
    sampleUrl.value = "";
    message.success(t("teach.urlAdded"));
    emit("url-added", updated);
  } catch (e) {
    message.error(e instanceof ApiError ? e.message : t("teach.urlFailed"));
  } finally {
    addingUrl.value = false;
  }
}

function onCameraCapture(file: File) {
  const id = `camera-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  fileList.value = [
    ...fileList.value,
    { id, name: file.name, status: "finished", file },
  ];
  message.success(t("teach.photoQueued"));
}
</script>

<template>
  <div class="teach">
    <div v-if="chrome" class="teach__head">
      <div>
        <h2 class="or-heading">{{ t("teach.title") }}</h2>
        <p class="or-muted or-small" style="margin-top: 4px">
          {{ t("teach.lead") }}
        </p>
      </div>
      <div class="teach__head-actions">
        <NTag v-if="pendingCount > 0" round :bordered="false" type="info">
          {{ pendingCount === 1 ? t("teach.fileSelected") : t("teach.filesSelected", { n: pendingCount }) }}
        </NTag>
        <NButton quaternary @click="emit('done')">{{ t("common.done") }}</NButton>
      </div>
    </div>

    <SegmentedControl
      v-model="kind"
      :aria-label="t('teach.what')"
      :options="kindOptions"
    />

    <section class="or-surface or-surface--md teach-pane">
      <div class="teach-pane__intro">
        <div>
          <p class="or-caps">{{ copy.title }}</p>
          <p class="or-muted" style="margin-top: 6px">{{ copy.body }}</p>
        </div>
        <div class="teach-pane__counts">
          <span v-if="kind === 'voice'" class="or-muted or-small">
            {{ voiceCount === 1 ? t("teach.voiceCountOne") : t("teach.voiceCount", { n: voiceCount }) }}
          </span>
          <span v-else-if="kind === 'photo'" class="or-muted or-small">
            {{ photoCount === 1 ? t("teach.photoCountOne") : t("teach.photoCount", { n: photoCount }) }}
          </span>
        </div>
      </div>

      <NButton type="primary" @click="startGuided">
        <template #icon>
          <NIcon>
            <MicOutline v-if="kind === 'voice'" />
            <VideocamOutline v-else-if="kind === 'video'" />
            <ImagesOutline v-else />
          </NIcon>
        </template>
        {{ copy.guided }}
      </NButton>

      <p class="or-muted or-small" style="margin-top: 18px">{{ copy.upload }}</p>

      <NButtonGroup v-if="kind === 'photo'" class="upload-mode-toggle">
        <NButton
          :secondary="uploadMode === 'files'"
          :quaternary="uploadMode !== 'files'"
          size="small"
          @click="uploadMode = 'files'"
        >
          <template #icon>
            <NIcon><FolderOpenOutline /></NIcon>
          </template>
          {{ t("teach.browse") }}
        </NButton>
        <NButton
          :secondary="uploadMode === 'camera'"
          :quaternary="uploadMode !== 'camera'"
          size="small"
          @click="uploadMode = 'camera'"
        >
          <template #icon>
            <NIcon><CameraOutline /></NIcon>
          </template>
          {{ t("teach.useCamera") }}
        </NButton>
      </NButtonGroup>

      <div v-if="kind !== 'photo' || uploadMode === 'files'" class="upload-zone">
        <NUpload
          v-model:file-list="fileList"
          multiple
          directory-dnd
          :accept="accept"
          :default-upload="false"
          :show-file-list="true"
          class="samples-upload"
        >
          <NUploadDragger>
            <div class="dragger-inner">
              <NIcon size="36" :depth="3"><CloudUploadOutline /></NIcon>
              <p class="dragger-title">{{ t("teach.drop") }}</p>
              <NSpace :size="6" justify="center" class="dragger-tags">
                <NTag v-for="tag in formatTags" :key="tag" size="tiny" :bordered="false">
                  {{ tag }}
                </NTag>
              </NSpace>
            </div>
          </NUploadDragger>
        </NUpload>
      </div>

      <div v-else class="camera-zone">
        <CameraCapture
          ref="cameraRef"
          compact
          :max-height="220"
          :capture-label="t('teach.addPhoto')"
          :hint="t('teach.captureHint')"
          facing-mode="user"
          @capture="onCameraCapture"
        />
        <NUpload
          v-if="pendingCount > 0"
          v-model:file-list="fileList"
          multiple
          :show-trigger="false"
          :default-upload="false"
          class="samples-upload samples-upload--hidden-trigger"
        />
      </div>

      <div v-if="kind === 'photo' && enrollmentId" class="url-sample">
        <p class="or-muted or-small">{{ t("teach.urlLead") }}</p>
        <div class="url-sample__row">
          <NInput
            v-model:value="sampleUrl"
            placeholder="https://camera.local/snap.jpg"
            @keyup.enter="addFromUrl"
          />
          <NButton :loading="addingUrl" :disabled="!sampleUrl.trim()" @click="addFromUrl">
            {{ t("teach.addPhoto") }}
          </NButton>
        </div>
      </div>

      <div v-if="pendingCount > 0" class="upload-actions">
        <NButton quaternary size="small" :disabled="uploading" @click="clearFiles">
          {{ t("common.clear") }}
        </NButton>
        <NButton type="primary" :loading="uploading" @click="emit('upload')">
          {{ pendingCount === 1 ? t("teach.uploadOne") : t("teach.uploadN", { n: pendingCount }) }}
        </NButton>
      </div>
    </section>
  </div>
</template>

<style scoped>
.teach {
  display: flex;
  flex-direction: column;
  gap: var(--or-space-4);
}

.teach__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

.teach__head-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.teach-pane {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
}

.teach-pane__intro {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  width: 100%;
  margin-bottom: 14px;
}

.upload-mode-toggle {
  margin: 10px 0 4px;
}

.upload-zone,
.camera-zone {
  width: 100%;
  margin-top: 10px;
}

.url-sample {
  width: 100%;
  margin-top: 16px;
}

.url-sample__row {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}

.camera-zone {
  padding: 14px;
  border-radius: var(--or-radius-md);
  border: 1px solid var(--or-line);
}

.samples-upload {
  width: 100%;
}

.samples-upload :deep(.n-upload-trigger) {
  width: 100%;
}

.samples-upload--hidden-trigger :deep(.n-upload-trigger) {
  display: none;
}

.dragger-inner {
  padding: 22px 16px;
  text-align: center;
}

.dragger-title {
  margin: 8px 0 8px;
  font-weight: 500;
}

.dragger-tags {
  flex-wrap: wrap;
}

.upload-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  width: 100%;
  margin-top: 14px;
  padding-top: 14px;
  border-top: 1px solid var(--or-line);
}
</style>
