import type { EnrollmentOut } from "@/types/api";
import { t } from "@/i18n";

export interface EnrollmentStatus {
  label: string;
  tone: "success" | "warning" | "default";
  /** @deprecated use tone */
  type: "success" | "warning" | "default";
}

type StatusSource = Pick<
  EnrollmentOut,
  "enabled" | "sample_count" | "quality" | "outdated_sample_count"
>;

export function enrollmentStatus(enrollment: StatusSource): EnrollmentStatus {
  if (!enrollment.enabled) return { label: t("status.off"), tone: "default", type: "default" };
  if (enrollment.sample_count <= 0) {
    return { label: t("status.needsSamples"), tone: "warning", type: "warning" };
  }
  if ((enrollment.outdated_sample_count ?? 0) > 0) {
    return { label: t("status.needsNew"), tone: "warning", type: "warning" };
  }
  if (!enrollment.quality?.usable) {
    return { label: t("status.needsCheck"), tone: "warning", type: "warning" };
  }
  return { label: t("status.ready"), tone: "success", type: "success" };
}

export function needsAttention(enrollment: StatusSource): boolean {
  if (!enrollment.enabled) return false;
  return (
    enrollment.sample_count <= 0 ||
    (enrollment.outdated_sample_count ?? 0) > 0 ||
    !enrollment.quality?.usable
  );
}
