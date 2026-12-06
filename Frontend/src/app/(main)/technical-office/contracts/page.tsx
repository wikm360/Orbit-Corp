"use client";

import { ContractsScreen } from "@/features/technical-office/screens/ContractsScreen";

export default function TechnicalOfficeContractsPage() {
  return (
    <main className="mx-auto w-full max-w-7xl p-4 md:p-6">
      <h1 className="text-lg font-bold text-ground">دفتر فنی · قراردادها</h1>
      <p className="mb-5 mt-1 text-xs text-slate-500">قراردادهای شرکت‌های هم‌مجموعه؛ هر قرارداد می‌تواند بدون پروژهٔ Orbit ثبت شود.</p>
      <ContractsScreen />
    </main>
  );
}
