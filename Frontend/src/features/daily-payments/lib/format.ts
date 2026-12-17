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

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return toFa(iso);
  return new Intl.DateTimeFormat("fa-IR", { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }).format(date);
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
