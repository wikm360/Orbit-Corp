"use client";

/** ویرایش یک فاکتور در بازبینی: اصلاح مبلغ/تاریخ/نام، وصل‌کردن شخص و پروژه، انتخاب نوع هزینه (معین)، پذیرش پیشنهادهای مدل،
 *  تأیید تطبیق، ذخیرهٔ نام مستعار و حذف. فقط فیلدهای تغییرکرده به سرور می‌رود (ارسال کد شخص یعنی «دستی و تأییدشده»). */

import { useState } from "react";

import { Button } from "@/shared/components/ui/Button";

import { dailyExpensesApi } from "../api/dailyExpensesApi";
import { formatRial, toFa } from "../lib/format";
import { parseAmountInput, parseJalaliInput } from "../lib/input";
import type { Entry, EntryUpdate, ExpenseMoein } from "../types";
import { Dialog, inputClass, labelClass } from "./ui";

interface Props {
  batchId: string;
  entry: Entry;
  moeins: ExpenseMoein[];
  onClose: () => void;
  onSaved: () => void;
}

const trimmed = (value: string) => value.trim();

export function EntryEditDialog({ batchId, entry, moeins, onClose, onSaved }: Props) {
  const [payee, setPayee] = useState(entry.payee_name ?? "");
  const [level4, setLevel4] = useState(entry.level4_code ?? "");
  const [matched, setMatched] = useState(entry.matched_name ?? "");
  const [projectName, setProjectName] = useState(entry.project_name ?? "");
  const [projectCode, setProjectCode] = useState(entry.project_code ?? "");
  const [category, setCategory] = useState(entry.category_text ?? "");
  const [moein, setMoein] = useState(entry.expense_moein ?? "");
  const [remember, setRemember] = useState(false);
  const [amount, setAmount] = useState(entry.amount ? String(Math.round(Number(entry.amount))) : "");
  const [count, setCount] = useState(String(entry.invoice_count || 1));
  const [date, setDate] = useState(entry.entry_date ?? "");
  const [docNo, setDocNo] = useState(entry.doc_number ?? "");
  const [vendor, setVendor] = useState(entry.vendor ?? "");
  const [vendorCode, setVendorCode] = useState(entry.vendor_code ?? "");
  const [rememberVendor, setRememberVendor] = useState(true);
  const [items, setItems] = useState((entry.items ?? []).join("، "));
  const [description, setDescription] = useState(entry.description ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  const amountValue = parseAmountInput(amount);
  const dateValue = date.trim() ? parseJalaliInput(date) : "";
  const amountInvalid = amount.trim() !== "" && (!amountValue || Number(amountValue) <= 0);
  const dateInvalid = date.trim() !== "" && !dateValue;
  const countValue = Math.max(1, Math.min(500, Number(parseAmountInput(count)) || 1));
  const moeinChanged = moein !== (entry.expense_moein ?? "");
  const invalid = amountInvalid || dateInvalid;

  /** تغییرات نسبت به مقدار فعلی سرور. */
  function changes(): EntryUpdate {
    const out: EntryUpdate = {};
    if (trimmed(payee) !== (entry.payee_name ?? "")) out.payee_name = trimmed(payee) || null;
    if (trimmed(level4) && trimmed(level4) !== (entry.level4_code ?? "")) out.level4_code = trimmed(level4);
    if (trimmed(matched) !== (entry.matched_name ?? "") && trimmed(matched)) out.matched_name = trimmed(matched);
    if (trimmed(projectName) !== (entry.project_name ?? "")) out.project_name = trimmed(projectName) || null;
    if (trimmed(projectCode) && trimmed(projectCode) !== (entry.project_code ?? "")) out.project_code = trimmed(projectCode);
    if (trimmed(category) !== (entry.category_text ?? "")) out.category_text = trimmed(category) || null;
    if (moein && moeinChanged) {
      out.expense_moein = moein;
      if (remember && trimmed(category)) out.remember_category = true;
    }
    if (amountValue && Number(amountValue) !== Number(entry.amount ?? 0)) out.amount = amountValue;
    if (countValue !== (entry.invoice_count || 1)) out.invoice_count = countValue;
    if (dateValue && dateValue !== (entry.entry_date ?? "")) out.entry_date = dateValue;
    if (trimmed(docNo) !== (entry.doc_number ?? "")) out.doc_number = trimmed(docNo) || null;
    if (trimmed(vendor) !== (entry.vendor ?? "")) out.vendor = trimmed(vendor) || null;
    if (trimmed(vendorCode) !== (entry.vendor_code ?? "")) {
      out.vendor_code = trimmed(vendorCode) || null;
      if (rememberVendor && trimmed(vendorCode) && trimmed(vendor)) out.remember_vendor = true;
    }
    else if (entry.flags.includes("vendor_fuzzy_match")) out.confirm_vendor = true; // ذخیرهٔ فرم = تأیید تطبیق تقریبی
    const itemList = items.split(/[،,\n]/).map((i) => i.trim()).filter(Boolean);
    if (itemList.join("|") !== (entry.items ?? []).join("|")) out.items = itemList;
    if (trimmed(description) !== (entry.description ?? "")) out.description = trimmed(description) || null;
    return out;
  }

  async function run(action: () => Promise<unknown>, failure: string, close = true) {
    setBusy(true);
    setError(null);
    setInfo(null);
    try {
      await action();
      onSaved();
      if (close) onClose();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : failure);
    } finally {
      setBusy(false);
    }
  }

  const save = (confirm: boolean) =>
    run(async () => {
      const payload = { ...changes(), ...(confirm ? { confirm_match: true } : {}) };
      if (Object.keys(payload).length) await dailyExpensesApi.updateEntry(batchId, entry.id, payload);
    }, "ذخیره ناموفق بود");

  const accept = (kind: "person" | "project") =>
    run(
      () => dailyExpensesApi.updateEntry(batchId, entry.id, kind === "person" ? { accept_suggestion: true } : { accept_project_suggestion: true }),
      "پذیرش پیشنهاد ناموفق بود",
    );

  const saveAlias = () =>
    run(
      async () => {
        const alias = await dailyExpensesApi.saveAlias({ alias: payee || entry.payee_name || "", level4_code: trimmed(level4), person_name: matched || payee });
        setInfo(`نام مستعار «${alias.alias_norm}» ذخیره شد؛ دفعهٔ بعد خودکار تطبیق می‌خورد.`);
      },
      "ذخیرهٔ نام مستعار ناموفق بود",
      false,
    );

  const remove = () => {
    if (!window.confirm("این فاکتور از سند حذف شود؟")) return;
    void run(() => dailyExpensesApi.deleteEntry(batchId, entry.id), "حذف ناموفق بود");
  };

  const hasPersonSuggestion = Boolean(entry.suggested_level4_code && !entry.level4_code);
  const hasProjectSuggestion = Boolean(entry.suggested_project_code && !entry.project_code);

  return (
    <Dialog title={`ویرایش فاکتور ${toFa(String(entry.entry_no))}${entry.payee_name ? ` · ${entry.payee_name}` : ""}`} onClose={onClose} wide>
      {entry.source_text && <p className="dp-section__hint">متن گفته‌شده: «{entry.source_text}»{entry.amount_text ? ` — مبلغ: «${entry.amount_text}»` : ""}</p>}

      {hasPersonSuggestion && (
        <div className="dp-callout">
          <span>
            پیشنهاد برای «در وجه»: <b>{entry.suggested_name}</b> (کد {entry.suggested_level4_code})
          </span>
          <Button variant="secondary" size="sm" onClick={() => accept("person")} disabled={busy}>
            پذیرش پیشنهاد
          </Button>
        </div>
      )}
      {hasProjectSuggestion && (
        <div className="dp-callout">
          <span>
            پیشنهاد پروژه: <b>{entry.suggested_project_name}</b> (کد {entry.suggested_project_code})
          </span>
          <Button variant="secondary" size="sm" onClick={() => accept("project")} disabled={busy}>
            پذیرش پروژه
          </Button>
        </div>
      )}

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <div>
          <label className={labelClass} htmlFor="de-amount">مبلغ (ریال)</label>
          <input id="de-amount" dir="ltr" inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value)} className={`${inputClass} text-left ${amountInvalid ? "dp-input--invalid" : ""}`} aria-invalid={amountInvalid} />
          <p className="dp-cellsub">{amountValue ? formatRial(amountValue) : amountInvalid ? "مبلغ معتبر نیست." : "مبلغ نامشخص"}</p>
        </div>
        <div>
          <label className={labelClass} htmlFor="de-date">تاریخ فاکتور (۱۴۰۵/۰۷/۲۱)</label>
          <input id="de-date" dir="ltr" value={date} onChange={(e) => setDate(e.target.value)} className={`${inputClass} text-left ${dateInvalid ? "dp-input--invalid" : ""}`} aria-invalid={dateInvalid} placeholder="1405/07/21" />
          {dateInvalid && <p className="dp-error">قالب تاریخ معتبر نیست.</p>}
        </div>

        <div>
          <label className={labelClass} htmlFor="de-payee">«در وجه» (همان‌طور که در شرح سند می‌آید)</label>
          <input id="de-payee" value={payee} onChange={(e) => setPayee(e.target.value)} className={inputClass} />
        </div>
        <div>
          <label className={labelClass} htmlFor="de-level4">کد تفصیلی شخص در راهکاران (سطح ۴ بستانکار / ۵ بدهکار)</label>
          <input id="de-level4" dir="ltr" value={level4} onChange={(e) => setLevel4(e.target.value)} className={`${inputClass} text-left`} placeholder="مثلاً 205205" />
        </div>
        <div>
          <label className={labelClass} htmlFor="de-matched">نام رسمی شخص</label>
          <input id="de-matched" value={matched} onChange={(e) => setMatched(e.target.value)} className={inputClass} />
        </div>
        <div>
          <label className={labelClass} htmlFor="de-docno">شمارهٔ سند ناسین</label>
          <input id="de-docno" dir="ltr" value={docNo} onChange={(e) => setDocNo(e.target.value)} className={`${inputClass} text-left`} placeholder="1405004711" />
        </div>

        <div>
          <label className={labelClass} htmlFor="de-project">نام پروژه</label>
          <input id="de-project" value={projectName} onChange={(e) => setProjectName(e.target.value)} className={inputClass} />
        </div>
        <div>
          <label className={labelClass} htmlFor="de-project-code">کد پروژه (سطح ۴ بدهکار / ۵ بستانکار)</label>
          <input id="de-project-code" dir="ltr" value={projectCode} onChange={(e) => setProjectCode(e.target.value)} className={`${inputClass} text-left`} placeholder="661285" />
          <p className="dp-cellsub">تغییر نام پروژه کد را عوض نمی‌کند؛ کد را هم وارد کنید.</p>
        </div>
        {(entry.project_candidates ?? []).length > 0 && (
          <ul className="dp-cands md:col-span-2" aria-label="نامزدهای پروژه">
            {entry.project_candidates.map((candidate) => (
              <li key={candidate.code} className="dp-cand">
                <span className="dp-cand__text">
                  <span className="dp-cand__code">{candidate.code}</span>
                  <span className="dp-cand__title">{candidate.title}</span>
                </span>
                <Button variant="secondary" size="sm" onClick={() => setProjectCode(candidate.code)}>
                  انتخاب
                </Button>
              </li>
            ))}
          </ul>
        )}

        <div>
          <label className={labelClass} htmlFor="de-category">نوع هزینه (کلمهٔ گفته‌شده)</label>
          <input id="de-category" value={category} onChange={(e) => setCategory(e.target.value)} className={inputClass} placeholder="مصالح، خوراکی، حمل…" />
        </div>
        <div>
          <label className={labelClass} htmlFor="de-moein">معین هزینه</label>
          <select id="de-moein" dir="rtl" value={moein} onChange={(e) => setMoein(e.target.value)} className={inputClass}>
            <option value="">— انتخاب کنید —</option>
            {moeins.map((m) => (
              <option key={m.sl_code} value={m.sl_code}>
                {m.sl_code} — {m.title}
                {m.l5_kind === "equipment" ? " (ماشین‌آلات)" : ""}
              </option>
            ))}
          </select>
          {moeinChanged && moein && trimmed(category) && (
            <label className="de-check">
              <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
              برای «{trimmed(category)}» همیشه همین معین را به‌خاطر بسپار
            </label>
          )}
        </div>

        <div>
          <label className={labelClass} htmlFor="de-items">کالاها (با ویرگول جدا کنید)</label>
          <input id="de-items" value={items} onChange={(e) => setItems(e.target.value)} className={inputClass} placeholder="کیک، آب معدنی، ساندویچ" />
        </div>
        <div>
          <label className={labelClass} htmlFor="de-vendor">فروشگاه / مهر فاکتور (اختیاری؛ در شرح قلم بعد از «-» می‌آید)</label>
          <input id="de-vendor" value={vendor} onChange={(e) => setVendor(e.target.value)} className={inputClass} />
        </div>
        <div>
          <label className={labelClass} htmlFor="de-vendor-code">کد حساب فروشگاه (سطح ۵ قلم بدهکار؛ خالی = «در وجه»)</label>
          <input id="de-vendor-code" dir="ltr" value={vendorCode} onChange={(e) => setVendorCode(e.target.value)} className={`${inputClass} text-left`} />
          {entry.vendor_matched_name && <p className="text-xs opacity-70 mt-1">حساب: {entry.vendor_matched_name}</p>}
          {trimmed(vendorCode) !== (entry.vendor_code ?? "") && trimmed(vendorCode) && trimmed(vendor) && (
            <label className="de-check">
              <input type="checkbox" checked={rememberVendor} onChange={(e) => setRememberVendor(e.target.checked)} />
              برای «{trimmed(vendor)}» همیشه همین حساب را به‌خاطر بسپار
            </label>
          )}
        </div>
        <div>
          <label className={labelClass} htmlFor="de-count">تعداد فاکتور در این ردیف</label>
          <input id="de-count" dir="ltr" inputMode="numeric" value={count} onChange={(e) => setCount(e.target.value)} className={`${inputClass} text-left`} />
        </div>
        <div>
          <label className={labelClass} htmlFor="de-desc">شرح قلم دلخواه (خالی = ساخت خودکار)</label>
          <input id="de-desc" value={description} onChange={(e) => setDescription(e.target.value)} className={inputClass} />
        </div>
      </div>

      {error && <p className="dp-note dp-note--error" role="alert">{error}</p>}
      {info && <p className="dp-note dp-note--ok">{info}</p>}

      <div className="dp-dialog__foot">
        <Button size="sm" onClick={() => save(true)} disabled={busy || invalid} isLoading={busy}>
          ذخیره و تأیید
        </Button>
        <Button variant="secondary" size="sm" onClick={() => save(false)} disabled={busy || invalid}>
          ذخیره بدون تأیید
        </Button>
        <Button variant="ghost" size="sm" onClick={saveAlias} disabled={busy || !trimmed(level4)} title="این نامِ گفته‌شده در آینده خودکار به همین شخص وصل می‌شود">
          ذخیره به‌عنوان نام مستعار
        </Button>
        <Button variant="danger" size="sm" onClick={remove} disabled={busy}>
          حذف فاکتور
        </Button>
      </div>
    </Dialog>
  );
}
