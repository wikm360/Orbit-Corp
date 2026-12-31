/** Generic formatters of the record screens: Persian digits, Rial amounts, shamsi dates. */

const FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹";

export const toFa = (value: string): string => value.replace(/\d/g, (d) => FA_DIGITS.charAt(Number(d)));

/** Persian / Arabic-Indic digits → ASCII (inputs accept both; the API only understands ASCII). */
export const fromFa = (value: string): string =>
  value.replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 0x06f0)).replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660));

/** Rial amount with thousand separators and Persian digits; `null`/garbage → «—». */
export function formatRial(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const amount = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(amount)) return "—";
  return `${toFa(amount.toLocaleString("en-US", { maximumFractionDigits: 0 }))} ریال`;
}

/** Grouped Persian digits without the unit (table cells, inputs echo). */
export function formatNumber(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const amount = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(amount)) return "—";
  return toFa(amount.toLocaleString("en-US", { maximumFractionDigits: 2 }));
}

/** Full grouped Rial amount for summaries and hints. Tables use `formatNumber` under a Rial column header. */
export function formatRialSummary(value: string | number | null | undefined): { display: string; full: string } {
  const full = formatRial(value);
  return { display: full, full };
}

/** ISO timestamp → shamsi `YYYY/MM/DD` (dates are stored shamsi in this module; timestamps are Gregorian). */
export function formatJalaliDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return toFa(iso); // already a shamsi string
  return new Intl.DateTimeFormat("fa-IR", { year: "numeric", month: "2-digit", day: "2-digit" }).format(date);
}
