/** قالب‌بندی‌های ماژول پرداختی‌های روزانه (کپی سبک از الگوی دفتر فنی — هر feature کتابخانه‌ی محلی دارد). */

const FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹";

export const toFa = (value: string): string => value.replace(/\d/g, (d) => FA_DIGITS.charAt(Number(d)));

export function formatRial(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const amount = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(amount)) return "—";
  return `${toFa(amount.toLocaleString("en-US", { maximumFractionDigits: 0 }))} ریال`;
}

export function formatNumber(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const amount = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(amount)) return "—";
  return toFa(amount.toLocaleString("en-US", { maximumFractionDigits: 0 }));
}

/** «۱۴۰۵/۰۹/۲۹ · ۱۱:۳۰» — بدون ویرگول و با ترتیب ثابت (قالب پیش‌فرض Intl در RTL جابه‌جا نمایش داده می‌شد). */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return toFa(iso);
  const parts = new Intl.DateTimeFormat("fa-IR", { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }).formatToParts(date);
  const pick = (type: string) => parts.find((part) => part.type === type)?.value ?? "";
  return `${pick("year")}/${pick("month")}/${pick("day")} · ${pick("hour")}:${pick("minute")}`;
}

export const BATCH_STATUS_LABEL: Record<string, string> = {
  draft: "پیش‌نویس",
  processing: "در حال اجرا",
  ready: "آماده خروجی",
  failed: "ناموفق",
  cancelled: "لغو شده",
};

export const MATCH_SOURCE_LABEL: Record<string, string> = {
  alias: "نام مستعار",
  exact: "دقیق",
  fuzzy: "فازی",
  evidence: "شواهد سند",
  project: "فعال در پروژه",
  llm: "پیشنهاد هوش",
  manual: "دستی",
  unmatched: "ناشناس",
};

/** برچسب فارسی پرچم‌های خط سند (هم‌نام با flags بک‌اند). */
export const FLAG_LABEL: Record<string, string> = {
  project_fuzzy: "پروژه: تطبیق تقریبی",
  project_found: "پروژه: یافت‌شده در راهکاران",
  project_ambiguous: "پروژه: چند نامزد",
  project_suggested: "پروژه: فقط پیشنهاد",
  person_unmatched: "شخص ناشناس",
  fuzzy_match: "تطبیق فازی",
  llm_match: "پیشنهاد هوش",
  sheba_missing: "شبا خالی",
  project_no_code: "پروژه بدون کد",
  multi_moein_balance: "چند مانده",
  evidence_match: "تطبیق با شواهد سند",
  moein_split: "تقسیم معین (تسویه + پیش‌پرداخت)",
  tanhoh_moein: "حساب تنخواه‌گردان",
};

/** پرچم‌هایی که یعنی «کاربر باید کاری بکند»؛ بقیه فقط اطلاعات‌اند و کم‌رنگ نشان داده می‌شوند. */
export const ATTENTION_FLAGS = new Set([
  "person_unmatched",
  "sheba_missing",
  "project_no_code",
  "project_ambiguous",
  "project_suggested",
  "multi_moein_balance",
]);

/** «پروژه بدون کد» وقتی دلیل دقیق‌تری (چند نامزد / پیشنهاد) هست تکراری است. */
export function visibleFlags(flags: string[]): string[] {
  const specific = flags.includes("project_ambiguous") || flags.includes("project_suggested");
  return flags.filter((flag) => !(specific && flag === "project_no_code"));
}

export const PROJECT_SOURCE_LABEL: Record<string, string> = { manual: "دستی", seed: "اولیه", auto: "خودکار" };
