import type { LineEffect, ReportStatus, Role } from "../types";

export const STATUS_LABELS: Record<ReportStatus, string> = {
  draft: "پیش‌نویس", processing: "در حال پردازش", awaiting_user: "منتظر پاسخ", needs_review: "نیازمند بازبینی", ready: "آماده", published: "منتشرشده", failed: "ناموفق",
};
export const STATUS_TONES: Record<ReportStatus, string> = {
  draft: "bg-slate-100 text-slate-700", processing: "bg-sky-100 text-sky-800", awaiting_user: "bg-amber-100 text-amber-800",
  needs_review: "bg-orange-100 text-orange-800", ready: "bg-emerald-100 text-emerald-800", published: "bg-teal-700 text-white", failed: "bg-red-100 text-red-700",
};
export const PERIOD_LABELS = { week: "هفتگی", month: "ماهانه" } as const;
export const ROLE_LABELS: Record<Role, string> = { supply: "تهیه", execute: "اجرا", combined: "ترکیبی", na: "نامشخص" };
export const SITE_KIND_LABELS = { road: "راهسازی", mining: "معدن", other: "سایر" } as const;

export const EFFECT_LABELS: Record<LineEffect, string> = {
  counted: "شمرده‌شده", supply_ignored: "تهیه (نادیده)", supply_only_not_counted: "فقط تهیه (شمرده نشد)", duplicate_ignored: "تکراری",
  excluded: "حذف‌شده", unmatched: "نامنطبق", nonphysical: "بدون حجم فیزیکی", unit_mismatch: "ناسازگاری واحد", no_conversion: "نیازمند پارامتر تبدیل",
  site_kind_mismatch: "نوع کارگاه نامناسب", needs_input: "نیازمند تصمیم",
};

export const GATE_LABELS: Record<string, string> = {
  pending_files: "فایل در انتظار پردازش", open_questions: "سؤال بی‌پاسخ", unconfirmed_counted: "ردیف شمرده‌شده‌ی تأییدنشده", needs_input: "گروه بدون تصمیم",
  unit_mismatch: "ناسازگاری واحد", no_conversion: "پارامتر تبدیل ناموجود", site_kind_unconfirmed: "نوع کارگاه تأییدنشده",
};
export const GATE_HINTS: Record<string, string> = {
  pending_files: "فایل‌های جدید هنوز پارس نشده‌اند؛ برای به‌روزرسانی ارقام و تحلیل‌ها دکمه‌ی «اجرای دور جدید» را بزنید.",
  open_questions: "در تب «بازبینی» به سؤال‌ها پاسخ دهید یا ردشان کنید.",
  unconfirmed_counted: "گروه‌های پیشنهادی agent را در «تأیید گروهی» تأیید یا اصلاح کنید.",
  needs_input: "برای این گروه‌ها آیتم یا دلیل حذف مشخص کنید.",
  unit_mismatch: "واحد ردیف با آیتم نمی‌خواند؛ آیتم را اصلاح یا ردیف را حذف کنید.",
  no_conversion: "پارامتر تبدیل (چگالی، ضخامت یا مقطع) را وارد کنید.",
  site_kind_unconfirmed: "نوع کارگاه را تأیید کنید.",
};
export const gateLabel = (code: string) => GATE_LABELS[code] ?? code;

export const SHEET_REASON_LABELS: Record<string, string> = {
  hidden: "شیت پنهان", planned_sheet: "شیت برنامه‌ای", expense_sheet: "شیت هزینه", not_income_sheet: "شیت درآمد نیست", layout_unknown: "چیدمان ناشناخته", planned_layout_unknown: "برنامه‌ی پیش‌بینی با چیدمان ناشناخته", unreadable_font: "متن صفحه قابل‌خواندن نیست (فونت PDF خراب)",
};
export const WARNING_LABELS: Record<string, string> = {
  period_label_mismatch: "ماه عنوان شیت با دوره‌ی واردشده نمی‌خواند", unit_missing: "ردیف بدون واحد", cached_values_missing: "مقدار فرمول‌ها ذخیره نشده است",
  unreadable_pdf_font: "متن این PDF قابل‌خواندن نیست (فونت خراب). فایل Excel همین گزارش را بدهید یا PDF را دوباره از Excel بسازید",
  budget_template_pv_spi_skipped: "قالب بودجه‌ی سالانه: فقط EV، ev، AC و CPI خوانده شد (PV و SPI در این قالب معتبر نیست)",
  excel_formula_error: "خطای فرمول در شیت اکسل پیدا شد",
  evm_total_mismatch: "مغایرت جمع ستون با ردیف «جمع» در جدول EVM",
  evm_negative_value: "مقدار منفی در جدول EVM",
  expense_machine_rows_unreadable: "ردیف‌های ماشینِ بدون عدد/تخت‌شده در شیت هزینه کنار گذاشته شدند",
  expense_month_total_missing: "«جمع کل هزینه‌ها ماه» در شیت هزینه پیدا نشد",
  expense_layout_unknown: "چیدمان جدول شیت هزینه قابل‌خواندن نبود",
  expense_parse_failed: "خواندن شیت هزینه با خطا مواجه شد",
  analytics_store_failed: "ذخیره‌ی داده‌های تحلیلی هزینه/قیمت با خطا مواجه شد",
};

export const STEP_LABELS: Record<string, string> = {
  queued: "در صف", parse: "خواندن فایل‌ها", classify: "دسته‌بندی ردیف‌ها", agent: "بررسی هوشمند", compute: "محاسبه و تجمیع", done: "پایان",
};

/** Backend error for a blocked publish: `Publish blocked: [{"code":"…","count":n}]`. Returns the causes, or null for any other message. */
export function parseGateError(message: string): { code: string; count: number }[] | null {
  const i = message.indexOf("[");
  if (!message.startsWith("Publish blocked") || i < 0) return null;
  try {
    const parsed = JSON.parse(message.slice(i));
    return Array.isArray(parsed) ? parsed.filter((c) => c && typeof c.code === "string") : null;
  } catch {
    return null;
  }
}
