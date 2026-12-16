/** Formatters of the technical-office module: Rial amounts, shamsi dates, statuses. */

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

/**
 * Short money for KPI tiles and hints: «۱۲٫۵ میلیارد ریال». `full` carries the exact figure for tooltips.
 * Tables keep the exact number (`formatNumber`) so columns stay comparable.
 */
export function formatCompactRial(value: string | number | null | undefined): { short: string; full: string } {
  const full = formatRial(value);
  if (value === null || value === undefined || value === "") return { short: "—", full };
  const amount = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(amount)) return { short: "—", full };
  const abs = Math.abs(amount);
  const unit = abs >= 1e12 ? ["همت", 1e12] : abs >= 1e9 ? ["میلیارد", 1e9] : abs >= 1e6 ? ["میلیون", 1e6] : null;
  if (!unit) return { short: full, full };
  const scaled = amount / (unit[1] as number);
  const text = scaled.toLocaleString("en-US", { maximumFractionDigits: scaled >= 100 ? 0 : 1 }).replace(".", "٫");
  return { short: `${toFa(text)} ${unit[0]} ریال`, full };
}

/** ISO timestamp → shamsi `YYYY/MM/DD` (dates are stored shamsi in this module; timestamps are Gregorian). */
export function formatJalaliDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return toFa(iso); // already a shamsi string
  return new Intl.DateTimeFormat("fa-IR", { year: "numeric", month: "2-digit", day: "2-digit" }).format(date);
}

export const CONTRACT_STATUS_LABEL: Record<string, string> = {
  active: "فعال",
  closed: "مختوم",
  cancelled: "لغو شده",
};

export const STATEMENT_TYPE_LABEL: Record<string, string> = {
  "وضعیت": "وضعیت",
  "تعدیل": "تعدیل",
  "مابه‌التفاوت": "مابه‌التفاوت",
};

export const WORKFLOW_LABEL: Record<string, string> = {
  draft: "پیش‌نویس",
  final: "تأیید نهایی",
};

export const APPROVAL_STAGE_LABEL: Record<string, string> = {
  contractor: "پیمانکار",
  consultant: "مشاور",
  employer: "کارفرما",
};

/** Front-end preview of the income math (the server always recomputes authoritatively). */
export function previewIncome(input: {
  gross: number;
  insuranceRate: number;
  goodworkRate: number;
  commitmentRate: number;
  advance: number;
  vatRate: number;
  overrides?: { insurance?: number | null; goodwork?: number | null; commitment?: number | null; vat?: number | null };
}) {
  const percent = (rate: number) => Math.round((input.gross * rate) / 100);
  const insurance = input.overrides?.insurance != null ? input.overrides.insurance : percent(input.insuranceRate);
  const goodwork = input.overrides?.goodwork != null ? input.overrides.goodwork : percent(input.goodworkRate);
  const commitment = input.overrides?.commitment != null ? input.overrides.commitment : percent(input.commitmentRate);
  const netPaid = input.gross - insurance - goodwork - commitment - input.advance;
  const vat = input.overrides?.vat != null ? input.overrides.vat : percent(input.vatRate);
  return { insurance, goodwork, commitment, netPaid, vat, netReceivable: netPaid + vat };
}

/** `YYYY/MM/DD` shamsi mask validation (years 1300–1500). */
export function isValidJalaliDate(value: string | null | undefined): boolean {
  if (!value) return true; // optional field
  const match = /^(\d{4})\/(\d{1,2})\/(\d{1,2})$/.exec(value.trim());
  if (!match) return false;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  return year >= 1300 && year <= 1500 && month >= 1 && month <= 12 && day >= 1 && day <= 31;
}
