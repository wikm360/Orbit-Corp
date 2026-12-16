"use client";

/** مدیریت نگاشت «نام پروژه → کد سطح ۵» (منبع R5)؛ seed اولیه سمت سرور انجام می‌شود. */

import { useCallback, useEffect, useState } from "react";

import { dailyPaymentsApi } from "../api/dailyPaymentsApi";
import { runSoon } from "../lib/defer";
import type { ProjectCode } from "../types";
import { Dialog, inputClass, labelClass } from "./ui";

export function ProjectCodesDialog({ onClose }: { onClose: () => void }) {
  const [items, setItems] = useState<ProjectCode[]>([]);
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setItems(await dailyPaymentsApi.listProjectCodes());
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "دریافت کدها ناموفق بود");
    }
  }, []);

  useEffect(() => {
    return runSoon(() => { void load(); });
  }, [load]);

  async function create() {
    setBusy(true);
    setError(null);
    try {
      await dailyPaymentsApi.createProjectCode({ project_name: name, code });
      setName("");
      setCode("");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "ثبت ناموفق بود");
    } finally {
      setBusy(false);
    }
  }

  async function toggle(item: ProjectCode) {
    await dailyPaymentsApi.updateProjectCode(item.id, { enabled: !item.enabled }).catch(() => {});
    await load();
  }

  return (
    <Dialog title="کدهای پروژه (سطح ۵)" onClose={onClose} wide>
      <div className="mb-4 grid grid-cols-1 gap-2 md:grid-cols-[2fr_1fr_auto] md:items-end">
        <div>
          <label className={labelClass} htmlFor="dp-project-name">نام پروژه</label>
          <input id="dp-project-name" value={name} onChange={(event) => setName(event.target.value)} className={inputClass} placeholder="مثلاً سیرجان-قطروئیه" />
        </div>
        <div>
          <label className={labelClass} htmlFor="dp-project-code">کد سطح ۵</label>
          <input id="dp-project-code" dir="ltr" value={code} onChange={(event) => setCode(event.target.value)} className={`${inputClass} text-left`} placeholder="661265" />
        </div>
        <button type="button" onClick={create} disabled={busy || !name || !code} className="h-9 rounded-lg bg-teal-600 px-4 text-xs font-medium text-white transition hover:bg-teal-700 disabled:opacity-50">
          افزودن
        </button>
      </div>

      {error && <p className="mb-3 rounded-lg border border-red-200 bg-red-50 p-2 text-[11px] text-red-700">{error}</p>}

      <div className="max-h-80 overflow-y-auto rounded-xl border border-slate-100">
        <table className="w-full text-right text-xs">
          <thead className="bg-slate-50 text-[11px] text-slate-500">
            <tr>
              <th className="p-2">نام نرمال‌شده</th>
              <th className="p-2">کد</th>
              <th className="p-2">فعال</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.id} className="border-t border-slate-100">
                <td className="p-2 text-slate-700">{item.project_name_norm}</td>
                <td className="p-2 font-mono text-slate-600" dir="ltr">{item.code}</td>
                <td className="p-2">
                  <button type="button" onClick={() => toggle(item)} className={`rounded-full border px-2 py-0.5 text-[10px] ${item.enabled ? "border-emerald-200 bg-emerald-50 text-emerald-700" : "border-slate-200 bg-slate-100 text-slate-500"}`}>
                    {item.enabled ? "فعال ✓" : "غیرفعال"}
                  </button>
                </td>
              </tr>
            ))}
            {!items.length && (
              <tr><td className="p-3 text-center text-slate-400" colSpan={3}>هنوز نگاشتی ثبت نشده است.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </Dialog>
  );
}
