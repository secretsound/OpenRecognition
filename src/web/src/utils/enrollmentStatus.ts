import type { EnrollmentOut } from "@/types/api";

export type EnrollmentStatusLabel =
  | "Ready"
  | "Needs samples"
  | "Needs new samples"
  | "Needs a check"
  | "Off";

export interface EnrollmentStatus {
  label: EnrollmentStatusLabel;
  tone: "success" | "warning" | "default";
  /** @deprecated use tone */
  type: "success" | "warning" | "default";
}

type StatusSource = Pick<
  EnrollmentOut,
  "enabled" | "sample_count" | "quality" | "outdated_sample_count"
>;

export function enrollmentStatus(enrollment: StatusSource): EnrollmentStatus {
  if (!enrollment.enabled) return { label: "Off", tone: "default", type: "default" };
  if (enrollment.sample_count <= 0) {
    return { label: "Needs samples", tone: "warning", type: "warning" };
  }
  if ((enrollment.outdated_sample_count ?? 0) > 0) {
    return { label: "Needs new samples", tone: "warning", type: "warning" };
  }
  if (!enrollment.quality?.usable) {
    return { label: "Needs a check", tone: "warning", type: "warning" };
  }
  return { label: "Ready", tone: "success", type: "success" };
}

export function needsAttention(enrollment: StatusSource): boolean {
  if (!enrollment.enabled) return false;
  return (
    enrollment.sample_count <= 0 ||
    (enrollment.outdated_sample_count ?? 0) > 0 ||
    !enrollment.quality?.usable
  );
}
