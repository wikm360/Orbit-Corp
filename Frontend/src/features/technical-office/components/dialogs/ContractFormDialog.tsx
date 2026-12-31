"use client";

import { AutoComplete, Input, Select } from "antd";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import { technicalOfficeApi } from "../../api/technicalOfficeApi";
import { useToast } from "@/shared/records/hooks/useToast";
import { isValidJalaliDate } from "../../lib/format";
import type { Contract, ContractFacets, ContractInput, ContractStatus } from "../../types";
import { Field, FormSection } from "@/shared/records/form/FormField";
import { JalaliDateInput } from "@/shared/records/form/JalaliDateInput";
import { MoneyInput } from "@/shared/records/form/MoneyInput";
import { FormDialog } from "./DialogFrame";

const STATUSES: { value: ContractStatus; label: string }[] = [
  { value: "active", label: "فعال" },
  { value: "closed", label: "مختوم" },
  { value: "cancelled", label: "لغو شده" },
];

const toOptions = (values: string[] | undefined) => (values ?? []).map((value) => ({ value }));

export function ContractFormDialog({ contract, onClose, onSaved }: { contract?: Contract | null; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [facets, setFacets] = useState<ContractFacets | null>(null);
  const [form, setForm] = useState({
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
    duration_months: contract?.duration_months != null ? String(contract.duration_months) : "",
    supervisor: contract?.supervisor ?? "",
    plan_code: contract?.plan_code ?? "",
    status: (contract?.status ?? "active") as ContractStatus,
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [apiError, setApiError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let live = true;
    technicalOfficeApi.contractFacets().then((value) => live && setFacets(value)).catch(() => {});
    return () => {
      live = false;
    };
  }, []);

  const set = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) => setForm((current) => ({ ...current, [key]: value }));
  const text = (key: keyof typeof form) => ({ id: `contract-${key}`, value: form[key] as string, onChange: (event: React.ChangeEvent<HTMLInputElement>) => set(key, event.target.value as never) });
  const suggest = (key: keyof typeof form, values: string[] | undefined, placeholder?: string) => (
    <AutoComplete
      id={`contract-${key}`}
      value={form[key] as string}
      options={toOptions(values)}
      onChange={(value) => set(key, value as never)}
      filterOption={(input, option) => (option?.value ?? "").toLocaleLowerCase("fa-IR").includes(input.trim().toLocaleLowerCase("fa-IR"))}
      placeholder={placeholder}
      style={{ width: "100%" }}
    />
  );

  async function submit(event: FormEvent) {
    event.preventDefault();
    const next: Record<string, string> = {};
    if (!form.contract_no.trim()) next.contract_no = "شماره قرارداد الزامی است";
    if (!form.contractor_company.trim()) next.contractor_company = "نام شرکت پیمانکار الزامی است";
    if (form.contract_date && !isValidJalaliDate(form.contract_date)) next.contract_date = "تاریخ معتبر نیست (۱۴۰۴/۰۱/۰۱)";
    if (form.duration_months && !/^\d+$/.test(form.duration_months)) next.duration_months = "مدت را به ماه و عددی وارد کنید";
    setErrors(next);
    if (Object.keys(next).length > 0) return;
    setSaving(true);
    setApiError(null);
    const blank = (value: string) => (value.trim() === "" ? null : value.trim());
    const payload: ContractInput = {
      contract_no: form.contract_no.trim(),
      contractor_company: form.contractor_company.trim(),
      project_name: blank(form.project_name),
      name: blank(form.name),
      province: blank(form.province),
      discipline: blank(form.discipline),
      executive_field: blank(form.executive_field),
      contract_date: blank(form.contract_date),
      amount: blank(form.amount),
      employer: blank(form.employer),
      duration_months: form.duration_months ? Number(form.duration_months) : null,
      supervisor: blank(form.supervisor),
      plan_code: blank(form.plan_code),
      status: form.status,
    };
    try {
      if (contract) await technicalOfficeApi.updateContract(contract.id, payload);
      else await technicalOfficeApi.createContract(payload);
      toast.success(contract ? "قرارداد ذخیره شد" : "قرارداد ایجاد شد");
      onSaved();
      onClose();
    } catch (caught) {
      setApiError(caught instanceof Error ? caught.message : "ذخیره ناموفق بود");
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog title={contract ? "ویرایش قرارداد" : "قرارداد جدید"} onClose={onClose} onSubmit={submit} saving={saving} error={apiError}>
      <FormSection title="مشخصات قرارداد">
        <Field label="شماره قرارداد" htmlFor="contract-contract_no" required error={errors.contract_no}>
          <Input {...text("contract_no")} dir="ltr" status={errors.contract_no ? "error" : undefined} autoFocus />
        </Field>
        <Field label="شرکت پیمانکار" htmlFor="contract-contractor_company" required error={errors.contractor_company}>
          {suggest("contractor_company", facets?.contractor_companies)}
        </Field>
        <Field label="نام پروژه" htmlFor="contract-project_name" hint="هویت قرارداد در فهرست‌ها؛ اگر خالی باشد از عنوان کامل استفاده می‌شود">
          <Input {...text("project_name")} />
        </Field>
        <Field label="عنوان کامل قرارداد" htmlFor="contract-name">
          <Input {...text("name")} />
        </Field>
      </FormSection>

      <FormSection title="مالی و زمان‌بندی">
        <Field label="مبلغ قرارداد" htmlFor="contract-amount">
          <MoneyInput id="contract-amount" value={form.amount} onChange={(value) => set("amount", value)} />
        </Field>
        <Field label="تاریخ قرارداد" htmlFor="contract-contract_date" error={errors.contract_date}>
          <JalaliDateInput id="contract-contract_date" value={form.contract_date} onChange={(value) => set("contract_date", value)} invalid={Boolean(errors.contract_date)} />
        </Field>
        <Field label="مدت پیمان (ماه)" htmlFor="contract-duration_months" error={errors.duration_months}>
          <Input {...text("duration_months")} dir="ltr" inputMode="numeric" status={errors.duration_months ? "error" : undefined} />
        </Field>
        <Field label="کد طرح" htmlFor="contract-plan_code">
          <Input {...text("plan_code")} dir="ltr" />
        </Field>
      </FormSection>

      <FormSection title="طرف‌ها و دسته‌بندی">
        <Field label="کارفرما" htmlFor="contract-employer">{suggest("employer", facets?.employers)}</Field>
        <Field label="دستگاه نظارت" htmlFor="contract-supervisor">{suggest("supervisor", facets?.supervisors)}</Field>
        <Field label="استان" htmlFor="contract-province">{suggest("province", facets?.provinces)}</Field>
        <Field label="رشته کار" htmlFor="contract-discipline">{suggest("discipline", facets?.disciplines)}</Field>
        <Field label="زمینه اجرایی" htmlFor="contract-executive_field">{suggest("executive_field", facets?.executive_fields)}</Field>
        <Field label="وضعیت" htmlFor="contract-status">
          <Select id="contract-status" value={form.status} options={STATUSES} onChange={(value) => set("status", value)} style={{ width: "100%" }} />
        </Field>
      </FormSection>
    </FormDialog>
  );
}
