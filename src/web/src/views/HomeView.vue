<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { NButton, NIcon } from "naive-ui";
import { AddOutline, CheckmarkCircleOutline, CloseOutline } from "@vicons/ionicons5";
import { api, loadFailureMessage } from "@/api/client";
import type { ConsoleOverviewOut, EnrollmentOut, PresenceEntry, RecognitionLogOut } from "@/types/api";
import PageHeader from "@/components/kit/PageHeader.vue";
import ProfileMark from "@/components/kit/ProfileMark.vue";
import TimeAgo from "@/components/kit/TimeAgo.vue";
import ContentSkeleton from "@/components/kit/ContentSkeleton.vue";
import Chip from "@/components/kit/Chip.vue";
import EmptyState from "@/components/EmptyState.vue";
import StatusPill from "@/components/StatusPill.vue";
import TypeTag from "@/components/TypeTag.vue";
import { spokenText } from "@/utils/activityStory";
import { verdictFromLog } from "@/utils/verdict";
import { canAdmin, canWrite } from "@/utils/roles";
import { useAuth } from "@/composables/useAuth";
import { useEventStream } from "@/composables/useEventStream";
import { t } from "@/i18n";

const router = useRouter();
const { role } = useAuth();
const loading = ref(true);
const loadError = ref<string | null>(null);
const enrollments = ref<EnrollmentOut[]>([]);
const activity = ref<RecognitionLogOut[]>([]);
const attention = ref<EnrollmentOut[]>([]);
const readyCount = ref(0);
const modelsReady = ref(false);
const models = ref<Record<string, string>>({});
const wyomingOn = ref(false);
const wyomingAvailable = ref(false);
const wyomingListenError = ref<string | null>(null);
const webhookCount = ref(0);
const webhookErrorCount = ref(0);
const hasRecognition = ref(false);
const lastSeen = ref<PresenceEntry | null>(null);

const SETUP_DISMISS_KEY = "or-overview-setup-dismissed";

function readSetupDismissed(): boolean {
  try {
    return localStorage.getItem(SETUP_DISMISS_KEY) === "true";
  } catch {
    return false;
  }
}

const setupDismissed = ref(readSetupDismissed());

const setup = computed(() => {
  const hasModels = modelsReady.value || Object.keys(models.value).length > 0;
  const hasProfile = enrollments.value.length > 0;
  const hasTest = hasRecognition.value;
  const steps = [];
  if (canAdmin(role.value)) {
    steps.push({
      id: "models",
      title: t("overview.step.models"),
      done: hasModels,
      to: "/models",
    });
  }
  if (canWrite(role.value)) {
    steps.push({
      id: "profile",
      title: t("overview.step.profile"),
      done: hasProfile,
      to: "/enrollments/new",
    });
  }
  steps.push({
    id: "recognize",
    title: t("overview.step.recognize"),
    done: hasTest,
    to: "/test",
  });
  return steps;
});

const setupLead = computed(() => {
  const n = setup.value.length;
  if (n === 1) return t("overview.lead.one");
  if (n === 2) return t("overview.lead.two");
  return t("overview.lead.three");
});

const haLabel = computed(() => {
  if (wyomingListenError.value || webhookErrorCount.value) return t("overview.ha.needsLook");
  if (wyomingOn.value && webhookCount.value) return t("overview.ha.on");
  if (wyomingOn.value) return wyomingAvailable.value ? t("overview.ha.wyomingOn") : t("overview.ha.wyomingStarting");
  if (webhookCount.value) return t("overview.ha.webhook");
  return t("overview.ha.off");
});

const haTarget = computed(() => {
  if (webhookErrorCount.value && !wyomingOn.value) return "/integrations/webhooks";
  return "/integrations/wyoming";
});

const setupOpen = computed(() => !setupDismissed.value && setup.value.some((s) => !s.done));

function dismissSetup() {
  setupDismissed.value = true;
  try {
    localStorage.setItem(SETUP_DISMISS_KEY, "true");
  } catch {
    /* ignore */
  }
}

function timingTail(summary: string | null | undefined): string {
  if (!summary) return "";
  const mark = summary.match(/ · (audio [\d.]+s(?: · .+)?)$/);
  return mark?.[1] ?? "";
}

function spokenFromSummary(summary: string | null | undefined): string {
  if (!summary) return "";
  const quoted = summary.match(/^"([\s\S]+)"(?: · |$)/);
  return spokenText(quoted?.[1] ?? "");
}

/** Front page shows what was said, not the Wyoming packet sent to Home Assistant. */
function activitySentence(row: RecognitionLogOut): string {
  const spoken = spokenText(row.details?.transcript) || spokenFromSummary(row.summary);
  if (!spoken) return verdictFromLog(row).sentence;
  const timing = timingTail(row.summary);
  return timing ? `${spoken} · ${timing}` : spoken;
}

function applyOverview(data: ConsoleOverviewOut) {
  enrollments.value = data.enrollments;
  attention.value = data.attention;
  readyCount.value = data.ready_count;
  activity.value = data.recent_activity;
  lastSeen.value = data.last_seen;
  modelsReady.value = data.models_ready;
  models.value = data.models;
  wyomingOn.value = data.wyoming_enabled;
  wyomingAvailable.value = Boolean(data.wyoming_available);
  wyomingListenError.value = data.wyoming_listen_error ?? null;
  webhookCount.value = data.webhook_count;
  webhookErrorCount.value = data.webhook_error_count ?? 0;
  hasRecognition.value = data.has_recognition;
}

async function load() {
  loading.value = true;
  loadError.value = null;
  try {
    applyOverview(await api<ConsoleOverviewOut>("/v1/console/overview"));
  } catch (e) {
    loadError.value = loadFailureMessage(e, t("overview.loadHomeFailed"));
  } finally {
    loading.value = false;
  }
}

useEventStream((event) => {
  const log = event.log;
  if (!log || event.type !== "recognition.log") return;
  activity.value = [log, ...activity.value.filter((row) => row.id !== log.id)].slice(0, 8);
  if (log.event.startsWith("recognition.") || log.dry_run) {
    hasRecognition.value = true;
  }
  if (log.event === "recognition.match" && !log.dry_run && log.entity_id && log.label) {
    lastSeen.value = {
      enrollment_id: log.entity_id,
      label: log.label,
      type: lastSeen.value?.enrollment_id === log.entity_id ? lastSeen.value.type : "person",
      last_seen_at: log.created_at,
      last_modality: log.modality ?? lastSeen.value?.last_modality ?? "audio",
      last_camera_id: log.camera_id,
      confidence: log.confidence,
    };
    const idx = enrollments.value.findIndex((row) => row.id === log.entity_id);
    if (idx >= 0) {
      const next = { ...enrollments.value[idx], last_seen_at: log.created_at };
      enrollments.value.splice(idx, 1, next);
    }
  }
});

onMounted(load);
</script>

<template>
  <div class="or-page">
    <PageHeader
      :title="t('overview.title')"
      :description="t('overview.lead')"
    >
      <template v-if="canWrite(role)" #action>
        <NButton type="primary" @click="router.push('/enrollments/new')">
          <template #icon>
            <NIcon><AddOutline /></NIcon>
          </template>
          {{ t("common.add") }}
        </NButton>
      </template>
    </PageHeader>

    <ContentSkeleton v-if="loading" variant="detail" />
    <EmptyState
      v-else-if="loadError"
      :title="t('overview.loadFailed')"
      :description="loadError"
      :action-label="t('common.retry')"
      @action="load"
    />
    <template v-else>
      <section v-if="setupOpen" class="or-surface or-surface--md">
        <div class="setup-head">
          <div>
            <h2 class="or-heading">{{ t("overview.getStarted") }}</h2>
            <p class="or-muted or-small" style="margin-top: 6px">
              {{ setupLead }}
            </p>
          </div>
          <NButton
            quaternary
            circle
            size="small"
            :aria-label="t('overview.dismiss')"
            @click="dismissSetup"
          >
            <template #icon>
              <NIcon><CloseOutline /></NIcon>
            </template>
          </NButton>
        </div>
        <ol class="setup-list">
          <li v-for="step in setup" :key="step.id">
            <button type="button" class="setup-row" @click="router.push(step.to)">
              <NIcon
                :size="20"
                :class="step.done ? 'is-done' : 'is-todo'"
                :component="CheckmarkCircleOutline"
              />
              <span :class="{ 'is-done-label': step.done }">{{ step.title }}</span>
            </button>
          </li>
        </ol>
      </section>

      <div class="status-strip">
        <button
          type="button"
          class="status-tile"
          :class="{ 'is-static': !canAdmin(role) }"
          @click="canAdmin(role) && router.push('/models')"
        >
          <span class="or-caps">{{ t("overview.models") }}</span>
          <strong>{{ modelsReady || Object.keys(models).length ? t("overview.modelsReady") : t("overview.modelsMissing") }}</strong>
        </button>
        <button type="button" class="status-tile" @click="router.push(haTarget)">
          <span class="or-caps">{{ t("overview.ha") }}</span>
          <strong>{{ haLabel }}</strong>
        </button>
        <button type="button" class="status-tile" @click="router.push('/enrollments')">
          <span class="or-caps">{{ t("overview.library") }}</span>
          <strong>{{ t("overview.ready", { n: readyCount }) }}</strong>
          <span v-if="attention.length" class="or-muted or-small">{{ t("overview.needLook", { n: attention.length }) }}</span>
        </button>
        <button
          type="button"
          class="status-tile"
          @click="router.push(lastSeen ? `/enrollments/${lastSeen.enrollment_id}` : '/logs')"
        >
          <span class="or-caps">{{ t("overview.lastSeen") }}</span>
          <strong v-if="lastSeen">{{ lastSeen.label }}</strong>
          <strong v-else>{{ t("overview.nobody") }}</strong>
          <TimeAgo v-if="lastSeen" :value="lastSeen.last_seen_at" />
        </button>
      </div>

      <section v-if="enrollments.length === 0">
        <EmptyState
          :title="t('overview.emptyTitle')"
          :description="canWrite(role) ? t('overview.emptyWrite') : t('overview.emptyRead')"
          :action-label="canWrite(role) ? t('common.add') : undefined"
          @action="router.push('/enrollments/new')"
        />
      </section>

      <section v-else-if="attention.length" class="or-stack">
        <h2 class="or-heading">{{ t("overview.attention") }}</h2>
        <button
          v-for="row in attention"
          :key="row.id"
          type="button"
          class="or-list-card person-row"
          @click="router.push(`/enrollments/${row.id}`)"
        >
          <span class="person-row__who">
            <ProfileMark :label="row.label" :type="row.type" />
            <span class="or-list-card__title">{{ row.label }}</span>
          </span>
          <span class="or-list-card__meta">
            <TypeTag :type="row.type" />
            <StatusPill :enrollment="row" />
            <span>{{ row.sample_count === 1 ? t("overview.sampleOne") : t("overview.samples", { n: row.sample_count }) }}</span>
          </span>
        </button>
      </section>

      <section v-if="activity.length" class="or-stack">
        <div class="section-head">
          <h2 class="or-heading">{{ t("overview.recent") }}</h2>
          <NButton text type="primary" @click="router.push('/logs')">{{ t("overview.viewAll") }}</NButton>
        </div>
        <ul class="activity">
          <li v-for="row in activity" :key="row.id">
            <button
              type="button"
              class="activity__row"
              @click="router.push({ path: '/logs', query: { id: row.id } })"
            >
              <ProfileMark :label="row.label || t('overview.event')" size="sm" />
              <span class="activity__copy">
                <span>{{ activitySentence(row) }}</span>
                <span class="activity__meta">
                  <Chip v-if="row.dry_run">{{ t("common.practice") }}</Chip>
                  <TimeAgo :value="row.created_at" />
                </span>
              </span>
            </button>
          </li>
        </ul>
      </section>
    </template>
  </div>
</template>

<style scoped>
.setup-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.setup-list {
  list-style: none;
  margin: 16px 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.setup-row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 8px 0;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  cursor: pointer;
  text-align: left;
}

.is-done {
  color: var(--or-success);
}

.is-todo {
  color: var(--or-text-3);
}

.is-done-label {
  color: var(--or-text-3);
  text-decoration: line-through;
}

.status-strip {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--or-space-3);
}

.status-tile {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  padding: 16px 18px;
  border-radius: var(--or-radius-md);
  border: 1px solid var(--or-line);
  background: var(--or-surface);
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.status-tile:hover {
  border-color: var(--or-accent);
}

.status-tile.is-static {
  cursor: default;
}

.status-tile.is-static:hover {
  border-color: var(--or-line);
}

.status-tile strong {
  font-size: var(--or-text-body);
  font-weight: 600;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.person-row__who {
  display: flex;
  align-items: center;
  gap: 10px;
}

.activity {
  list-style: none;
  margin: 0;
  padding: 0;
  border: 1px solid var(--or-line);
  border-radius: var(--or-radius-md);
  background: var(--or-surface);
}

.activity__row {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  width: 100%;
  padding: 12px 14px;
  border: 0;
  border-top: 1px solid var(--or-line);
  background: none;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.activity li:first-child .activity__row {
  border-top: 0;
}

.activity__copy {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.activity__meta {
  display: flex;
  align-items: center;
  gap: 8px;
}

@media (max-width: 899px) {
  .status-strip {
    grid-template-columns: 1fr 1fr;
  }
}
</style>
