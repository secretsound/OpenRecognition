import type { RecognizeResponse, RecognitionLogOut } from "@/types/api";
import { pct } from "@/utils/confidence";
import { formatLogEvent, formatLogMedia, translateLogSummary, translateReason } from "@/utils/logEvent";
import { t } from "@/i18n";

export type VerdictKind = "match" | "closest" | "unknown" | "rejected" | "empty" | "event";

export interface Verdict {
  kind: VerdictKind;
  sentence: string;
  label: string | null;
  type: string | null;
  entityId: string | null;
  confidence: number | null;
  threshold: number | null;
  modality: string | null;
}

function mediaWord(
  modality: string | null | undefined,
  recognitionType?: string | null,
  entityType?: string | null,
): string {
  if (recognitionType === "sound" || entityType === "sound") {
    return t("recognize.sound").toLowerCase();
  }
  const word = formatLogMedia(modality).toLowerCase();
  return word === "—" ? t("verdict.media") : word;
}

export function verdictFromRecognize(
  result: RecognizeResponse,
  opts?: { minConfidence?: number },
): Verdict {
  const knownHit = result.entities.find(
    (e) => e.entity_id && e.label !== "unknown",
  );
  const soundHit = result.entities.find((e) => e.recognition_type === "sound_event");
  if (result.gate === "reject" && !soundHit && !knownHit) {
    const reason = translateReason(result.reason) || t("reason.notSpeech");
    let extra = "";
    if (result.scores) {
      const top = Object.entries(result.scores).sort((a, b) => b[1] - a[1])[0];
      if (top) extra = ` (${top[0]} ${pct(top[1])})`;
    }
    return {
      kind: "rejected",
      sentence: t("verdict.rejected", { reason, extra }),
      label: null,
      type: null,
      entityId: null,
      confidence: null,
      threshold: null,
      modality: "audio",
    };
  }

  const known = result.entities.filter((e) => e.label !== "unknown");
  const best = [...known].sort((a, b) => b.confidence - a.confidence)[0];
  if (best) {
    const needed = best.threshold_used ?? opts?.minConfidence ?? null;
    const neededPart = needed != null ? t("verdict.needed", { n: pct(needed) }) : "";
    return {
      kind: "match",
      sentence: t("verdict.matched", {
        name: best.label,
        media: mediaWord(best.modality, best.recognition_type, best.type),
        score: pct(best.confidence),
        needed: neededPart,
      }),
      label: best.label,
      type: best.type,
      entityId: best.entity_id,
      confidence: best.confidence,
      threshold: needed,
      modality: best.modality,
    };
  }

  const candidates = result.diagnostics?.candidates ?? [];
  const top = [...candidates].sort((a, b) => b.confidence - a.confidence)[0];
  if (top) {
    const needed = top.threshold_used ?? opts?.minConfidence ?? null;
    const neededPart = needed != null ? t("verdict.closestNeeded", { n: pct(needed) }) : "";
    return {
      kind: "closest",
      sentence: t("verdict.closest", {
        name: top.label,
        score: pct(top.confidence),
        needed: neededPart,
      }),
      label: top.label,
      type: top.type,
      entityId: top.entity_id,
      confidence: top.confidence,
      threshold: needed,
      modality: top.modality,
    };
  }

  const unknown = result.entities.find((e) => e.label === "unknown");
  if (unknown) {
    return {
      kind: "unknown",
      sentence: t("verdict.below", { score: pct(unknown.confidence) }),
      label: null,
      type: unknown.type,
      entityId: unknown.entity_id,
      confidence: unknown.confidence,
      threshold: unknown.threshold_used ?? opts?.minConfidence ?? null,
      modality: unknown.modality,
    };
  }

  return {
    kind: "empty",
    sentence: t("verdict.nothingClose"),
    label: null,
    type: null,
    entityId: null,
    confidence: null,
    threshold: opts?.minConfidence ?? null,
    modality: null,
  };
}

export function verdictFromLog(row: RecognitionLogOut): Verdict {
  const media = mediaWord(row.modality);
  if (row.event === "recognition.match") {
    const name = row.label ?? t("verdict.someone");
    const sentence =
      row.confidence != null
        ? t("verdict.matched", { name, media, score: pct(row.confidence), needed: "" })
        : t("verdict.matched", { name, media, score: "", needed: "" }).replace(" · ", "");
    return {
      kind: "match",
      sentence,
      label: row.label,
      type: null,
      entityId: row.entity_id,
      confidence: row.confidence,
      threshold: row.details?.min_confidence ?? null,
      modality: row.modality,
    };
  }
  if (row.event === "recognition.unknown") {
    return {
      kind: "unknown",
      sentence: row.label
        ? t("verdict.closestScore", {
            name: row.label,
            score: row.confidence != null ? ` ${pct(row.confidence)}` : "",
          })
        : t("verdict.nobody"),
      label: row.label,
      type: null,
      entityId: row.entity_id,
      confidence: row.confidence,
      threshold: row.details?.min_confidence ?? null,
      modality: row.modality,
    };
  }
  if (row.event === "recognition.no_match") {
    return {
      kind: "empty",
      sentence: translateLogSummary(row) || t("verdict.noMatch"),
      label: row.label,
      type: null,
      entityId: row.entity_id,
      confidence: row.confidence,
      threshold: row.details?.min_confidence ?? null,
      modality: row.modality,
    };
  }
  if (row.event === "recognition.gate_reject") {
    return {
      kind: "rejected",
      sentence: row.reason
        ? t("verdict.rejected", { reason: translateReason(row.reason), extra: "" })
        : t("verdict.notSpeech"),
      label: null,
      type: null,
      entityId: null,
      confidence: null,
      threshold: null,
      modality: row.modality,
    };
  }
  return {
    kind: "event",
    sentence: translateLogSummary(row) || formatLogEvent(row.event),
    label: row.label,
    type: null,
    entityId: row.entity_id,
    confidence: row.confidence,
    threshold: null,
    modality: row.modality,
  };
}
