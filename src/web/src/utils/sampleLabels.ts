/** Human labels for enrollment sample metadata and flags. */

import { t } from "@/i18n";

const SOURCE_KEYS: Record<string, string> = {
  upload: "source.upload",
  url: "source.url",
  voice_wizard: "source.voiceWizard",
  face_wizard: "source.faceWizard",
  photo_wizard: "source.photoWizard",
  enrollment_create: "source.enrollmentCreate",
  match_learn: "source.matchLearn",
  unknown: "source.unknown",
};

const FLAG_KEYS: Record<string, { key: string; type: "warning" | "error" | "default" }> = {
  outdated_model: { key: "sample.oldModel", type: "warning" },
  low_fit: { key: "sample.lowFit", type: "warning" },
  poor_fit: { key: "sample.poorFit", type: "error" },
  unknown_source: { key: "sample.unknownSource", type: "default" },
};

export function sampleSourceLabel(source: string): string {
  const key = SOURCE_KEYS[source];
  return key ? t(key) : source;
}

export function sampleFlagMeta(flag: string): { label: string; type: "warning" | "error" | "default" } | null {
  const meta = FLAG_KEYS[flag];
  if (!meta) return null;
  return { label: t(meta.key), type: meta.type };
}

export function sampleDisplayLabel(sample: {
  source: string;
  source_label: string;
  original_filename?: string | null;
}): string {
  if (sample.source === "url") {
    const name = sample.original_filename || sample.source_label.replace(/^Web address:\s*/i, "");
    return t("sample.webAddress", { name });
  }
  return sample.source_label;
}

export function formatSampleDuration(ms: number | null | undefined): string {
  if (ms == null || ms <= 0) return "—";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(1)} s`;
}

export function formatSampleSize(bytes: number | null | undefined): string {
  if (bytes == null) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatFitPct(sim: number | null | undefined): string {
  if (sim == null) return "—";
  return `${Math.round(sim * 100)}%`;
}
