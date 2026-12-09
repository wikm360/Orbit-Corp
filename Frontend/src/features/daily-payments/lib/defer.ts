/** اجرای `fn` در تیک بعدی و برگرداندن تابع لغو (اصطلاح رایج مخزن برای effectهایی که داده لود می‌کنند). */
export function runSoon(fn: () => void): () => void {
  const timer = window.setTimeout(fn, 0);
  return () => window.clearTimeout(timer);
}
