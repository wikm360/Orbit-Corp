/** Persian-digit formatters for the budget dashboard (amounts arrive in Rial). */

export const toFa = (value: string): string => value.replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹".charAt(Number(d)));

/** Amount in milliard Rial (میلیارد ریال) with fa digits and up to one decimal. */
export function formatMilliard(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const milliard = value / 1e9;
  const rounded = Math.round(milliard * 10) / 10;
  const grouped = rounded.toLocaleString("en-US", { maximumFractionDigits: 1 });
  return toFa(grouped.replace(/,/g, "٬").replace(".", "٫"));
}

/** Signed change percentage between two amounts (fa digits, «٪» suffix). */
export function formatChangePct(current: number, previous: number): string | null {
  if (!previous) return null;
  const pct = ((current - previous) / Math.abs(previous)) * 100;
  const rounded = Math.round(pct * 10) / 10;
  const sign = rounded > 0 ? "+" : "";
  return toFa(`${sign}${rounded.toLocaleString("en-US", { maximumFractionDigits: 1 })}`).replace(".", "٫") + "٪";
}

/** Ratio share (0..1) → percent string, or «—» when undefined. */
export function formatSharePct(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  const rounded = Math.round(value * 1000) / 10;
  return toFa(rounded.toLocaleString("en-US", { maximumFractionDigits: 1 })).replace(".", "٫") + "٪";
}

/** A plain ratio like مطالبات/بدهی‌ها (unitless, two decimals). */
export function formatRatio(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  const rounded = Math.round(value * 100) / 100;
  return toFa(rounded.toLocaleString("en-US", { maximumFractionDigits: 2 })).replace(".", "٫");
}

/** Month names in FISCAL order (fiscal month 1 = مهر of the labeled year, 7 = فروردین of year+1). */
export const FISCAL_MONTHS = ["مهر", "آبان", "آذر", "دی", "بهمن", "اسفند", "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور"];
