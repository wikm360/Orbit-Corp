"use client";

import { useCallback, useEffect, useState } from "react";

import { budgetDashboardApi } from "../api/budgetDashboardApi";
import type { BudgetVersion } from "../types";

export function BudgetManagementPanel({ fiscalYear, onApproved }: { fiscalYear: number; onApproved: () => void }) {
  const [versions, setVersions] = useState<BudgetVersion[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setVersions(await budgetDashboardApi.budgetVersions(fiscalYear));
      setError(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "دریافت نسخه‌های بودجه ناموفق بود.");
    }
  }, [fiscalYear]);

  useEffect(() => {
    const timer = window.setTimeout(() => void refresh(), 0);
    return () => window.clearTimeout(timer);
  }, [refresh]);

  async function upload() {
    if (!file) return;
    setBusy(true);
    setMessage(null);
    setError(null);
    try {
      const created = await budgetDashboardApi.importBudget(fiscalYear, file);
      setMessage(`نسخه ${created.version_number} دریافت شد. تاریخ تصویب از خود فایل خوانده شد. کنترل جمع‌ها موفق بود؛ پس از بررسی، نسخه را تأیید کنید.`);
      setFile(null);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "بارگذاری بودجه ناموفق بود.");
    } finally {
      setBusy(false);
    }
  }

  async function approve(versionId: string) {
    setBusy(true);
    setMessage(null);
    setError(null);
    try {
      const approved = await budgetDashboardApi.approveBudget(versionId);
      setMessage(approved.status === "approved"
        ? "نسخه به‌عنوان بودجه‌ی مبنای مصوب فعال شد."
        : "نسخه‌ی اصلاحی تأیید و در سوابق ثبت شد؛ بودجه‌ی مبنای داشبورد تغییر نکرد.");
      await refresh();
      onApproved();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "تأیید بودجه ناموفق بود.");
    } finally {
      setBusy(false);
    }
  }

  async function remove(versionId: string, versionNumber: number) {
    if (!window.confirm(`نسخه ${versionNumber} حذف شود؟ این عمل قابل بازگشت نیست.`)) return;
    setBusy(true);
    setMessage(null);
    setError(null);
    try {
      await budgetDashboardApi.deleteBudget(versionId);
      setMessage(`نسخه ${versionNumber} حذف شد.`);
      await refresh();
      onApproved();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "حذف نسخه ناموفق بود.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-4">
      <h2 className="font-semibold text-slate-800">مدیریت بودجه‌ی سال مالی {fiscalYear}</h2>
      <p className="mt-1 text-xs leading-5 text-slate-500">فایل بودجه را بارگذاری کنید؛ تاریخ تصویب از جمله‌ی تصویب هیئت‌مدیره در خود فایل و سال مالی فایل هم با سال انتخاب‌شده کنترل می‌شود. اولین نسخه‌ی مصوب که پیش از شروع سال مالی تصویب شده باشد مبنای مقایسه می‌شود؛ تأیید نسخه‌های بعدی آن مبنا را عوض نمی‌کند و فقط در سوابق می‌ماند.</p>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <label className="grid gap-1 text-xs text-slate-600">
          فایل بودجه (xlsx)
          <input type="file" accept=".xlsx" onChange={(event) => setFile(event.target.files?.[0] ?? null)} className="max-w-full text-xs" />
        </label>
        <button type="button" onClick={() => void upload()} disabled={busy || !file} className="h-9 rounded-lg bg-teal-700 px-4 text-sm text-white disabled:opacity-50">بارگذاری و اعتبارسنجی</button>
      </div>
      {message && <p role="status" className="mt-3 rounded-lg bg-emerald-50 p-2 text-xs text-emerald-800">{message}</p>}
      {error && <p role="alert" className="mt-3 rounded-lg bg-red-50 p-2 text-xs text-red-700">{error}</p>}
      {versions.length > 0 && <div className="mt-4 space-y-2">
        {versions.map((version) => <div key={version.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-100 p-3 text-xs">
          <div>
            <p className="font-medium text-slate-800">نسخه {version.version_number} · {version.status === "approved" ? "بودجه‌ی مبنای مصوب" : version.status === "revised" ? "نسخه‌ی اصلاحی (مبنای مقایسه تغییر نمی‌کند)" : version.status === "draft" ? "پیش‌نویس" : "جایگزین‌شده"}</p>
            <p className="mt-1 text-slate-500">{version.source_filename} · تصویب {version.approval_date ?? "ثبت نشده"} · درآمد عملیاتی سالانه: {(version.annual_operating_revenue / 1_000_000_000).toLocaleString("fa-IR", { maximumFractionDigits: 2 })} میلیارد ریال · {version.lines.length} سرفصل</p>
            <p className="mt-1 text-slate-400">اختلاف کنترل‌های فایل (واحد: میلیون ریال): {Object.entries(version.validation.checks ?? {}).map(([key, value]) => `${key}: ${Number(value).toLocaleString("fa-IR")}`).join("، ")}</p>
          </div>
          <div className="flex gap-2">
            {version.status === "draft" && <button type="button" disabled={busy} onClick={() => void approve(version.id)} className="rounded-lg border border-teal-200 px-3 py-2 text-teal-800 disabled:opacity-50">تأیید نسخه</button>}
            <button type="button" disabled={busy} onClick={() => void remove(version.id, version.version_number)} className="rounded-lg border border-red-200 px-3 py-2 text-red-700 disabled:opacity-50">حذف</button>
          </div>
        </div>)}
      </div>}
    </section>
  );
}
