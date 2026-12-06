"use client";

import { IncomesScreen } from "@/features/technical-office/screens/IncomesScreen";

export default function TechnicalOfficeIncomesPage() {
  return (
    <main className="mx-auto w-full max-w-7xl p-4 md:p-6">
      <h1 className="text-lg font-bold text-ground">دفتر فنی · ثبت درآمد</h1>
      <p className="mb-5 mt-1 text-xs text-slate-500">نامه‌های ثبت درآمد ذیل صورت‌وضعیت‌ها؛ کاربرگ PDF و تأیید نهایی از همین‌جا.</p>
      <IncomesScreen />
    </main>
  );
}
