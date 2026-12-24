"use client";

/** مشخصات سند: تاریخ، شمارهٔ فرعی، شرح سند و پروژهٔ پیش‌فرض. تاریخ/شماره/شرح به‌طور پیش‌فرض از فاکتورها مشتق می‌شوند
 *  (تاریخ = آخرین فاکتور، شمارهٔ فرعی = شمارهٔ سند ناسین)؛ هرچه اینجا دستی بنویسید دیگر بازمحاسبه نمی‌شود، و خالی‌کردنش
 *  آن را به محاسبهٔ خودکار برمی‌گرداند. */

import { useState } from "react";

import { Button } from "@/shared/components/ui/Button";

import { dailyExpensesApi } from "../api/dailyExpensesApi";
import { parseJalaliInput } from "../lib/input";
import type { BatchDetail, BatchUpdate } from "../types";
import { Dialog, inputClass, labelClass } from "./ui";

export function VoucherEditDialog({ batch, onClose, onSaved }: { batch: BatchDetail; onClose: () => void; onSaved: () => void }) {
  const [date, setDate] = useState(batch.voucher_date ?? "");
  const [subNumber, setSubNumber] = useState(batch.sub_number ?? "");
  const [header, setHeader] = useState(batch.header_description ?? "");
  const [project, setProject] = useState(batch.default_project_name ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const dateValue = date.trim() ? parseJalaliInput(date) : "";
  const dateInvalid = date.trim() !== "" && !dateValue;
  const overridden = (field: string) => batch.overrides.includes(field);

  async function save() {
    const payload: BatchUpdate = {};
    if ((dateValue || null) !== (batch.voucher_date ?? null)) payload.voucher_date = dateValue || null;
    if ((subNumber.trim() || null) !== (batch.sub_number ?? null)) payload.sub_number = subNumber.trim() || null;
    if ((header.trim() || null) !== (batch.header_description ?? null)) payload.header_description = header.trim() || null;
    if ((project.trim() || null) !== (batch.default_project_name ?? null)) payload.default_project_name = project.trim() || null;
    if (!Object.keys(payload).length) return onClose();
    setBusy(true);
    setError(null);
    try {
      await dailyExpensesApi.update(batch.id, payload);
      onSaved();
      onClose();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "ذخیره ناموفق بود");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog title="مشخصات سند" onClose={onClose} wide>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <div>
          <label className={labelClass} htmlFor="de-v-date">تاریخ سند {overridden("voucher_date") ? "(دستی)" : "(از آخرین فاکتور)"}</label>
          <input id="de-v-date" dir="ltr" value={date} onChange={(e) => setDate(e.target.value)} className={`${inputClass} text-left ${dateInvalid ? "dp-input--invalid" : ""}`} placeholder="1405/07/21" aria-invalid={dateInvalid} />
          {dateInvalid && <p className="dp-error">قالب تاریخ معتبر نیست.</p>}
        </div>
        <div>
          <label className={labelClass} htmlFor="de-v-sub">شمارهٔ فرعی {overridden("sub_number") ? "(دستی)" : "(شمارهٔ سند ناسین)"}</label>
          <input id="de-v-sub" dir="ltr" value={subNumber} onChange={(e) => setSubNumber(e.target.value)} className={`${inputClass} text-left`} placeholder="1405004711" />
        </div>
        <div className="md:col-span-2">
          <label className={labelClass} htmlFor="de-v-header">شرح سند {overridden("header_description") ? "(دستی)" : "(ساخته‌شده از فاکتورها)"}</label>
          <textarea id="de-v-header" value={header} onChange={(e) => setHeader(e.target.value)} className="dp-input de-textarea" rows={2} />
        </div>
        <div className="md:col-span-2">
          <label className={labelClass} htmlFor="de-v-project">پروژهٔ پیش‌فرض (برای فاکتورهایی که پروژه‌شان گفته نشده؛ با «تحلیل مجدد» اعمال می‌شود)</label>
          <input id="de-v-project" value={project} onChange={(e) => setProject(e.target.value)} className={inputClass} placeholder="مثلاً زرند-سیریز" />
        </div>
      </div>
      <p className="dp-section__hint">خالی‌کردن تاریخ، شمارهٔ فرعی یا شرح، آن را دوباره به محاسبهٔ خودکار از فاکتورها برمی‌گرداند.</p>
      {error && <p className="dp-note dp-note--error" role="alert">{error}</p>}
      <div className="dp-dialog__foot">
        <Button size="sm" onClick={save} isLoading={busy} disabled={busy || dateInvalid}>
          ذخیره
        </Button>
        <Button variant="ghost" size="sm" onClick={onClose} disabled={busy}>
          انصراف
        </Button>
      </div>
    </Dialog>
  );
}
