/** Persian-digit formatters for the budget dashboard (amounts arrive in Rial; screens show milliard Rial). */

const faNumber = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 1 });
const faInteger = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 0 });

export const toFa = (value: string | number): string => String(value).replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹".charAt(Number(d)));

/** Rial → milliard Rial with Persian digits, one decimal at most («۱۸٬۵۹۰٫۴»). Missing values render «—». */
export function formatMilliard(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return faNumber.format(Math.round((value / 1e9) * 10) / 10);
}

/** Same as formatMilliard but without decimals, for chart axes and labels. */
export function formatMilliardShort(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return faInteger.format(Math.round(value / 1e9));
}

/** Ratio share (0..1) → percent string, or «—» when undefined. */
export function formatSharePct(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${faNumber.format(Math.round(value * 1000) / 10)}٪`;
}

/** A plain ratio like دریافتنی/پرداختنی (unitless, two decimals). */
export function formatRatio(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 2 }).format(Math.round(value * 100) / 100);
}

/** Signed percentage («+۴٫۲٪» / «−۱۰٪»); the minus is a real minus sign so it survives RTL bidi. */
export function formatSignedPct(fraction: number): string {
  const rounded = Math.round(fraction * 1000) / 10;
  if (rounded === 0) return "۰٪";
  return `${rounded > 0 ? "+" : "−"}${faNumber.format(Math.abs(rounded))}٪`;
}

/** Signed milliard amount («+۱۲٫۳» / «−۴٫۵»). */
export function formatSignedMilliard(value: number): string {
  const milliard = Math.round((value / 1e9) * 10) / 10;
  if (milliard === 0) return "۰";
  return `${milliard > 0 ? "+" : "−"}${faNumber.format(Math.abs(milliard))}`;
}

export function formatCount(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return faInteger.format(Math.round(value));
}

/** «۱۴۰۵ تا ۱۴۰۶». Words (not a dash) between the years keep the order right inside RTL text. */
export function fiscalYearLabel(fiscalYear: number): string {
  return `${toFa(fiscalYear)} تا ${toFa(fiscalYear + 1)}`;
}

/** Month names in FISCAL order (fiscal month 1 = مهر of the labeled year, 7 = فروردین of year+1). */
export const FISCAL_MONTHS = ["مهر", "آبان", "آذر", "دی", "بهمن", "اسفند", "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور"];

/** Calendar (Jalali) year a fiscal month 1..12 falls in. */
export const fiscalMonthYear = (fiscalYear: number, month: number): number => (month <= 6 ? fiscalYear : fiscalYear + 1);

/**
 * Reads a number typed by a user: Persian/Arabic digits, «٬» or «,» thousand separators and «٫» as the decimal
 * mark are all accepted. Empty text is `null` (not entered); anything unreadable or negative is `invalid`.
 */
export function parseNumberInput(text: string): number | null | "invalid" {
  const normalized = text
    .replace(/[۰-۹]/g, (digit) => String(digit.charCodeAt(0) - 0x06f0))
    .replace(/[٠-٩]/g, (digit) => String(digit.charCodeAt(0) - 0x0660))
    .replace(/[٬,\s]/g, "")
    .replace(/٫/g, ".")
    .trim();
  if (normalized === "") return null;
  const value = Number(normalized);
  return Number.isFinite(value) && value >= 0 ? value : "invalid";
}

/** A number for an input box: Persian digits, «٫» decimal mark, no grouping, at most 3 decimals. */
export function formatInputNumber(value: number): string {
  return toFa(String(Math.round(value * 1000) / 1000)).replace(".", "٫");
}
