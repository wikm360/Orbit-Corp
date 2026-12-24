"use client";

import { useState } from "react";
import { Button } from "@/shared/components/ui/Button";
import { Select } from "@/shared/components/ui/Select";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";
import type { AccessPreset, BulkResult, CapabilityInfo } from "@/shared/lib/workspaceApi";
import { Notice, Segmented } from "./ui";

/** Detail pane of the Users tab in bulk-selection mode: apply a preset, or switch one capability on/off, for everyone selected. */
export function BulkPanel({ count, presets, capabilities, busy, onPreset, onCapability, onClear }: {
  count: number; presets: AccessPreset[]; capabilities: CapabilityInfo[]; busy: boolean;
  onPreset: (presetId: string, mode: "add" | "replace") => Promise<BulkResult>;
  onCapability: (key: string, enabled: boolean) => Promise<BulkResult>;
  onClear: () => void;
}) {
  const [presetId, setPresetId] = useState("");
  const [mode, setMode] = useState<"add" | "replace">("add");
  const [capKey, setCapKey] = useState("");
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);
  const plain = capabilities.filter((c) => c.scoped_types.length === 0);

  async function run(action: () => Promise<BulkResult>) {
    try {
      const r = await action();
      const failed = r.failed?.length ?? 0;
      const skipped = r.skipped?.length ?? 0;
      setResult({ ok: failed === 0, text: `${r.updated.toLocaleString("fa-IR")} کاربر به‌روز شد${skipped ? `، ${skipped.toLocaleString("fa-IR")} نادیده گرفته شد (خودتان/مدیر ارشد)` : ""}${failed ? `، ${failed.toLocaleString("fa-IR")} ناموفق: ${r.failed!.map((f) => f.reason).slice(0, 2).join(" / ")}` : ""}.` });
    } catch (err) { setResult({ ok: false, text: friendlyErrorMessage(err, "عملیات گروهی ناموفق بود.") }); }
  }

  return <div className="ad-stack">
    <section className="ad-card">
      <div className="ad-panel-heading"><div><h2 className="ad-panel-heading__title">انتخاب گروهی</h2>
        <p className="ad-panel-heading__desc">{count === 0 ? "کاربران را از فهرست انتخاب کنید." : `${count.toLocaleString("fa-IR")} کاربر انتخاب شده است.`}</p></div>
        {count > 0 && <Button type="button" variant="ghost" size="sm" onClick={onClear}>پاک‌کردن انتخاب</Button>}</div>
      {result && <Notice tone={result.ok ? "ok" : "danger"}>{result.text}</Notice>}
    </section>
    <section className="ad-card">
      <p className="ad-section-title">اعمال قالب</p>
      {presets.length === 0 ? <p className="text-sm text-[var(--text-muted)]">ابتدا در تب «قالب‌ها» یک قالب بسازید.</p> : <div className="ad-form-row">
        <div className="ad-field ad-field--grow"><span className="ad-field__label">قالب</span><Select aria-label="قالب دسترسی" value={presetId} onValueChange={setPresetId} options={presets.map((p) => ({ value: p.id, label: p.name, description: p.description }))} placeholder="انتخاب قالب…" /></div>
        <div className="ad-field"><span className="ad-field__label">روش</span><Segmented label="روش اعمال" value={mode} onChange={setMode} options={[{ value: "add", label: "افزودن" }, { value: "replace", label: "جایگزینی" }]} /></div>
        <Button type="button" disabled={busy || count === 0 || !presetId} onClick={() => { if (mode === "replace" && !window.confirm("با «جایگزینی»، دسترسی‌های دیگر این کاربران که در قالب نیست برداشته می‌شود. ادامه می‌دهید؟")) return; void run(() => onPreset(presetId, mode)); }}>اعمال</Button>
      </div>}
    </section>
    <section className="ad-card">
      <p className="ad-section-title">روشن یا خاموش‌کردن یک دسترسی</p>
      <div className="ad-form-row">
        <div className="ad-field ad-field--grow"><span className="ad-field__label">دسترسی</span><Select aria-label="دسترسی" value={capKey} onValueChange={setCapKey} options={plain.map((c) => ({ value: c.key, label: c.label }))} placeholder="انتخاب دسترسی…" /></div>
        <Button type="button" disabled={busy || count === 0 || !capKey} onClick={() => void run(() => onCapability(capKey, true))}>روشن برای همه</Button>
        <Button type="button" variant="secondary" disabled={busy || count === 0 || !capKey} onClick={() => void run(() => onCapability(capKey, false))}>خاموش برای همه</Button>
      </div>
    </section>
  </div>;
}
