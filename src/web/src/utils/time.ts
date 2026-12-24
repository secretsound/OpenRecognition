let rtf = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });

let timeZone = "UTC";
let locales: string | undefined;

/** Installation time zone used for console dates. Stored records stay in UTC. */
export function setDisplayTimeZone(zone: string) {
  const next = zone.trim();
  timeZone = next || "UTC";
}

export function setDisplayLocale(code: string) {
  locales = code.trim() || undefined;
  rtf = new Intl.RelativeTimeFormat(locales, { numeric: "auto" });
}

function stamp(options: Intl.DateTimeFormatOptions): Intl.DateTimeFormatOptions {
  return { ...options, timeZone };
}

export function parseDate(value: string | number | Date): Date | null {
  const d = value instanceof Date ? value : new Date(value);
  return Number.isNaN(d.getTime()) ? null : d;
}

/** "just now", "3 min ago", "yesterday", "Oct 12" */
export function formatRelative(value: string | number | Date, now = Date.now()): string {
  const d = parseDate(value);
  if (!d) return "—";
  const diff = (d.getTime() - now) / 1000;
  const abs = Math.abs(diff);
  if (abs < 45) return rtf.format(0, "second");
  if (abs < 3600) return rtf.format(Math.round(diff / 60), "minute");
  if (abs < 86400) return rtf.format(Math.round(diff / 3600), "hour");
  if (abs < 86400 * 7) return rtf.format(Math.round(diff / 86400), "day");
  return new Intl.DateTimeFormat(locales, stamp({
    month: "short",
    day: "numeric",
    year: d.getFullYear() === new Date(now).getFullYear() ? undefined : "numeric",
  })).format(d);
}

export function formatAbsolute(value: string | number | Date): string {
  const d = parseDate(value);
  return d ? new Intl.DateTimeFormat(locales, stamp({ dateStyle: "medium", timeStyle: "short" })).format(d) : "—";
}

export function formatPrecise(value: string | number | Date): string {
  const d = parseDate(value);
  return d ? new Intl.DateTimeFormat(locales, stamp({ dateStyle: "medium", timeStyle: "medium" })).format(d) : "—";
}

export function formatTime(value: string | number | Date): string {
  const d = parseDate(value);
  return d ? new Intl.DateTimeFormat(locales, stamp({ timeStyle: "short" })).format(d) : "—";
}

export function formatClock(value: string | number | Date): string {
  const d = parseDate(value);
  return d
    ? new Intl.DateTimeFormat(locales, stamp({ hour: "numeric", minute: "2-digit", second: "2-digit" })).format(d)
    : "—";
}

export function formatDuration(ms: number | null | undefined): string {
  if (ms == null) return "—";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  const s = ms / 1000;
  if (s < 60) return `${s.toFixed(s < 10 ? 1 : 0)} s`;
  const m = Math.floor(s / 60);
  return `${m} min ${Math.round(s % 60)} s`;
}

export function formatBytes(n: number | null | undefined): string {
  if (n == null || n <= 0) return "—";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  if (n < 1024 * 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`;
  return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}
