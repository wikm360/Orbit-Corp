"use client";

/** Create/edit a statement with its three-step approval chain. Without a preset `contractId` a searchable contract picker appears. */

import { Checkbox, Input, Segmented, Select, Switch } from "antd";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import { technicalOfficeApi } from "../../api/technicalOfficeApi";
import { useToast } from "@/shared/records/hooks/useToast";
import { isValidJalaliDate } from "../../lib/format";
import type { Statement, StatementInput, StatementSection, StatementType } from "../../types";
import { Field, FormSection } from "@/shared/records/form/FormField";
import { JalaliDateInput } from "@/shared/records/form/JalaliDateInput";
import { MoneyInput } from "@/shared/records/form/MoneyInput";
import { RemoteSelect, type RemoteOption } from "@/shared/records/form/RemoteSelect";
import { FormDialog } from "./DialogFrame";

const TYPES: StatementType[] = ["وضعیت", "تعدیل", "مابه‌التفاوت"];
export const SECTIONS: StatementSection[] = ["پسماند", "AR2", "خرید(کالا)", "اجرا", "مهندسی", "مین روبی"];

export async function searchContracts(text: string): Promise<RemoteOption[]> {
  const page = await technicalOfficeApi.listContracts({ q: text || undefined, limit: 30, order_by: "created_at", order: "desc" });
  return page.items.map((contract) => ({ value: contract.id, label: `${contract.display_name} — ${contract.contract_no} (${contract.contractor_company})` }));
}

export function StatementFormDialog({ contractId, statement, onClose, onSaved }: { contractId?: string; statement?: Statement | null; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const needsContractPicker = !contractId && !statement;
  const [selectedContractId, setSelectedContractId] = useState<string | undefined>(contractId ?? statement?.contract_id);
  const [form, setForm] = useState<StatementInput>({
    type: statement?.type ?? "وضعیت",
    section: statement ? statement.section : "اجرا",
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

  const update = (patch: Partial<StatementInput>) => setForm((current) => ({ ...current, ...patch }));

  // «از تاریخ» = «تا تاریخ» of the previous same-type/section statement; the first one starts at the contract date.
  useEffect(() => {
    if (!selectedContractId || statement) return;
    let live = true;
    (async () => {
      try {
        const rows = await technicalOfficeApi.listContractStatements(selectedContractId);
        if (!live) return;
        const sameGroup = rows.filter((row) => row.type === form.type && row.section === form.section && row.period_to);
        let start: string | null | undefined;
        if (sameGroup.length > 0) start = sameGroup.reduce((acc, row) => (row.period_to! > acc.period_to! ? row : acc)).period_to;
        else start = (await technicalOfficeApi.getContract(selectedContractId)).contract_date;
        if (live && start) setForm((current) => (current.period_from ? current : { ...current, period_from: start }));
      } catch {
        /* the date stays manual */
      }
    })();
    return () => {
      live = false;
    };
  }, [selectedContractId, form.type, form.section, statement]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const next: Record<string, string> = {};
    if (needsContractPicker && !selectedContractId) next.contract = "قرارداد را انتخاب کنید";
    if (!form.statement_no?.trim()) next.statement_no = "شماره صورت‌وضعیت الزامی است";
    if (!form.amount || Number(form.amount) === 0) next.amount = "مبلغ صورت‌وضعیت الزامی است";
    if (form.period_from && !isValidJalaliDate(form.period_from)) next.period_from = "تاریخ معتبر نیست";
    if (form.period_to && !isValidJalaliDate(form.period_to)) next.period_to = "تاریخ معتبر نیست";
    if (form.period_from && form.period_to && isValidJalaliDate(form.period_from) && isValidJalaliDate(form.period_to) && form.period_to < form.period_from) {
      next.period_to = "پایان دوره قبل از شروع آن است";
    }
    setErrors(next);
    if (Object.keys(next).length > 0) return;
    setSaving(true);
    setApiError(null);
    try {
      if (statement) await technicalOfficeApi.updateStatement(statement.id, form);
      else await technicalOfficeApi.createStatement(selectedContractId!, form);
      toast.success(statement ? "صورت‌وضعیت ذخیره شد" : "صورت‌وضعیت ثبت شد");
      onSaved();
      onClose();
    } catch (caught) {
      setApiError(caught instanceof Error ? caught.message : "ذخیره ناموفق بود");
    } finally {
      setSaving(false);
    }
  }

  const approvals: [keyof StatementInput, string][] = [
    ["contractor_approved", "پیمانکار"],
    ["consultant_approved", "مشاور"],
    ["employer_approved", "کارفرما"],
  ];

  return (
    <FormDialog title={statement ? "ویرایش صورت‌وضعیت" : "صورت‌وضعیت جدید"} onClose={onClose} onSubmit={submit} saving={saving} error={apiError} width="max-w-2xl">
      <FormSection title="مشخصات">
        {needsContractPicker && (
          <Field label="قرارداد" htmlFor="statement-contract" required error={errors.contract} className="to-field--wide">
            <RemoteSelect id="statement-contract" value={selectedContractId} onChange={(value) => setSelectedContractId(value)} search={searchContracts} placeholder="جست‌وجوی نام پروژه، شماره یا پیمانکار…" invalid={Boolean(errors.contract)} />
          </Field>
        )}
        <Field label="نوع" htmlFor="statement-type" className="to-field--wide">
          <Segmented block value={form.type} options={TYPES} onChange={(value) => update({ type: value as StatementType })} />
        </Field>
        <Field label="بخش" htmlFor="statement-section" className="to-field--wide">
          <Select id="statement-section" value={form.section ?? ""} onChange={(value) => update({ section: (value || null) as StatementSection | null })} options={[{ value: "", label: "بدون بخش" }, ...SECTIONS.map((value) => ({ value, label: value }))]} />
        </Field>
        <Field label="شماره صورت‌وضعیت" htmlFor="statement-no" required error={errors.statement_no} hint="متن آزاد: ۱، ۱-۱، قطعی، ۳ (قطعی)">
          <Input id="statement-no" dir="ltr" value={form.statement_no ?? ""} onChange={(event) => update({ statement_no: event.target.value })} status={errors.statement_no ? "error" : undefined} autoFocus={!needsContractPicker} />
        </Field>
        <Field label="مبلغ" htmlFor="statement-amount" required error={errors.amount}>
          <MoneyInput id="statement-amount" value={form.amount} onChange={(value) => update({ amount: value })} invalid={Boolean(errors.amount)} />
        </Field>
        <Field label="صورت‌وضعیت قطعی است" htmlFor="statement-final" className="to-field--inline">
          <Switch id="statement-final" checked={form.is_final ?? false} onChange={(checked) => update({ is_final: checked })} />
        </Field>
      </FormSection>

      <FormSection title="دورهٔ کارکرد" description="«از تاریخ» خودکار از پایان دورهٔ قبلیِ همین نوع پر می‌شود.">
        <Field label="از تاریخ" htmlFor="statement-from" error={errors.period_from}>
          <JalaliDateInput id="statement-from" value={form.period_from} onChange={(value) => update({ period_from: value })} invalid={Boolean(errors.period_from)} />
        </Field>
        <Field label="تا تاریخ" htmlFor="statement-to" error={errors.period_to}>
          <JalaliDateInput id="statement-to" value={form.period_to} onChange={(value) => update({ period_to: value })} placeholder="1404/01/30" invalid={Boolean(errors.period_to)} />
        </Field>
      </FormSection>

      <FormSection title="گردش تأیید" description="با ثبت هر تأیید، تاریخ آن خودکار ثبت می‌شود.">
        <div className="to-approvals">
          {approvals.map(([key, label], index) => (
            <Checkbox key={String(key)} checked={Boolean(form[key])} onChange={(event) => update({ [key]: event.target.checked } as Partial<StatementInput>)}>
              <span className="to-approvals__step">{index + 1}</span> تأیید {label}
            </Checkbox>
          ))}
        </div>
      </FormSection>
    </FormDialog>
  );
}
