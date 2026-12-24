import { t } from "@/i18n";
import type { RecognitionLogOut } from "@/types/api";

const EVENT_KEYS: Record<string, string> = {
  "recognition.match": "activity.match",
  "recognition.unknown": "activity.unknown",
  "recognition.no_match": "activity.noMatch",
  "recognition.gate": "activity.speechCheck",
  "recognition.gate_reject": "activity.speechRejected",
  "wyoming.transcript": "activity.transcript",
  "wyoming.blocked": "activity.blocked",
  "wyoming.empty": "activity.nothingHeard",
  "enrollment.created": "activity.created",
  "enrollment.samples_added": "activity.samplesAdded",
};

export function formatLogEvent(event: string) {
  const key = EVENT_KEYS[event];
  if (key) return t(key);
  return event.replace(/^(recognition|enrollment|wyoming)\./, "").replace(/_/g, " ");
}

export function formatLogMedia(modality: string | null | undefined) {
  if (!modality) return "—";
  if (modality === "audio") return t("recognize.voice");
  if (modality === "image") return t("recognize.photo");
  if (modality === "video") return t("recognize.video");
  if (modality === "enrollment") return t("library.title");
  return modality;
}

export function translateReason(reason: string | null | undefined): string {
  if (!reason) return "";
  if (reason === "music" || reason === "noise") return t(`reason.${reason}`);
  if (reason === "not speech" || reason === "not_speech") return t("reason.notSpeech");
  if (reason === "background_noise") return t("story.noise");
  if (reason === "unknown_or_low_confidence") return t("story.belowBar");
  if (reason === "empty_gallery") return t("story.emptyGallery");
  return reason;
}

export function translateLogSummary(row: Pick<RecognitionLogOut, "event" | "summary" | "reason">): string {
  const summary = row.summary?.trim() ?? "";
  const created = summary.match(/^Created (\w+) enrollment(?: with (\d+) sample\(s\))?$/);
  if (created) {
    const type = created[1];
    const typeLabel =
      type === "person" || type === "pet" || type === "object" || type === "sound"
        ? t(`type.${type}`).toLowerCase()
        : type;
    if (created[2] === "1") return t("activity.createdTypeSampleOne", { type: typeLabel });
    if (created[2]) return t("activity.createdTypeSamples", { type: typeLabel, n: created[2] });
    return t("activity.createdType", { type: typeLabel });
  }
  if (summary === "Added 1 sample from a web address") return t("activity.addedUrl");
  const added = summary.match(/^Added (\d+) sample\(s\)$/);
  if (added) return t("activity.addedSamples", { n: added[1] });
  if (summary === "No speaker matched the gallery") return t("activity.noSpeaker");
  if (summary === "No face/pet/object matched the gallery") return t("activity.noVisual");
  if (summary === "No match in video segment") return t("activity.noVideo");
  if (summary === "Audio gate rejected") return t("activity.gateRejected");
  const gateOnly = summary.match(/^Gate-only check: (.+)$/);
  if (gateOnly) return t("activity.gateOnly", { gate: gateOnly[1] });
  if (row.event === "recognition.gate_reject") {
    const reason = translateReason(row.reason || summary);
    return reason ? t("verdict.rejected", { reason, extra: "" }) : t("verdict.notSpeech");
  }
  return summary;
}
