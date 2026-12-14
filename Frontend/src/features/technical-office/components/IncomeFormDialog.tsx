"use client";

/** Create/edit dialog of an income registration: editable rates with a live calculation preview.
 *  The preview mirrors `calculation.compute_income_amounts`; the saved values always come from the server.
 *  Without a preset `statementId` (standalone page) a statement picker appears first. */

import { FormEvent, useEffect, useMemo, useState } from "react";

import { technicalOfficeApi } from "../api/technicalOfficeApi";
import { formatRial, isValidJalaliDate, previewIncome } from "../lib/format";
import type { Income, IncomeInput, Statement } from "../types";
import { Button, Field, inputClass, Modal } from "./ui";

export function IncomeFormDialog({
  statementId,
  statementAmount,
  income,
  onClose,
  onSaved,
}: {
  statementId?: string;
  statementAmount?: string;
  income?: Income | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [statements, setStatements] = useState<Statement[]>([]);
  const [selectedStatementId, setSelectedStatementId] = useState<string>(statementId ?? "");
  const needsStatementPicker = !statementId && !income;
  useEffect(() => {
    if (!needsStatementPicker) return;
    technicalOfficeApi
      .listStatements({ limit: 500 })
      .then((page) => {
        setStatements(page.items);
        const first = page.items[0];
        if (first) setSelectedStatementId((current) => current || first.id);
      })
      .catch(() => setStatements([]));
  }, [needsStatementPicker]);
  const [form, setForm] = useState<IncomeInput>({
    gross_amount: income?.gross_amount ?? statementAmount ?? "",
    letter_no: income?.letter_no ?? "",
    letter_date: income?.letter_date ?? "",
    insurance_rate: income?.insurance_rate ?? "1.6",
    goodwork_rate: income?.goodwork_rate ?? "10",
    commitment_rate: income?.commitment_rate ?? "0",
    advance_amount: income?.advance_amount ?? "0",
    vat_rate: income?.vat_rate ?? "10",
    insurance_amount: null,
    goodwork_amount: null,
    commitment_amount: null,
    vat_amount: null,
  });
  useEffect(() => {
    if (income) return;
    const amount = statementAmount ?? statements.find((item) => item.id === selectedStatementId)?.amount;
    if (amount) setForm((current) => ({ ...current, gross_amount: amount }));
  }, [income, selectedStatementId, statementAmount, statements]);

  const [errors, setErrors] = useState<Record<string, string>>({});
  const [apiError, setApiError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  function update(patch: Partial<IncomeInput>) {
    setForm((current) => ({ ...current, ...patch }));
  }

  const preview = useMemo(
    () =>
      previewIncome({
        gross: Number(form.gross_amount) || 0,
        insuranceRate: Number(form.insurance_rate) || 0,
        goodworkRate: Number(form.goodwork_rate) || 0,
        commitmentRate: Number(form.commitment_rate) || 0,
        advance: Number(form.advance_amount) || 0,
        vatRate: Number(form.vat_rate) || 0,
        overrides: {
          insurance: form.insurance_amount != null && form.insurance_amount !== "" ? Number(form.insurance_amount) : null,
          goodwork: form.goodwork_amount != null && form.goodwork_amount !== "" ? Number(form.goodwork_amount) : null,
          commitment: form.commitment_amount != null && form.commitment_amount !== "" ? Number(form.commitment_amount) : null,
          vat: form.vat_amount != null && form.vat_amount !== "" ? Number(form.vat_amount) : null,
        },
      }),
    [form]
  );

  async function submit(event: FormEvent) {
    event.preventDefault();
    const next: Record<string, string> = {};
    if (!form.gross_amount || Number(form.gross_amount) === 0) next.gross_amount = "مبلغ ناخالص صورت‌وضعیت الزامی است";
    if (form.letter_date && !isValidJalaliDate(form.letter_date)) next.letter_date = "قالب تاریخ YYYY/MM/DD";
    setErrors(next);
    if (Object.keys(next).length > 0) return;
    if (needsStatementPicker && !selectedStatementId) {
      setErrors({ statement: "ابتدا صورت‌وضعیت را انتخاب کنید" });
      return;
    }
    setSaving(true);
    setApiError(null);
    try {
      const payload: IncomeInput = {
        ...form,
        insurance_amount: form.insurance_amount ? String(form.insurance_amount) : null,
        goodwork_amount: form.goodwork_amount ? String(form.goodwork_amount) : null,
        commitment_amount: form.commitment_amount ? String(form.commitment_amount) : null,
        vat_amount: form.vat_amount ? String(form.vat_amount) : null,
      };
      if (income) await technicalOfficeApi.updateIncome(income.id, payload);
      else await technicalOfficeApi.createIncome(selectedStatementId, payload);
      onSaved();
      onClose();
    } catch (error) {
      setApiError(error instanceof Error ? error.message : "ذخیره ناموفق بود");
    } finally {
      setSaving(false);
    }
  }

  const rateRows: { key: keyof IncomeInput; rateKey: keyof IncomeInput; label: string; amount: number }[] = [
    { key: "insurance_amount", rateKey: "insurance_rate", label: "بیمه بیمه‌ی پیمانکار", amount: preview.insurance },
    { key: "goodwork_amount", rateKey: "goodwork_rate", label: "سپرده حسن انجام کار", amount: preview.goodwork },
    { key: "commitment_amount", rateKey: "commitment_rate", label: "سپرده حسن انجام تعهدات", amount: preview.commitment },
    { key: "vat_amount", rateKey: "vat_rate", label: "مالیات بر ارزش افزوده", amount: preview.vat },
  ];

  return (
    <Modal title={income ? "ویرایش ثبت درآمد" : "ثبت درآمد جدید"} onClose={onClose} wide>
      <form onSubmit={submit} className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {needsStatementPicker && (
          <Field label="صورت‌وضعیت *" error={errors.statement} >
            <select className={inputClass} value={selectedStatementId} onChange={(event) => setSelectedStatementId(event.target.value)}>
              {statements.length === 0 && <option value="">صورت‌وضعیتی موجود نیست</option>}
              {statements.map((statement) => (
                <option key={statement.id} value={statement.id}>
                  {statement.project_name || statement.contract_display_name} — {statement.contract_no} / {statement.type} / {statement.section} {statement.statement_no}
                </option>
              ))}
            </select>
          </Field>
        )}
        <Field label="مبلغ ناخالص صورت‌وضعیت (ریال) *" error={errors.gross_amount}>
          <input className={`${inputClass} ltr`} type="number" step="1" value={form.gross_amount ?? ""} onChange={(event) => update({ gross_amount: event.target.value })} dir="ltr" />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="شماره نامه" hint="خالی = خودکار: {سال دوره}-د-{شماره درآمد}">
            <input className={`${inputClass} ltr`} value={form.letter_no ?? ""} onChange={(event) => update({ letter_no: event.target.value })} dir="ltr" placeholder="خالی = خودکار" />
          </Field>
          <Field label="تاریخ صدور نامه (شمسی)" error={errors.letter_date} hint="خالی = تاریخ امروز">
            <input className={`${inputClass} ltr`} value={form.letter_date ?? ""} onChange={(event) => update({ letter_date: event.target.value })} dir="ltr" placeholder="خالی = امروز" />
          </Field>
        </div>

        <div className="rounded-xl border border-slate-100 bg-slate-50 p-3 sm:col-span-2">
          <p className="mb-2 text-[11px] font-medium text-slate-600">نرخ‌های کسر (برای این ردیف قابل ویرایش) — خالی گذاشتن مبلغ یعنی محاسبه از نرخ</p>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {rateRows.map((row) => (
              <div key={String(row.key)} className="rounded-lg border border-slate-100 bg-white p-2.5">
                <p className="mb-1.5 text-[11px] font-medium text-slate-600">{row.label}</p>
                <div className="grid grid-cols-2 gap-2">
                  <Field label="نرخ (٪)">
                    <input className={`${inputClass} ltr`} type="number" step="0.1" min="0" value={String(form[row.rateKey] ?? "")} onChange={(event) => update({ [row.rateKey]: event.target.value } as Partial<IncomeInput>)} dir="ltr" />
                  </Field>
                  <Field label="مبلغ (اختیاری — کسر دستی)">
                    <input className={`${inputClass} ltr`} type="number" step="1" min="0" value={String(form[row.key] ?? "")} onChange={(event) => update({ [row.key]: event.target.value } as Partial<IncomeInput>)} dir="ltr" placeholder="خالی = از نرخ" />
                  </Field>
                </div>
                <p className="mt-1.5 text-[11px] text-slate-500">مبلغ محاسبه‌شده: {formatRial(row.amount)}</p>
              </div>
            ))}
          </div>
          <div className="mt-3 grid grid-cols-2 gap-3">
            <Field label="کسر پیش‌دریافت (مبلغ ثابت، ریال)">
              <input className={`${inputClass} ltr`} type="number" step="1" min="0" value={String(form.advance_amount ?? "0")} onChange={(event) => update({ advance_amount: event.target.value })} dir="ltr" />
            </Field>
          </div>
        </div>

        <div className="rounded-xl border border-slate-100 bg-white p-3 sm:col-span-2">
          <p className="mb-2 text-[11px] font-medium text-slate-600">پیش‌نمایش زندهٔ محاسبه (مقدار نهایی پس از ذخیره از سرور برمی‌گردد)</p>
          <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">
            <p className="text-slate-600">خالص پرداخته: <span className="font-semibold text-slate-900">{formatRial(preview.netPaid)}</span></p>
            <p className="text-slate-600">مالیات ارزش افزوده: <span className="font-semibold text-slate-900">{formatRial(preview.vat)}</span></p>
            <p className="font-semibold text-emerald-700">خالص بستانکاری: {formatRial(preview.netReceivable)}</p>
          </div>
        </div>

        {apiError && <p className="text-xs text-red-600 sm:col-span-2">{apiError}</p>}
        <div className="flex justify-end gap-2 sm:col-span-2">
          <Button variant="soft" onClick={onClose}>
            انصراف
          </Button>
          <Button type="submit" disabled={saving}>
            {saving ? "در حال ذخیره…" : "ذخیره"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
