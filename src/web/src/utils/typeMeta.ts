import {
  CubeOutline,
  MusicalNotesOutline,
  PawOutline,
  PersonOutline,
} from "@vicons/ionicons5";
import type { EnrollmentType } from "@/types/api";
import { t } from "@/i18n";

export const typeMeta: Record<
  EnrollmentType,
  { icon: typeof PersonOutline }
> = {
  person: { icon: PersonOutline },
  pet: { icon: PawOutline },
  object: { icon: CubeOutline },
  sound: { icon: MusicalNotesOutline },
};

export function typeLabel(type: string): string {
  if (type === "person" || type === "pet" || type === "object" || type === "sound") {
    return t(`type.${type}`);
  }
  return type;
}

export function typeIcon(type: string) {
  return typeMeta[type as EnrollmentType]?.icon ?? CubeOutline;
}

export function initials(label: string): string {
  const parts = label.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}
