"use client";

import { StatementsScreen } from "@/features/technical-office/screens/StatementsScreen";

export default function TechnicalOfficeStatementsPage() {
  return (
    <main className="mx-auto w-full max-w-7xl p-4 md:p-6">
      <h1 className="text-lg font-bold text-ground">دفتر فنی · صورت‌وضعیت‌ها</h1>
      <p className="mb-5 mt-1 text-xs text-slate-500">صورت‌وضعیت‌های وضعیت/تعدیل/مابه‌التفاوت با گردش تایید پیمانکار، مشاور و کارفرما.</p>
      <StatementsScreen />
    </main>
  );
}
