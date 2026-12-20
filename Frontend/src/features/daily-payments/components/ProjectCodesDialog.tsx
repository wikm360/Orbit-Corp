"use client";

/** مدیریت نگاشت «نام پروژه → کد سطح ۵» (منبع R5)؛ seed اولیه سمت سرور انجام می‌شود. */

import { useCallback, useEffect, useMemo, useState } from "react";

import { Button } from "@/shared/components/ui/Button";

import { dailyPaymentsApi } from "../api/dailyPaymentsApi";
import { runSoon } from "../lib/defer";
import { PROJECT_SOURCE_LABEL } from "../lib/format";
import type { ProjectCode } from "../types";
import { Dialog, inputClass, labelClass } from "./ui";

export function ProjectCodesDialog({ onClose }: { onClose: () => void }) {
  const [items, setItems] = useState<ProjectCode[]>([]);
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [query, setQuery] = useState("");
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

  const visible = useMemo(() => {
    const needle = query.trim();
    // «نیازمند مرور» (خودکار) اول؛ بعد بقیه به ترتیب سرور
    const filtered = needle ? items.filter((item) => item.project_name_norm.includes(needle) || item.code.includes(needle)) : items;
    return [...filtered].sort((a, b) => Number(b.source === "auto") - Number(a.source === "auto"));
  }, [items, query]);

  return (
    <Dialog title="کدهای پروژه (سطح ۵)" onClose={onClose} wide>
      <section className="dp-section" aria-label="افزودن نگاشت">
        <p className="dp-section__hint">
          هر نام پروژه‌ای که در فایل اکسل می‌آید با این فهرست (تقریبی هم) و در نبودش با قراردادهای راهکاران تطبیق داده می‌شود. نگاشت‌های «خودکار» را مرور کنید و در صورت اشتباه غیرفعال کنید.
        </p>
        <div className="grid grid-cols-1 gap-2 md:grid-cols-[2fr_1fr_auto] md:items-end">
          <div>
            <label className={labelClass} htmlFor="dp-project-name">نام پروژه</label>
            <input id="dp-project-name" value={name} onChange={(event) => setName(event.target.value)} className={inputClass} placeholder="مثلاً سیرجان-قطروئیه" />
          </div>
          <div>
            <label className={labelClass} htmlFor="dp-project-code">کد سطح ۵</label>
            <input id="dp-project-code" dir="ltr" value={code} onChange={(event) => setCode(event.target.value)} className={`${inputClass} text-left`} placeholder="661265" />
          </div>
          <Button size="sm" onClick={create} disabled={busy || !name || !code} isLoading={busy}>
            افزودن
          </Button>
        </div>
      </section>

      {error && <p className="dp-note dp-note--error" role="alert">{error}</p>}

      <div style={{ margin: "var(--sp-3) 0" }}>
        <label className={labelClass} htmlFor="dp-project-search">جستجو در نگاشت‌ها</label>
        <input id="dp-project-search" value={query} onChange={(event) => setQuery(event.target.value)} className={inputClass} placeholder="نام یا کد…" />
      </div>

      <div className="dp-listbox">
        <table className="dp-table">
          <thead>
            <tr>
              <th>نام پروژه</th>
              <th>کد</th>
              <th>منبع</th>
              <th>وضعیت</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((item) => (
              <tr key={item.id} style={item.enabled ? undefined : { opacity: 0.6 }}>
                <td>
                  <span className="dp-cellmain dp-cellmain--soft">{item.project_name_norm}</span>
                  {item.matched_title && item.matched_title !== item.project_name_norm && <span className="dp-cellsub">مچ‌شده با: {item.matched_title}</span>}
                </td>
                <td className="dp-codecell" dir="ltr">{item.code}</td>
                <td>
                  <span className={item.source === "auto" ? "dp-pill dp-pill--auto" : "dp-pill dp-pill--off"}>{PROJECT_SOURCE_LABEL[item.source] ?? item.source}</span>
                </td>
                <td>
                  <button type="button" onClick={() => toggle(item)} className={`dp-pill dp-togglebtn ${item.enabled ? "dp-pill--on" : "dp-pill--off"}`} aria-pressed={item.enabled}>
                    {item.enabled ? "فعال ✓" : "غیرفعال"}
                  </button>
                </td>
              </tr>
            ))}
            {!visible.length && (
              <tr className="dp-emptyrow">
                <td className="dp-empty-cell" colSpan={4}>{items.length ? "نتیجه‌ای یافت نشد." : "هنوز نگاشتی ثبت نشده است."}</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </Dialog>
  );
}
