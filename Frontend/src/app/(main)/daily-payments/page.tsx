"use client";

import { DailyPaymentsScreen } from "@/features/daily-payments/screens/DailyPaymentsScreen";

export default function DailyPaymentsPage() {
  return (
    <main className="mx-auto w-full max-w-7xl p-4 md:p-6">
      <h1 className="text-lg font-bold text-ground">پرداختی‌های روزانه</h1>
      <p className="mb-5 mt-1 text-xs text-slate-500">
        آپلود فایل اکسل پرداختی‌های روز، تطبیق اشخاص و پروژه‌ها، تعیین کد معین از مانده‌های راهکاران و تولید فایل سند حسابداری (یک سند واحد برای کل فایل).
      </p>
      <DailyPaymentsScreen />
    </main>
  );
}
