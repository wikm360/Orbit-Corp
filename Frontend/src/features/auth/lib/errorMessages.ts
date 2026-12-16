import { ApiError } from "@/shared/lib/apiClient";

/** Turns backend / network errors into one short Persian sentence for the auth form. */
export function authErrorMessage(err: unknown, mode: "login" | "register"): string {
  if (err instanceof ApiError) {
    switch (err.status) {
      case 401:
        return "ایمیل یا رمز عبور درست نیست.";
      case 409:
        return "این ایمیل قبلاً ثبت شده است.";
      case 422:
        return mode === "register" ? "ایمیل معتبر و رمز عبور حداقل ۸ کاراکتری وارد کنید." : "ایمیل یا رمز عبور معتبر نیست.";
      case 429:
        return "تلاش‌های ناموفق زیاد بود؛ چند دقیقه بعد دوباره امتحان کنید.";
      default:
        if (err.status >= 500) return "سرور پاسخ نمی‌دهد؛ کمی بعد دوباره تلاش کنید.";
        return err.message || "مشکلی پیش آمد.";
    }
  }
  if (err instanceof TypeError) return "اتصال به سرور برقرار نشد.";
  return "مشکلی پیش آمد.";
}
