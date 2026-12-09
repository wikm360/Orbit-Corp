"use client";

/** ویرایش دستی یک ردیف در پیش‌نمایش: وصل کردن کد سطح ۴، پذیرش پیشنهاد هوش، شبا/شرح، تأیید تطبیق و ذخیره alias. */

import { useEffect, useState } from "react";

import { dailyPaymentsApi } from "../api/dailyPaymentsApi";
import { formatRial } from "../lib/format";
import type { DpRow } from "../types";
import { Dialog, inputClass, labelClass } from "./ui";

interface Props {
  batchId: string;
  row: DpRow;
  onClose: () => void;
  onSaved: () => void;
}

/** پاک‌سازی شبا: حذف فاصله/خط‌تیره و تبدیل ارقام فارسی؛ خالی = پاک کردن مقدار فعلی. */
function cleanSheba(value: string): string | null {
  const cleaned = value.replace(/[\s\u200c\-_.]/g, "").toUpperCase().replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)));
  return cleaned ? cleaned : null;
}

export function RowEditDialog({ batchId, row, onClose, onSaved }: Props) {
  const [level4, setLevel4] = useState(row.level4_code ?? "");
  const [matchedName, setMatchedName] = useState(row.matched_name ?? "");
  const [sheba, setSheba] = useState(row.sheba ?? "");
  const [description, setDescription] = useState(row.description ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  useEffect(() => {
    setLevel4(row.level4_code ?? "");
    setMatchedName(row.matched_name ?? "");
    setSheba(row.sheba ?? "");
    setDescription(row.description ?? "");
  }, [row]);

  const cleanedSheba = cleanSheba(sheba) ?? "";
  const shebaValid = !cleanedSheba || /^IR\d{24}$/.test(cleanedSheba);

  async function save(overrides: Record<string, unknown> = {}) {
    setBusy(true);
    setError(null);
    try {
      await dailyPaymentsApi.updateRow(batchId, row.id, {
        level4_code: level4 || null,
        matched_name: matchedName || null,
        sheba: cleanedSheba || null,
        description: description || null,
        ...overrides,
      });
      onSaved();
      onClose();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "ذخیره ناموفق بود");
    } finally {
      setBusy(false);
    }
  }

  async function acceptSuggestion() {
    if (!row.suggested_level4_code) return;
    setBusy(true);
    setError(null);
    try {
      await dailyPaymentsApi.updateRow(batchId, row.id, { accept_suggestion: true, sheba: cleanedSheba || null, description: description || null });
      onSaved();
      onClose();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "پذیرش پیشنهاد ناموفق بود");
    } finally {
      setBusy(false);
    }
  }

  async function saveAlias() {
    setBusy(true);
    setError(null);
    setInfo(null);
    try {
      const alias = await dailyPaymentsApi.saveAlias(batchId, {
        alias: row.raw_name,
        level4_code: level4,
        person_name: matchedName || row.raw_name,
      });
      setInfo(`نام مستعار «${alias.alias_norm}» ذخیره شد (استفاده‌های بعدی خودکار تطبیق می‌خورند).`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "ذخیره نام مستعار ناموفق بود");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog title={`ویرایش ردیف ${row.row_no} · ${row.raw_name}`} onClose={onClose} wide>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <div className="rounded-xl border border-slate-100 bg-slate-50 p-3 text-[11px] leading-6 text-slate-600 md:col-span-2">
          <p>پروژه: <b className="text-slate-800">{row.project_name}</b>{row.project_code ? ` (کد سطح ۵: ${row.project_code})` : " — بدون کد سطح ۵"}</p>
          <p>تاریخ: <b className="text-slate-800">{row.voucher_date}</b> · مبلغ: <b className="text-slate-800">{formatRial(row.amount)}</b></p>
          {row.suggested_name && (
            <p className="mt-1 rounded-lg border border-amber-200 bg-amber-50 p-2 text-amber-800">
              پیشنهاد هوش: <b>{row.suggested_name}</b> (کد {row.suggested_level4_code})
              <button type="button" onClick={acceptSuggestion} disabled={busy} className="mr-2 rounded-lg border border-amber-300 bg-white px-2 py-0.5 font-medium text-amber-800 transition hover:bg-amber-100 disabled:opacity-50">
                پذیرش پیشنهاد
              </button>
            </p>
          )}
        </div>

        <div>
          <label className={labelClass} htmlFor="dp-level4">کد تفصیلی سطح ۴ (شخص در راهکاران)</label>
          <input id="dp-level4" dir="ltr" value={level4} onChange={(event) => setLevel4(event.target.value)} className={`${inputClass} text-left`} placeholder="مثلاً 251001" />
        </div>
        <div>
          <label className={labelClass} htmlFor="dp-matched">نام رسمی شخص</label>
          <input id="dp-matched" value={matchedName} onChange={(event) => setMatchedName(event.target.value)} className={inputClass} />
        </div>
        <div>
          <label className={labelClass} htmlFor="dp-sheba">شماره شبا (اختیاری — IR + ۲۴ رقم)</label>
          <input id="dp-sheba" dir="ltr" value={sheba} onChange={(event) => setSheba(event.target.value)} className={`${inputClass} text-left ${!shebaValid ? "border-red-300" : ""}`} placeholder="IR..." />
          {!shebaValid && <p className="mt-1 text-[10px] text-red-600">قالب شبا معتبر نیست.</p>}
        </div>
        <div>
          <label className={labelClass} htmlFor="dp-desc">شرح دلخواه (خالی = قالب استاندارد سند)</label>
          <input id="dp-desc" value={description} onChange={(event) => setDescription(event.target.value)} className={inputClass} />
        </div>
      </div>

      {error && <p className="mt-3 rounded-lg border border-red-200 bg-red-50 p-2 text-[11px] text-red-700">{error}</p>}
      {info && <p className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 p-2 text-[11px] text-emerald-700">{info}</p>}

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <button type="button" onClick={() => save({ confirm_match: true })} disabled={busy || !shebaValid} className="h-9 rounded-lg bg-teal-600 px-4 text-xs font-medium text-white transition hover:bg-teal-700 disabled:opacity-50">
          ذخیره و تأیید تطبیق
        </button>
        <button type="button" onClick={() => save()} disabled={busy || !shebaValid} className="h-9 rounded-lg border border-slate-200 px-4 text-xs text-slate-600 transition hover:bg-slate-50 disabled:opacity-50">
          ذخیره بدون تأیید
        </button>
        <button type="button" onClick={saveAlias} disabled={busy || !level4} className="h-9 rounded-lg border border-slate-200 px-4 text-xs text-slate-600 transition hover:bg-slate-50 disabled:opacity-50" title="این نام در آینده خودکار به همین کد وصل می‌شود">
          ذخیره به‌عنوان نام مستعار
        </button>
      </div>
    </Dialog>
  );
}
