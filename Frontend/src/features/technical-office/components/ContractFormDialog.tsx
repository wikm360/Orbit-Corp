"use client";

/** Create/edit dialog of a contract. Mandatory: شماره قرارداد و پیمانکار. */

import { FormEvent, useState } from "react";

import { technicalOfficeApi } from "../api/technicalOfficeApi";
import { isValidJalaliDate } from "../lib/format";
import type { Contract, ContractInput, ContractStatus } from "../types";
import { Button, Field, inputClass, Modal } from "./ui";

const STATUSES: { value: ContractStatus; label: string }[] = [
  { value: "active", label: "فعال" },
  { value: "closed", label: "مختوم" },
  { value: "cancelled", label: "لغو شده" },
];

export function ContractFormDialog({ contract, onClose, onSaved }: { contract?: Contract | null; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState<ContractInput>({
    contract_no: contract?.contract_no ?? "",
    contractor_company: contract?.contractor_company ?? "",
    project_name: contract?.project_name ?? "",
    name: contract?.name ?? "",
    province: contract?.province ?? "",
    discipline: contract?.discipline ?? "",
    executive_field: contract?.executive_field ?? "",
    contract_date: contract?.contract_date ?? "",
    amount: contract?.amount ?? "",
    employer: contract?.employer ?? "",
    duration_months: contract?.duration_months ?? undefined,
    supervisor: contract?.supervisor ?? "",
    plan_code: contract?.plan_code ?? "",
    status: contract?.status ?? "active",
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [apiError, setApiError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const set = (key: keyof ContractInput) => (event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    const value = event.target.value;
    setForm((current) => ({
      ...current,
      [key]: key === "duration_months" ? (value === "" ? undefined : Number(value)) : value === "" ? null : value,
    }));
  };

  async function submit(event: FormEvent) {
    event.preventDefault();
    const next: Record<string, string> = {};
    if (!form.contract_no?.trim()) next.contract_no = "شماره قرارداد الزامی است";
    if (!form.contractor_company?.trim()) next.contractor_company = "نام شرکت پیمانکار الزامی است";
    if (form.contract_date && !isValidJalaliDate(String(form.contract_date))) next.contract_date = "قالب تاریخ باید YYYY/MM/DD باشد";
    setErrors(next);
    if (Object.keys(next).length > 0) return;
    setSaving(true);
    setApiError(null);
    try {
      if (contract) await technicalOfficeApi.updateContract(contract.id, form);
      else await technicalOfficeApi.createContract(form);
      onSaved();
      onClose();
    } catch (error) {
      setApiError(error instanceof Error ? error.message : "ذخیره ناموفق بود");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal title={contract ? "ویرایش قرارداد" : "قرارداد جدید"} onClose={onClose} wide>
      <form onSubmit={submit} className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Field label="شماره قرارداد *" error={errors.contract_no}>
          <input className={`${inputClass} ltr`} value={form.contract_no ?? ""} onChange={set("contract_no")} dir="ltr" />
        </Field>
        <Field label="شرکت پیمانکار *" error={errors.contractor_company}>
          <input className={inputClass} value={form.contractor_company ?? ""} onChange={set("contractor_company")} placeholder="شرکت محورگستر شرق" />
        </Field>
        <Field label="نام پروژه" hint="قرارداد بدون پروژهٔ Orbit با همین نام هویت می‌یابد">
          <input className={inputClass} value={form.project_name ?? ""} onChange={set("project_name")} />
        </Field>
        <Field label="عنوان کامل قرارداد">
          <input className={inputClass} value={form.name ?? ""} onChange={set("name")} />
        </Field>
        <Field label="استان">
          <input className={inputClass} value={form.province ?? ""} onChange={set("province")} />
        </Field>
        <Field label="رشته کار">
          <input className={inputClass} value={form.discipline ?? ""} onChange={set("discipline")} />
        </Field>
        <Field label="زمینه اجرایی">
          <input className={inputClass} value={form.executive_field ?? ""} onChange={set("executive_field")} />
        </Field>
        <Field label="تاریخ قرارداد (شمسی)" error={errors.contract_date}>
          <input className={`${inputClass} ltr`} value={form.contract_date ?? ""} onChange={set("contract_date")} dir="ltr" placeholder="1404/01/01" />
        </Field>
        <Field label="مبلغ قرارداد (ریال)">
          <input className={`${inputClass} ltr`} type="number" min="0" value={form.amount ?? ""} onChange={set("amount")} dir="ltr" />
        </Field>
        <Field label="کارفرما">
          <input className={inputClass} value={form.employer ?? ""} onChange={set("employer")} />
        </Field>
        <Field label="مدت پیمان (ماه)">
          <input className={`${inputClass} ltr`} type="number" min="0" value={form.duration_months ?? ""} onChange={set("duration_months")} dir="ltr" />
        </Field>
        <Field label="دستگاه نظارت">
          <input className={inputClass} value={form.supervisor ?? ""} onChange={set("supervisor")} />
        </Field>
        <Field label="کد طرح">
          <input className={`${inputClass} ltr`} value={form.plan_code ?? ""} onChange={set("plan_code")} dir="ltr" />
        </Field>
        <Field label="وضعیت">
          <select className={inputClass} value={form.status} onChange={set("status")}>
            {STATUSES.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </Field>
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
