/** ورودی‌های فارسی‌نویس: ارقام فارسی/عربی → لاتین و حذف جداکنندهٔ هزارگان (کاربر ممکن است مبلغ را با کیبورد فارسی بزند). */

const FA = "۰۱۲۳۴۵۶۷۸۹";
const AR = "٠١٢٣٤٥٦٧٨٩";

export function toEnDigits(value: string): string {
  return value.replace(/[۰-۹٠-٩]/g, (d) => String(FA.includes(d) ? FA.indexOf(d) : AR.indexOf(d)));
}

/** «۱٬۵۳۴٬۵۰۰٬۰۰۰» → «1534500000»؛ ورودی نامعتبر → "". */
export function parseAmountInput(value: string): string {
  const cleaned = toEnDigits(value).replace(/[,٬،\s]/g, "");
  return /^\d+(\.\d+)?$/.test(cleaned) ? cleaned : "";
}

export const DATE_PATTERN = /^\d{4}\/\d{2}\/\d{2}$/;

/** «1405/7/3» یا «۱۴۰۵-۰۷-۰۳» → «1405/07/03»؛ نامعتبر → "". */
export function parseJalaliInput(value: string): string {
  const parts = toEnDigits(value).trim().replace(/[-.]/g, "/").split("/");
  if (parts.length !== 3 || parts.some((p) => !/^\d+$/.test(p))) return "";
  const [y, m, d] = parts as [string, string, string];
  const text = `${y.padStart(4, "0")}/${m.padStart(2, "0")}/${d.padStart(2, "0")}`;
  const month = Number(m);
  const day = Number(d);
  return DATE_PATTERN.test(text) && month >= 1 && month <= 12 && day >= 1 && day <= 31 ? text : "";
}
