/** Persian names of the backend's codes, and how a record dataset is shown. */

import { formatInt, formatQuantity } from "../../volume-reports/lib/format";
import { formatJalaliDate, toFa } from "../../volume-reports/lib/jalali";

import type { BlockStatus, Cell, CellCounts, CheckStatus, FileStatus, LabRecord } from "../types";

export type Tone = "neutral" | "mint" | "violet" | "danger";

export const FILE_STATUS: Record<FileStatus, { label: string; tone: Tone }> = {
  queued: { label: "در صف", tone: "violet" },
  processing: { label: "در حال خواندن", tone: "violet" },
  ready: { label: "خوانده شد", tone: "mint" },
  failed: { label: "ناموفق", tone: "danger" },
};

export const SHEET_KIND: Record<string, string> = {
  expense: "هزینه",
  income: "درآمد",
  evm: "ارزش کسب‌شده (EVM)",
  reference: "نرخ‌های مرجع",
  cumulative: "دفتر تجمعی",
  empty: "خالی",
  other: "ناشناخته",
};

export const BLOCK_STATUS: Record<BlockStatus, { label: string; tone: Tone }> = {
  extracted: { label: "استخراج شد", tone: "mint" },
  ignored: { label: "کنار گذاشته", tone: "neutral" },
  unknown: { label: "ناشناخته", tone: "violet" },
  failed: { label: "خطا", tone: "danger" },
};

export const CHECK_STATUS: Record<CheckStatus, { label: string; tone: Tone }> = {
  reconciled: { label: "جمع می‌خواند", tone: "mint" },
  explained: { label: "اختلاف با دلیل", tone: "violet" },
  mismatch: { label: "جمع نمی‌خواند", tone: "danger" },
  no_total: { label: "بدون جمع اعلامی", tone: "neutral" },
};

export const BLOCK_KIND: Record<string, string> = {
  title: "عنوان",
  machines: "ماشین‌آلات",
  contractors: "پیمانکاران",
  contractor_detail: "ریز پیمانکاران",
  materials: "مصالح",
  consumables: "مواد مصرفی",
  sales: "فروش",
  labor: "نیروی انسانی",
  running: "هزینه‌ی جاری",
  totals: "جمع‌ها",
  evm: "جدول EVM",
  income_lines: "ردیف‌های درآمد",
  income_totals: "جمع‌های درآمد",
  income_vs_expense: "درآمد در برابر هزینه",
  fiscal_months: "درآمد ماه‌های سال مالی",
  reference_rates: "نرخ‌های مرجع",
  hidden_rows: "ردیف‌های مخفی",
  hidden_sheet: "شیت مخفی",
  cumulative_log: "دفتر تجمعی",
  unknown: "بدون تشخیص",
};

export const WARNING: Record<string, string> = {
  active_header_inferred: "ستون «فعال» عنوان نداشت و از روی محتوا تشخیص داده شد",
  contractor_header_missing: "بخش پیمانکاران سرستون ندارد",
  income_header_unreadable: "ستون مقدار یا بهای واحد پیدا نشد",
  truncated: "شیت بزرگ‌تر از سقف خواندن است",
  pdf_outside_tables: "عددهایی بیرون از جدول‌های PDF دیده شد",
  pdf_no_table: "PDF جدول مشخص ندارد؛ ستون‌ها از جای متن حدس زده شدند",
};

export const FLAG: Record<string, string> = {
  amount_mismatch: "مبلغ با مقدار × نرخ نمی‌خواند",
  cpi_mismatch: "CPI با EV ÷ AC نمی‌خواند",
  no_name: "بدون نام",
  no_status: "بدون وضعیت",
  no_unit_rate: "بدون نرخ",
  paid_exceeds_recorded: "ساعت پرداختی بیش از ساعت ثبت‌شده",
  scaled_from_million_rial: "از میلیون ریال تبدیل شد",
};

const CATEGORY: Record<string, string> = {
  work: "انجام کار", rental: "اجاره", transport: "حمل", purchase: "خرید", services: "خدمات", unknown: "نامشخص",
};

const FAMILY: Record<string, string> = {
  excavator: "بیل مکانیکی", loader: "لودر", grader: "گریدر", roller: "غلتک", dozer: "بولدوزر", paver: "فینیشر",
  truck: "کامیون و کمپرسی", tanker: "تانکر", mixer: "تراک میکسر", crane: "جرثقیل و لیفتراک", generator: "ژنراتور",
  compressor: "کمپرسور", pump: "پمپ", crusher: "سنگ‌شکن", batching: "بچینگ", asphalt_plant: "کارخانه آسفالت",
  drilling: "حفاری", vehicle: "خودرو", other: "سایر",
};

const COST_KIND: Record<string, string> = {
  materials: "مصالح", consumables: "مواد مصرفی", running: "جاری", labor: "نیروی انسانی", sales: "فروش",
};

const TOTAL_KIND: Record<string, string> = {
  period: "جمع دوره", project_to_date: "از ابتدای پروژه", year_to_date: "از ابتدای سال", month_to_date: "از ابتدای ماه",
  machines: "جمع ماشین‌آلات", contractors: "جمع پیمانکاران", materials: "جمع مصالح", labor: "جمع نیروی انسانی", running: "جمع جاری",
  cumulative_statement: "صورت‌وضعیت تجمعی", income_cumulative: "درآمد تجمعی", income_net_of_deductions: "درآمد پس از کسور",
  income_with_materials: "درآمد با مصالح", income_total: "جمع درآمد", adjustment_total: "جمع تعدیل",
  statement_without_overhead: "بدون بالاسری", statement_with_factors: "با ضرایب", material_difference: "مابه‌التفاوت مصالح",
  claims: "ادعاها", deductions: "کسور", box_income: "درآمد (کادر مقایسه)", box_expense: "هزینه (کادر مقایسه)",
  box_profit: "سود (کادر مقایسه)", fiscal_month_income: "درآمد ماه",
};

const RATE_KIND: Record<string, string> = { machine_rate: "نرخ ماشین", contractor_rate: "نرخ پیمانکار", income_front: "جبهه‌ی درآمد" };

export interface RecordColumn {
  key: string;
  title: string;
  /** `money` and `number` are decimal strings from the API; `map` translates a code. */
  type?: "money" | "number" | "map";
  map?: Record<string, string>;
}

export const DATASETS: Record<string, { label: string; columns: RecordColumn[] }> = {
  machine: {
    label: "ماشین‌آلات",
    columns: [
      { key: "name", title: "دستگاه" }, { key: "code", title: "کد" }, { key: "family", title: "گروه", type: "map", map: FAMILY },
      { key: "active", title: "فعال", type: "number" }, { key: "ready", title: "آماده", type: "number" }, { key: "broken", title: "خراب", type: "number" },
      { key: "no_driver", title: "بی‌راننده", type: "number" }, { key: "no_fuel", title: "بی‌سوخت", type: "number" },
      { key: "weather", title: "جوی", type: "number" }, { key: "commute", title: "ایاب‌وذهاب", type: "number" },
      { key: "total_hours", title: "جمع ساعت", type: "number" }, { key: "work_volume", title: "حجم کار", type: "number" },
      { key: "paid_hours", title: "ساعت پرداختی", type: "number" }, { key: "unit_rate", title: "نرخ (ریال)", type: "money" }, { key: "cost", title: "هزینه (ریال)", type: "money" },
    ],
  },
  contractor: {
    label: "پیمانکاران",
    columns: [
      { key: "contractor", title: "پیمانکار" }, { key: "description", title: "شرح" }, { key: "group_title", title: "گروه" },
      { key: "level", title: "سطح", type: "map", map: { summary: "خلاصه", detail: "ریز" } }, { key: "category", title: "نوع", type: "map", map: CATEGORY },
      { key: "location", title: "محل" }, { key: "machine_family", title: "ماشین", type: "map", map: FAMILY }, { key: "machine_count", title: "تعداد", type: "number" },
      { key: "quantity", title: "مقدار", type: "number" }, { key: "unit_rate", title: "نرخ (ریال)", type: "money" }, { key: "amount", title: "مبلغ (ریال)", type: "money" },
    ],
  },
  cost_item: {
    label: "مصالح، نیرو و جاری",
    columns: [
      { key: "kind", title: "بخش", type: "map", map: COST_KIND }, { key: "name", title: "شرح" }, { key: "unit", title: "واحد" },
      { key: "quantity", title: "مقدار / نفر", type: "number" }, { key: "unit_price", title: "بهای واحد", type: "money" }, { key: "amount", title: "مبلغ (ریال)", type: "money" },
    ],
  },
  total: {
    label: "جمع‌های اعلامی",
    columns: [
      { key: "kind", title: "نوع", type: "map", map: TOTAL_KIND }, { key: "label", title: "عبارت فایل", type: "map", map: TOTAL_KIND }, { key: "amount", title: "مبلغ (ریال)", type: "money" },
    ],
  },
  evm: {
    label: "EVM",
    columns: [
      { key: "project", title: "پروژه" }, { key: "contract_amount", title: "مبلغ قرارداد", type: "money" }, { key: "bcws", title: "BCWS", type: "money" },
      { key: "pv", title: "PV", type: "money" }, { key: "ev", title: "EV", type: "money" }, { key: "ev_net", title: "EV خالص", type: "money" },
      { key: "ac", title: "AC", type: "money" }, { key: "cpi", title: "CPI", type: "number" }, { key: "spi", title: "SPI", type: "number" },
      { key: "planned_pct", title: "درصد برنامه", type: "number" }, { key: "actual_pct", title: "درصد واقعی", type: "number" }, { key: "notes", title: "توضیحات" },
    ],
  },
  income: {
    label: "ردیف‌های درآمد",
    columns: [
      { key: "code", title: "کد" }, { key: "description", title: "شرح" }, { key: "unit", title: "واحد" }, { key: "quantity", title: "مقدار", type: "number" },
      { key: "unit_rate", title: "بهای واحد", type: "money" }, { key: "amount", title: "مبلغ (ریال)", type: "money" },
      { key: "amount_factored", title: "با ضرایب", type: "money" }, { key: "adjustment", title: "تعدیل", type: "money" },
    ],
  },
  rate: {
    label: "نرخ‌های مرجع",
    columns: [
      { key: "kind", title: "نوع", type: "map", map: RATE_KIND }, { key: "name", title: "نام" }, { key: "subject", title: "موضوع" }, { key: "unit", title: "واحد" },
      { key: "amount", title: "نرخ (ریال)", type: "money" },
    ],
  },
};

export function formatRecordValue(record: LabRecord, column: RecordColumn): string {
  const value = record[column.key];
  if (value === null || value === undefined || value === "" || Array.isArray(value)) return "—";
  if (column.type === "map") return column.map?.[String(value)] ?? String(value);
  if (column.type === "money") return formatQuantity(String(value), 0);
  if (column.type === "number") return formatQuantity(String(value), 2).replace(/٫۰۰$/, "");
  return String(value);
}

/** Only columns that carry something, so a sheet without e.g. weather hours does not show an empty column. */
export function visibleColumns(dataset: string, rows: LabRecord[]): RecordColumn[] {
  const columns = DATASETS[dataset]?.columns ?? [];
  return columns.filter((column) => rows.some((row) => row[column.key] !== null && row[column.key] !== undefined && row[column.key] !== ""));
}

export const percent = (part: number, whole: number): number | null => (whole > 0 ? Math.round((part * 100) / whole) : null);
export const formatPercent = (value: number | null): string => (value === null ? "—" : `${toFa(value)}٪`);

/** Share of the non-empty cells the reader accounted for (read or knowingly skipped). */
export const coverageRatio = (counts: Partial<CellCounts>): number | null =>
  percent((counts.extracted ?? 0) + (counts.ignored ?? 0), counts.cells ?? 0);

export function formatPeriod(start: string | null, end: string | null): string {
  if (!start) return "بدون دوره";
  return end && end !== start ? `${formatJalaliDate(start)} تا ${formatJalaliDate(end)}` : formatJalaliDate(start);
}

/** Excel column name of a 0-based index: 0 → A, 26 → AA. */
export function columnName(index: number): string {
  let name = "";
  for (let n = index + 1; n > 0; n = Math.floor((n - 1) / 26)) name = String.fromCharCode(65 + ((n - 1) % 26)) + name;
  return name;
}

export function formatCell(cell: Cell): string {
  if (cell === null || cell === undefined) return "";
  if (typeof cell === "number") {
    // Formula results carry float noise; show at most four decimals.
    return toFa(cell.toLocaleString("en-US", { maximumFractionDigits: 4 }).replace(/,/g, "٬").replace(".", "٫"));
  }
  if (typeof cell === "boolean") return cell ? "TRUE" : "FALSE";
  return cell;
}

export const countLabel = (count: number, noun: string) => `${formatInt(count)} ${noun}`;
