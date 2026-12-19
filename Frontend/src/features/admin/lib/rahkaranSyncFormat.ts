/** Display helpers of the Rahkaran sync card (Persian digits, Jalali dates, Tehran time). */

const faDate = new Intl.DateTimeFormat("fa-IR-u-ca-persian", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Tehran" });
/** For wall-clock values that carry no timezone (file-name stamps, DB dates): formatted as UTC so no shift is applied. */
const faWallClock = new Intl.DateTimeFormat("fa-IR-u-ca-persian", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" });
const faWallDate = new Intl.DateTimeFormat("fa-IR-u-ca-persian", { dateStyle: "medium", timeZone: "UTC" });
const faRelative = new Intl.RelativeTimeFormat("fa", { numeric: "auto" });
const faNumber = new Intl.NumberFormat("fa-IR");

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? "—" : faDate.format(date);
}

/** «۲ ساعت پیش» / «۳۰ دقیقه دیگر» relative to `now`. */
export function formatRelative(iso: string | null | undefined, now: number): string {
  if (!iso) return "";
  const diffSeconds = Math.round((new Date(iso).getTime() - now) / 1000);
  const abs = Math.abs(diffSeconds);
  if (abs < 45) return "همین حالا";
  if (abs < 3600) return faRelative.format(Math.round(diffSeconds / 60), "minute");
  if (abs < 86400) return faRelative.format(Math.round(diffSeconds / 3600), "hour");
  return faRelative.format(Math.round(diffSeconds / 86400), "day");
}

/** `YYYYMMDDHHMMSS` of a backup file name (wall-clock time of the company's SQL Server) → Jalali date and time. */
export function formatBackupStamp(stamp: string | null | undefined): string {
  const match = stamp?.match(/^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})$/);
  if (!match) return "—";
  const [, y, mo, d, h, mi, s] = match.map(Number) as number[];
  // The wall-clock components are formatted as UTC so no timezone shift is applied to them.
  return faWallClock.format(new Date(Date.UTC(y!, mo! - 1, d!, h!, mi!, s!)));
}

export function backupStampOf(fileName: string | null | undefined): string | null {
  const match = fileName?.match(/_(\d{8})_(\d{6})\.bak$/i);
  return match ? `${match[1]}${match[2]}` : null;
}

/** 86400 → «هر ۲۴ ساعت»; 3600 → «هر ۱ ساعت»; 300 → «هر ۵ دقیقه». */
export function formatInterval(seconds: number): string {
  if (seconds % 86400 === 0 && seconds >= 86400 * 2) return `هر ${faNumber.format(seconds / 86400)} روز`;
  if (seconds % 3600 === 0) return `هر ${faNumber.format(seconds / 3600)} ساعت`;
  if (seconds % 60 === 0) return `هر ${faNumber.format(seconds / 60)} دقیقه`;
  return `هر ${faNumber.format(seconds)} ثانیه`;
}

export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "—";
  if (ms < 1000) return "کمتر از ۱ ثانیه";
  const seconds = Math.round(ms / 1000);
  if (seconds < 60) return `${faNumber.format(seconds)} ثانیه`;
  const minutes = Math.floor(seconds / 60);
  return `${faNumber.format(minutes)} دقیقه و ${faNumber.format(seconds % 60)} ثانیه`;
}

export const RUN_STATUS: Record<string, { label: string; tone: "green" | "gray" | "red" | "yellow" }> = {
  restored: { label: "دیتابیس به‌روز شد", tone: "green" },
  up_to_date: { label: "نسخه‌ی جدیدی نبود", tone: "gray" },
  no_backups: { label: "فایلی روی SMB نبود", tone: "yellow" },
  running: { label: "در حال اجرا", tone: "yellow" },
  failed: { label: "ناموفق", tone: "red" },
};

/** «2026-12-12» (a Gregorian date from the accounting DB) → Jalali; anything else is returned unchanged. */
export function formatIsoDateJalali(value: string | null | undefined): string {
  const match = value?.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!match || Number(match[1]) < 1700) return value ?? "—";
  return faWallDate.format(new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]))));
}
