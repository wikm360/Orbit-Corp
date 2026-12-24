/** قالب‌بندی و برچسب‌های «هزینه‌های روزانه». ابزارهای عدد/تاریخ از ماژول هم‌خانوادهٔ پرداختی‌های روزانه بازاستفاده می‌شود. */

import { FLAG_LABEL as DP_FLAG_LABEL, formatDateTime, formatNumber, formatRial, toFa } from "@/features/daily-payments/lib/format";

export { formatDateTime, formatNumber, formatRial, toFa };

export const BATCH_STATUS_LABEL: Record<string, string> = {
  draft: "متن ثبت‌شده",
  analyzing: "در حال تحلیل",
  analyzed: "آمادهٔ بازبینی",
  processing: "در حال ساخت سند",
  ready: "آماده خروجی",
  failed: "ناموفق",
  cancelled: "لغو شده",
};

export const PERSON_SOURCE_LABEL: Record<string, string> = {
  alias: "نام مستعار",
  exact: "دقیق",
  fuzzy: "فازی",
  list: "از فهرست تنخواه‌دارها",
  skeleton: "تطبیق املایی",
  evidence: "شواهد سند",
  agent: "بررسی هوشمند",
  project: "فعال در پروژه",
  llm: "پیشنهاد هوش",
  manual: "دستی",
  unmatched: "ناشناس",
};

/** منبع‌هایی که خودکارند و تا تأیید کاربر «تأییدنشده» می‌مانند. */
export const NEEDS_CONFIRMATION = new Set(["fuzzy", "list", "skeleton", "evidence", "agent", "project", "llm"]);

export const EXPENSE_SOURCE_LABEL: Record<string, string> = {
  alias: "حافظهٔ تأییدشده",
  llm: "مدل",
  history: "سابقهٔ شخص",
  manual: "دستی",
};

export const FLAG_LABEL: Record<string, string> = {
  ...DP_FLAG_LABEL,
  amount_missing: "مبلغ نامشخص",
  amount_mismatch: "مبلغ با حدس مدل نمی‌خواند",
  amount_from_model: "مبلغ فقط حدس مدل",
  amount_toman_converted: "تومان ← ریال",
  date_unreadable: "تاریخ ناخوانا",
  date_inherited: "تاریخ از فاکتور مجاور",
  date_defaulted: "تاریخ امروز (گفته نشد)",
  year_assumed: "سال فرض شد",
  doc_number_invalid: "شمارهٔ سند نامعتبر",
  doc_number_ambiguous: "شمارهٔ سند: خوانش دوگانه",
  invoice_number_unverified: "شمارهٔ فاکتور تأییدنشده",
  expense_unclassified: "نوع هزینه نامشخص",
  expense_low_confidence: "نوع هزینه: حدس ضعیف",
  equipment_unresolved: "ماشین (سطح ۵) تعیین نشد",
  payee_missing: "«در وجه» گفته نشد",
  list_match: "انتخاب از فهرست تنخواه‌دارها",
  skeleton_match: "تطبیق املایی",
  agent_match: "بررسی هوشمند",
  agent_suggestion: "پیشنهاد بررسی هوشمند",
  project_agent: "پروژه: بررسی هوشمند",
  project_agent_suggestion: "پروژه: پیشنهاد بررسی هوشمند",
  project_suggested_from_history: "پروژه: پیشنهاد از سابقه",
  prepayment_applied: "پیش‌پرداخت مصرف شد",
  vendor_fuzzy_match: "فروشنده: تطبیق تقریبی",
  vendor_evidence_match: "فروشنده: از سوابق پرداخت",
  vendor_unmatched: "فروشنده در راهکاران پیدا نشد",
};

/** پرچم‌هایی که یعنی «کاربر باید کاری بکند»؛ بقیه فقط اطلاعات‌اند. */
export const ATTENTION_FLAGS = new Set([
  "person_unmatched",
  "payee_missing",
  "project_no_code",
  "project_ambiguous",
  "project_suggested",
  "project_agent_suggestion",
  "project_suggested_from_history",
  "agent_suggestion",
  "amount_missing",
  "amount_mismatch",
  "amount_from_model",
  "date_unreadable",
  "doc_number_invalid",
  "invoice_number_unverified",
  "expense_unclassified",
  "expense_low_confidence",
  "equipment_unresolved",
  "multi_moein_balance",
  "vendor_fuzzy_match",
  "vendor_evidence_match",
]);

/** «پروژه بدون کد» وقتی دلیل دقیق‌تری هست تکراری است. */
export function visibleFlags(flags: string[]): string[] {
  const specific = ["project_ambiguous", "project_suggested", "project_agent_suggestion", "project_suggested_from_history"].some((f) => flags.includes(f));
  return flags.filter((flag) => !(specific && flag === "project_no_code"));
}

/** متن هشدارهای سطح سند (از `batch.warnings`). */
export function warningText(warning: { code: string; fragments?: string[]; numbers?: string[]; entries?: number[]; voucher_date?: string; latest?: string }): string {
  switch (warning.code) {
    case "ignored_fragments":
      return `تکه‌های نادیده‌گرفته‌شده (احتمالاً صدای پس‌زمینه): ${(warning.fragments ?? []).map((f) => `«${f}»`).join("، ")}`;
    case "voucher_date_from_invoice":
      return `آخرین تاریخ سند از راهکاران خوانده نشد؛ تاریخ آخرین فاکتور (${toFa(warning.voucher_date ?? "")}) به‌عنوان تاریخ سند گذاشته شد.`;
    case "multiple_doc_numbers":
      return `چند شمارهٔ سند گفته شده (${(warning.numbers ?? []).map(toFa).join("، ")}) — آخرین، «شماره فرعی» شد.`;
    case "entries_missing_amount":
      return `مبلغ فاکتور ${(warning.entries ?? []).map((n) => toFa(String(n))).join("، ")} نامشخص است.`;
    case "date_defaulted":
      return "هیچ تاریخی گفته نشد؛ تاریخ امروز گذاشته شد.";
    default:
      return warning.code;
  }
}
