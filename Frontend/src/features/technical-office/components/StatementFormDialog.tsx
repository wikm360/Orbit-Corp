"use client";

/** Create/edit dialog of a statement with the three-step approval workflow (پیمانکار/مشاور/کارفرما).
 *  Without a preset `contractId` (standalone page) a contract picker appears first. */

import { FormEvent, useEffect, useState } from "react";

import { technicalOfficeApi } from "../api/technicalOfficeApi";
import { isValidJalaliDate } from "../lib/format";
import type { Contract, Statement, StatementInput, StatementType, StatementSection } from "../types";
import { Button, Field, inputClass, Modal } from "./ui";

const TYPES: StatementType[] = ["وضعیت", "تعدیل", "مابه‌التفاوت"];
const SECTIONS: StatementSection[] = ["پسماند", "AR2", "خرید(کالا)", "اجرا", "مهندسی", "مین روبی"];

export function StatementFormDialog({
  contractId,
  statement,
  onClose,
  onSaved,
}: {
  contractId?: string;
  statement?: Statement | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [contracts, setContracts] = useState<Contract[]>([]);
  const [selectedContractId, setSelectedContractId] = useState<string>(contractId ?? "");
  const needsContractPicker = !contractId && !statement;
  useEffect(() => {
    if (!needsContractPicker) return;
    technicalOfficeApi
      .listContracts({ limit: 500 })
      .then((page) => {
        setContracts(page.items);
        const first = page.items[0];
        if (first) setSelectedContractId((current) => current || first.id);
      })
      .catch(() => setContracts([]));
  }, [needsContractPicker]);
  const [form, setForm] = useState<StatementInput>({
    type: statement?.type ?? "وضعیت",
    section: statement?.section ?? "اجرا",
    statement_no: statement?.statement_no ?? "",
    amount: statement?.amount ?? "",
    period_from: statement?.period_from ?? "",
    period_to: statement?.period_to ?? "",
    is_final: statement?.is_final ?? false,
    contractor_approved: statement?.contractor_approved ?? false,
    consultant_approved: statement?.consultant_approved ?? false,
    employer_approved: statement?.employer_approved ?? false,
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [apiError, setApiError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  function update(patch: Partial<StatementInput>) {
    setForm((current) => ({ ...current, ...patch }));
  }
  // «از تاریخ» = تا تاریخ of the previous same-type statement — auto-filled once contract/type are known.
  useEffect(() => {
    const activeContract = contractId || selectedContractId;
    if (!activeContract || statement) return;
    let live = true;
    technicalOfficeApi
      .listContractStatements(activeContract)
      .then(async (rows) => {
        if (!live) return;
        const sameType = rows.filter((row) => row.type === form.type && row.section === form.section && row.period_to);
        if (sameType.length > 0) {
          const latest = sameType.reduce((acc, row) => (!acc || row.period_to! > acc.period_to! ? row : acc));
          setForm((current) => (current.period_from ? current : { ...current, period_from: latest.period_to }));
          return;
        }
        // First statement of this type: از تاریخ = تاریخ قرارداد.
        const contract = contractId ? await technicalOfficeApi.getContract(activeContract) : contracts.find((item) => item.id === activeContract);
        const contractDate = contract?.contract_date;
        if (contractDate) setForm((current) => (current.period_from ? current : { ...current, period_from: contractDate }));
      })
      .catch(() => {});
    return () => {
      live = false;
    };
  }, [contractId, selectedContractId, contracts, form.type, form.section, statement]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const next: Record<string, string> = {};
    if (!form.statement_no?.trim()) next.statement_no = "شماره صورت‌وضعیت الزامی است";
    if (!form.amount || Number(form.amount) === 0) next.amount = "مبلغ صورت‌وضعیت الزامی است";
    if (form.period_from && !isValidJalaliDate(form.period_from)) next.period_from = "قالب تاریخ YYYY/MM/DD";
    if (form.period_to && !isValidJalaliDate(form.period_to)) next.period_to = "قالب تاریخ YYYY/MM/DD";
    setErrors(next);
    if (Object.keys(next).length > 0) return;
    if (needsContractPicker && !selectedContractId) {
      setErrors({ contract: "ابتدا قرارداد را انتخاب کنید" });
      return;
    }
    setSaving(true);
    setApiError(null);
    try {
      if (statement) await technicalOfficeApi.updateStatement(statement.id, form);
      else await technicalOfficeApi.createStatement(selectedContractId, form);
      onSaved();
      onClose();
    } catch (error) {
      setApiError(error instanceof Error ? error.message : "ذخیره ناموفق بود");
    } finally {
      setSaving(false);
    }
  }

  const approval: [keyof StatementInput, string][] = [
    ["contractor_approved", "تایید پیمانکار"],
    ["consultant_approved", "تایید مشاور"],
    ["employer_approved", "تایید کارفرما"],
  ];

  return (
    <Modal title={statement ? "ویرایش صورت‌وضعیت" : "صورت‌وضعیت جدید"} onClose={onClose} wide>
      <form onSubmit={submit} className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {needsContractPicker && (
          <Field label="قرارداد *" error={errors.contract}>
            <select className={inputClass} value={selectedContractId} onChange={(event) => setSelectedContractId(event.target.value)}>
              {contracts.length === 0 && <option value="">قراردادی موجود نیست</option>}
              {contracts.map((contract) => (
                <option key={contract.id} value={contract.id}>
                  {contract.display_name} — {contract.contract_no} ({contract.contractor_company})
                </option>
              ))}
            </select>
          </Field>
        )}
        <Field label="نوع صورت‌وضعیت *">
          <select className={inputClass} value={form.type} onChange={(event) => update({ type: event.target.value as StatementType })}>
            {TYPES.map((type) => (
              <option key={type} value={type}>
                {type}
              </option>
            ))}
          </select>
        </Field>
        <Field label="بخش *">
          <select className={inputClass} value={form.section} onChange={(event) => update({ section: event.target.value as StatementSection })}>
            {SECTIONS.map((section) => <option key={section} value={section}>{section}</option>)}
          </select>
        </Field>
        <Field label="شماره صورت‌وضعیت *" error={errors.statement_no} hint="متن آزاد: 1، 1-1، قطعی، 3 (قطعی)…">
          <input className={`${inputClass} ltr`} value={form.statement_no ?? ""} onChange={(event) => update({ statement_no: event.target.value })} dir="ltr" />
        </Field>
        <Field label="مبلغ (ریال) *" error={errors.amount}>
          <input className={`${inputClass} ltr`} type="number" step="1" value={form.amount ?? ""} onChange={(event) => update({ amount: event.target.value })} dir="ltr" />
        </Field>
        <Field label="قطعی؟">
          <label className="flex h-9 items-center gap-2 text-xs text-slate-700">
            <input type="checkbox" checked={form.is_final ?? false} onChange={(event) => update({ is_final: event.target.checked })} />
            این صورت‌وضعیت قطعی است
          </label>
        </Field>
        <Field label="از تاریخ (شمسی)" error={errors.period_from} hint="خودکار از «تا تاریخ» دورهٔ قبلی همین نوع پر می‌شود">
          <input className={`${inputClass} ltr`} value={form.period_from ?? ""} onChange={(event) => update({ period_from: event.target.value })} dir="ltr" placeholder="1404/01/01" />
        </Field>
        <Field label="تا تاریخ (شمسی)" error={errors.period_to} hint="پایان دورهٔ کارکرد این صورت‌وضعیت">
          <input className={`${inputClass} ltr`} value={form.period_to ?? ""} onChange={(event) => update({ period_to: event.target.value })} dir="ltr" placeholder="1404/01/30" />
        </Field>

        <div className="rounded-xl border border-slate-100 bg-slate-50 p-3 sm:col-span-2">
          <p className="mb-2 text-[11px] font-medium text-slate-600">گردش تایید — ثبت هر تایید، تاریخ آن را به‌صورت خودکار پر می‌کند</p>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            {approval.map(([key, label]) => (
              <label key={String(key)} className="flex items-center gap-2 text-xs text-slate-700">
                <input type="checkbox" checked={Boolean(form[key])} onChange={(event) => update({ [key]: event.target.checked } as Partial<StatementInput>)} />
                {label}
              </label>
            ))}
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
