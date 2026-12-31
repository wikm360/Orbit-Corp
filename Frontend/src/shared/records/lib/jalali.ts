/**
 * Shamsi calendar helpers (same 33-year leap rule and 1405/01/01 = 2026-03-21 anchor as the backend's
 * `technical_office.jalali`), used by the date input's calendar. Valid for the realistic 1300–1500 range.
 */

const ANCHOR_YEAR = 1405;
const ANCHOR_UTC = Date.UTC(2026, 2, 21);
const DAY_MS = 86_400_000;

export const JALALI_MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"];
/** Calendar columns start on Saturday. */
export const JALALI_WEEKDAYS = ["ش", "ی", "د", "س", "چ", "پ", "ج"];

export function isLeap(year: number): boolean {
  return (25 * year + 11) % 33 < 8;
}

export function monthLength(year: number, month: number): number {
  if (month <= 6) return 31;
  if (month <= 11) return 30;
  return isLeap(year) ? 30 : 29;
}

const yearLength = (year: number) => (isLeap(year) ? 366 : 365);

function dayOfYear(month: number, day: number): number {
  let total = day;
  for (let m = 1; m < month; m += 1) total += m <= 6 ? 31 : 30;
  return total;
}

/** Day offset of a shamsi date from the anchor. */
function offsetFromAnchor(year: number, month: number, day: number): number {
  let offset = dayOfYear(month, day) - 1;
  if (year >= ANCHOR_YEAR) for (let y = ANCHOR_YEAR; y < year; y += 1) offset += yearLength(y);
  else for (let y = year; y < ANCHOR_YEAR; y += 1) offset -= yearLength(y);
  return offset;
}

/** 0 = Saturday … 6 = Friday. */
export function weekdayIndex(year: number, month: number, day: number): number {
  const date = new Date(ANCHOR_UTC + offsetFromAnchor(year, month, day) * DAY_MS);
  return (date.getUTCDay() + 1) % 7;
}

export function gregorianToJalali(date: Date): { year: number; month: number; day: number } {
  let days = Math.floor((Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) - ANCHOR_UTC) / DAY_MS);
  let year = ANCHOR_YEAR;
  while (days >= yearLength(year)) {
    days -= yearLength(year);
    year += 1;
  }
  while (days < 0) {
    year -= 1;
    days += yearLength(year);
  }
  let month = 1;
  while (days >= monthLength(year, month)) {
    days -= monthLength(year, month);
    month += 1;
  }
  return { year, month, day: days + 1 };
}

export const todayJalali = () => gregorianToJalali(new Date());

export function formatJalali(year: number, month: number, day: number): string {
  return `${year}/${String(month).padStart(2, "0")}/${String(day).padStart(2, "0")}`;
}

export function parseJalali(value: string | null | undefined): { year: number; month: number; day: number } | null {
  const match = /^(\d{4})\/(\d{1,2})\/(\d{1,2})$/.exec((value ?? "").trim());
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (year < 1300 || year > 1500 || month < 1 || month > 12 || day < 1 || day > monthLength(year, month)) return null;
  return { year, month, day };
}
