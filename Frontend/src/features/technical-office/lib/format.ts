/** Formatters of the technical-office module: Rial amounts, shamsi dates, statuses. */

export { formatJalaliDate, formatNumber, formatRial, formatRialSummary, fromFa, toFa } from "@/shared/records/lib/format";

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
