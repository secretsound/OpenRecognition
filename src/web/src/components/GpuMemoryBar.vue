<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { api } from "@/api/client";
import type { GpuDeviceMemory, GpuMemoryOut } from "@/types/api";
import Surface from "@/components/kit/Surface.vue";

const POLL_MS = 5000;

const gpu = ref<GpuMemoryOut | null>(null);
let timer: number | null = null;

const devices = computed(() => gpu.value?.devices ?? []);
const visible = computed(() => Boolean(gpu.value?.available && devices.value.length));

function memoryText(mb: number): string {
  if (mb >= 1024) {
    const gb = mb / 1024;
    return `${gb >= 10 ? Math.round(gb) : gb.toFixed(1)} GB`;
  }
  return `${Math.max(0, Math.round(mb))} MB`;
}

function widthPct(part: number, total: number): string {
  if (!total) return "0%";
  return `${Math.max(0, Math.min(100, (part / total) * 100))}%`;
}

function ariaLabel(device: GpuDeviceMemory): string {
  return [
    `${device.name} memory`,
    `loaded ${memoryText(device.loaded_mb)}`,
    `idle ${memoryText(device.idle_mb)}`,
    `other ${memoryText(device.other_mb)}`,
    `free ${memoryText(device.free_mb)}`,
  ].join(", ");
}

function idleHint(seconds: number): string {
  const minutes = Math.max(1, Math.round(seconds / 60));
  return minutes === 1
    ? "Idle means unused for 1 minute."
    : `Idle means unused for ${minutes} minutes.`;
}

async function loadGpu() {
  try {
    gpu.value = await api<GpuMemoryOut>("/v1/admin/models/gpu");
  } catch {
    /* Keep the last reading if a poll fails. */
  }
}

onMounted(() => {
  void loadGpu();
  timer = window.setInterval(() => {
    void loadGpu();
  }, POLL_MS);
});

onUnmounted(() => {
  if (timer != null) window.clearInterval(timer);
});
</script>

<template>
  <Surface v-if="visible" class="gpu-memory" padding="md">
    <div v-for="device in devices" :key="device.index" class="gpu-device">
      <div class="gpu-head">
        <div>
          <strong>GPU memory</strong>
          <p class="gpu-meta">{{ device.name }} · {{ memoryText(device.total_mb) }}</p>
        </div>
        <p class="gpu-meta">{{ memoryText(device.free_mb) }} free</p>
      </div>
      <div
        class="gpu-track"
        role="img"
        :aria-label="ariaLabel(device)"
      >
        <span
          class="gpu-seg gpu-seg--loaded"
          :style="{ width: widthPct(device.loaded_mb, device.total_mb) }"
        />
        <span
          class="gpu-seg gpu-seg--idle"
          :style="{ width: widthPct(device.idle_mb, device.total_mb) }"
        />
        <span
          class="gpu-seg gpu-seg--other"
          :style="{ width: widthPct(device.other_mb, device.total_mb) }"
        />
        <span
          class="gpu-seg gpu-seg--free"
          :style="{ width: widthPct(device.free_mb, device.total_mb) }"
        />
      </div>
      <ul class="gpu-legend">
        <li>
          <span class="gpu-swatch gpu-seg--loaded" />
          Loaded
          <strong>{{ memoryText(device.loaded_mb) }}</strong>
        </li>
        <li>
          <span class="gpu-swatch gpu-seg--idle" />
          Idle
          <strong>{{ memoryText(device.idle_mb) }}</strong>
        </li>
        <li>
          <span class="gpu-swatch gpu-seg--other" />
          Other
          <strong>{{ memoryText(device.other_mb) }}</strong>
        </li>
        <li>
          <span class="gpu-swatch gpu-seg--free" />
          Free
          <strong>{{ memoryText(device.free_mb) }}</strong>
        </li>
      </ul>
      <p v-if="gpu?.accelerator !== 'cuda'" class="gpu-hint">
        Matching is using the CPU, so these models are not in GPU memory.
      </p>
      <p v-else-if="!device.measured" class="gpu-hint">
        Model sizes are estimated because this process could not read its own GPU memory.
      </p>
      <p v-else class="gpu-hint">{{ idleHint(gpu?.idle_after_seconds ?? 300) }}</p>
      <ul v-if="device.models.length" class="gpu-models">
        <li v-for="model in device.models" :key="model.name">
          <span>{{ model.label }}</span>
          <span class="gpu-meta">
            {{ model.idle ? "Idle" : "Loaded" }}
            <template v-if="model.memory_mb"> · {{ memoryText(model.memory_mb) }}</template>
          </span>
        </li>
      </ul>
    </div>
  </Surface>
</template>

<style scoped>
.gpu-memory {
  display: flex;
  flex-direction: column;
  gap: var(--or-space-5);
}

.gpu-device {
  display: flex;
  flex-direction: column;
  gap: var(--or-space-3);
}

.gpu-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px 16px;
}

.gpu-head strong {
  font-size: 1rem;
}

.gpu-meta,
.gpu-hint {
  margin: 4px 0 0;
  color: var(--or-text-3, var(--n-text-color-3));
  font-size: 0.8125rem;
  line-height: 1.45;
}

.gpu-hint {
  margin: 0;
}

.gpu-track {
  display: flex;
  width: 100%;
  height: 14px;
  overflow: hidden;
  border-radius: var(--or-radius-full);
  background: var(--or-surface-sunken);
}

.gpu-seg {
  display: block;
  height: 100%;
  min-width: 0;
}

.gpu-seg--loaded {
  background: var(--or-accent);
}

.gpu-seg--idle {
  background: var(--or-warning);
}

.gpu-seg--other {
  background: var(--or-text-3);
}

.gpu-seg--free {
  background: color-mix(in oklab, var(--or-line) 70%, var(--or-surface-sunken));
}

.gpu-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.gpu-legend li {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--or-text-2, var(--n-text-color-2));
  font-size: 0.8125rem;
}

.gpu-legend strong {
  font-variant-numeric: tabular-nums;
  color: var(--or-text-1, var(--n-text-color));
}

.gpu-swatch {
  width: 8px;
  height: 8px;
  border-radius: 999px;
}

.gpu-models {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.gpu-models li {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 4px 12px;
  font-size: 0.875rem;
}

.gpu-models .gpu-meta {
  margin: 0;
}
</style>
