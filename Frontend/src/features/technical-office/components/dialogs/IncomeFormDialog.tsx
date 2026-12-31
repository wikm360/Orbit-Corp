"use client";

/** Create/edit an income letter: editable deduction rates with a receipt-style live calculation next to the form. */

import { Input, Modal } from "antd";
import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";

import { downloadTechnicalOfficeFile, technicalOfficeApi } from "../../api/technicalOfficeApi";
import { useToast } from "@/shared/records/hooks/useToast";
import { formatNumber, formatRial, isValidJalaliDate, previewIncome } from "../../lib/format";
import type { Income, IncomeInput } from "../../types";
import { Field, FormSection } from "@/shared/records/form/FormField";
import { JalaliDateInput } from "@/shared/records/form/JalaliDateInput";
import { MoneyInput } from "@/shared/records/form/MoneyInput";
import { RemoteSelect, type RemoteOption } from "@/shared/records/form/RemoteSelect";
import { FormDialog } from "./DialogFrame";

type OverrideKey = "insurance_amount" | "goodwork_amount" | "commitment_amount" | "vat_amount";
type RateKey = "insurance_rate" | "goodwork_rate" | "commitment_rate" | "vat_rate";

const DEDUCTIONS: { label: string; rate: RateKey; amount: OverrideKey; preview: "insurance" | "goodwork" | "commitment" | "vat" }[] = [
  { label: "بیمهٔ پیمانکار", rate: "insurance_rate", amount: "insurance_amount", preview: "insurance" },
  { label: "سپردهٔ حسن انجام کار", rate: "goodwork_rate", amount: "goodwork_amount", preview: "goodwork" },
  { label: "سپردهٔ حسن انجام تعهدات", rate: "commitment_rate", amount: "commitment_amount", preview: "commitment" },
  { label: "مالیات بر ارزش افزوده", rate: "vat_rate", amount: "vat_amount", preview: "vat" },
];

async function searchStatements(text: string, contractId?: string): Promise<(RemoteOption & { amount: string })[]> {
  const page = await technicalOfficeApi.listStatements({ q: text || undefined, contract_id: contractId, limit: 30, order_by: "created_at", order: "desc" });
  return page.items.map((statement) => ({
    value: statement.id,
    amount: statement.amount,
    label: `${statement.project_name || statement.contract_display_name} — ${statement.contract_no} / ${statement.type} ${statement.statement_no}`,
  }));
}

/** `statementAmount` pre-fills the gross of a new letter when the statement is already known (opened from a statement row). */
export function IncomeFormDialog({ statementId, statementAmount, contractId, income, onClose, onSaved }: { statementId?: string; statementAmount?: string; /** Limits the statement picker to one contract. */ contractId?: string; income?: Income | null; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [savedIncome, setSavedIncome] = useState(income ?? null);
  const [selectedStatementId, setSelectedStatementId] = useState<string | undefined>(statementId ?? income?.statement_id);
  const needsStatementPicker = !statementId && !savedIncome;
  const [form, setForm] = useState({
    gross_amount: income?.gross_amount ?? (statementAmount ? String(statementAmount).replace(/\.00$/, "") : ""),
    letter_no: income?.letter_no ?? "",
    letter_date: income?.letter_date ?? "",
    insurance_rate: income?.insurance_rate ?? "1.6",
    goodwork_rate: income?.goodwork_rate ?? "10",
    commitment_rate: income?.commitment_rate ?? "0",
    vat_rate: income?.vat_rate ?? "10",
    advance_amount: income?.advance_amount ?? "0",
  });
  // A manual deduction amount overrides the rate; absent key = «calculate from the rate».
  const [overrides, setOverrides] = useState<Partial<Record<OverrideKey, string>>>({});
  const [grossTouched, setGrossTouched] = useState(Boolean(income));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [apiError, setApiError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [attachmentFile, setAttachmentFile] = useState<File | null>(null);
  const [removeAttachment, setRemoveAttachment] = useState(false);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewBusy, setPreviewBusy] = useState(false);

  useEffect(() => () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
  }, [previewUrl]);

  const set = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) => setForm((current) => ({ ...current, [key]: value }));

  const preview = useMemo(() => {
    const num = (value: string | undefined) => (value === undefined || value === "" ? null : Number(value));
    return previewIncome({
      gross: Number(form.gross_amount) || 0,
      insuranceRate: Number(form.insurance_rate) || 0,
      goodworkRate: Number(form.goodwork_rate) || 0,
      commitmentRate: Number(form.commitment_rate) || 0,
      advance: Number(form.advance_amount) || 0,
      vatRate: Number(form.vat_rate) || 0,
      overrides: { insurance: num(overrides.insurance_amount), goodwork: num(overrides.goodwork_amount), commitment: num(overrides.commitment_amount), vat: num(overrides.vat_amount) },
    });
  }, [form, overrides]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const next: Record<string, string> = {};
    if (needsStatementPicker && !selectedStatementId) next.statement = "صورت‌وضعیت را انتخاب کنید";
    if (!form.gross_amount || Number(form.gross_amount) === 0) next.gross_amount = "مبلغ ناخالص الزامی است";
    if (form.letter_date && !isValidJalaliDate(form.letter_date)) next.letter_date = "تاریخ معتبر نیست";
    setErrors(next);
    if (Object.keys(next).length > 0) return;
    setSaving(true);
    setApiError(null);
    const payload: IncomeInput = {
      gross_amount: form.gross_amount,
      letter_no: form.letter_no.trim() || null,
      letter_date: form.letter_date || null,
      insurance_rate: form.insurance_rate,
      goodwork_rate: form.goodwork_rate,
      commitment_rate: form.commitment_rate,
      vat_rate: form.vat_rate,
      advance_amount: form.advance_amount || "0",
      insurance_amount: overrides.insurance_amount || null,
      goodwork_amount: overrides.goodwork_amount || null,
      commitment_amount: overrides.commitment_amount || null,
      vat_amount: overrides.vat_amount || null,
    };
    try {
      const saved = savedIncome
        ? await technicalOfficeApi.updateIncome(savedIncome.id, payload)
        : await technicalOfficeApi.createIncome(selectedStatementId!, payload);
      setSavedIncome(saved);
      let updated = saved;
      if (removeAttachment && saved.attachment_name) {
        await technicalOfficeApi.deleteIncomeAttachment(saved.id);
        updated = { ...saved, attachment_name: null, attachment_content_type: null, attachment_size: null };
      } else if (attachmentFile) {
        updated = await technicalOfficeApi.replaceIncomeAttachment(saved.id, attachmentFile);
      }
      setSavedIncome(updated);
      toast.success(savedIncome ? "نامهٔ درآمد ذخیره شد" : "نامهٔ درآمد ثبت شد");
      onSaved();
      onClose();
    } catch (caught) {
      setApiError(caught instanceof Error ? caught.message : "ذخیره ناموفق بود");
    } finally {
      setSaving(false);
    }
  }

  async function previewAttachment() {
    if (!savedIncome?.attachment_name || !/\.(pdf|jpe?g|png|gif|webp)$/i.test(savedIncome.attachment_name)) return;
    setPreviewBusy(true);
    try {
      const blob = await technicalOfficeApi.getIncomeAttachment(savedIncome.id);
      setPreviewUrl(URL.createObjectURL(blob));
    } catch (caught) {
      toast.error(caught, "نمایش پیوست ناموفق بود");
    } finally {
      setPreviewBusy(false);
    }
  }

  async function downloadAttachment() {
    if (!savedIncome?.attachment_name) return;
    try {
      await downloadTechnicalOfficeFile(
        `/technical-office/incomes/${savedIncome.id}/attachment`,
        savedIncome.attachment_name,
      );
    } catch (caught) {
      toast.error(caught, "دانلود پیوست ناموفق بود");
    }
  }

  const receipt = (
    <div className="to-receipt" aria-live="polite">
      <p className="to-receipt__title">محاسبهٔ زنده</p>
      <dl>
        <div><dt>مبلغ ناخالص</dt><dd>{formatNumber(Number(form.gross_amount) || 0)}</dd></div>
        <div data-sign="minus"><dt>بیمه</dt><dd>{formatNumber(preview.insurance)}</dd></div>
        <div data-sign="minus"><dt>حسن انجام کار</dt><dd>{formatNumber(preview.goodwork)}</dd></div>
        <div data-sign="minus"><dt>حسن انجام تعهدات</dt><dd>{formatNumber(preview.commitment)}</dd></div>
        <div data-sign="minus"><dt>پیش‌دریافت</dt><dd>{formatNumber(Number(form.advance_amount) || 0)}</dd></div>
        <div className="to-receipt__sum"><dt>خالص پرداختنی</dt><dd>{formatNumber(preview.netPaid)}</dd></div>
        <div data-sign="plus"><dt>ارزش افزوده</dt><dd>{formatNumber(preview.vat)}</dd></div>
        <div className="to-receipt__total"><dt>خالص بستانکاری</dt><dd>{formatRial(preview.netReceivable)}</dd></div>
      </dl>
      {savedIncome && <p className="to-receipt__note">تجمعی پیش از این نامه: {formatRial(savedIncome.cumulative_gross_before)}</p>}
      <p className="to-receipt__note">مقدار نهایی پس از ذخیره از سرور می‌آید.</p>
    </div>
  );

  return (
    <>
    <FormDialog title={savedIncome ? "ویرایش نامهٔ درآمد" : "ثبت درآمد جدید"} onClose={onClose} onSubmit={submit} saving={saving} error={apiError} side={receipt} width="max-w-4xl">
      <FormSection title="صورت‌وضعیت و نامه">
        {needsStatementPicker && (
          <Field label="صورت‌وضعیت" htmlFor="income-statement" required error={errors.statement} className="to-field--wide">
            <RemoteSelect
              id="income-statement"
              value={selectedStatementId}
              search={(text) => searchStatements(text, contractId)}
              placeholder="جست‌وجوی پروژه، شمارهٔ قرارداد یا شمارهٔ صورت‌وضعیت…"
              invalid={Boolean(errors.statement)}
              onChange={(value, option) => {
                setSelectedStatementId(value);
                const amount = (option as (RemoteOption & { amount?: string }) | undefined)?.amount;
                if (amount && !grossTouched) set("gross_amount", String(amount).replace(/\.00$/, ""));
              }}
            />
          </Field>
        )}
        <Field label="مبلغ ناخالص" htmlFor="income-gross" required error={errors.gross_amount}>
          <MoneyInput id="income-gross" value={form.gross_amount} onChange={(value) => { setGrossTouched(true); set("gross_amount", value); }} invalid={Boolean(errors.gross_amount)} />
        </Field>
        <Field label="کسر پیش‌دریافت" htmlFor="income-advance">
          <MoneyInput id="income-advance" value={form.advance_amount} onChange={(value) => set("advance_amount", value)} showWords={false} />
        </Field>
        <Field label="شمارهٔ نامه" htmlFor="income-letter-no" hint="خالی = خودکار">
          <Input id="income-letter-no" dir="ltr" value={form.letter_no} onChange={(event) => set("letter_no", event.target.value)} placeholder="خودکار" />
        </Field>
        <Field label="تاریخ نامه" htmlFor="income-letter-date" error={errors.letter_date} hint="خالی = امروز">
          <JalaliDateInput id="income-letter-date" value={form.letter_date} onChange={(value) => set("letter_date", value)} invalid={Boolean(errors.letter_date)} />
        </Field>
      </FormSection>

      <FormSection title="کسورات و مالیات" description="نرخ‌ها قابل ویرایش‌اند. برای هر ردیف می‌توان به‌جای نرخ، مبلغ را دستی وارد کرد.">
        <div className="to-deductions" role="table" aria-label="کسورات">
          {DEDUCTIONS.map((row) => {
            const manual = overrides[row.amount] !== undefined;
            return (
              <div key={row.rate} className="to-deductions__row" role="row">
                <span className="to-deductions__label" role="cell">{row.label}</span>
                <span className="to-deductions__rate" role="cell">
                  <Input aria-label={`نرخ ${row.label}`} dir="ltr" inputMode="decimal" suffix="٪" disabled={manual} value={form[row.rate]} onChange={(event) => set(row.rate, event.target.value.replace(/[^\d.]/g, ""))} />
                </span>
                <span className="to-deductions__amount" role="cell">
                  {manual ? (
                    <MoneyInput value={overrides[row.amount]} onChange={(value) => setOverrides((current) => ({ ...current, [row.amount]: value }))} showWords={false} aria-label={`مبلغ دستی ${row.label}`} />
                  ) : (
                    <span className="to-deductions__calc" dir="ltr">{formatNumber(preview[row.preview])}</span>
                  )}
                </span>
                <button
                  type="button"
                  className="to-link"
                  onClick={() => setOverrides((current) => {
                    const next = { ...current };
                    if (manual) delete next[row.amount];
                    else next[row.amount] = String(preview[row.preview]);
                    return next;
                  })}
                >
                  {manual ? "محاسبهٔ خودکار" : "مبلغ دستی"}
                </button>
              </div>
            );
          })}
        </div>
      </FormSection>

      <FormSection title="پیوست درآمد" description="یک فایل برای این درآمد بارگذاری کنید. انتخاب فایل تازه، پیوست فعلی را جایگزین می‌کند.">
        {savedIncome?.attachment_name && !removeAttachment && (
          <div className="to-attachment">
            <span className="to-attachment__name" title={savedIncome.attachment_name}>{savedIncome.attachment_name}</span>
            {/\.(pdf|jpe?g|png|gif|webp)$/i.test(savedIncome.attachment_name) && (
              <button type="button" className="to-link" disabled={previewBusy} onClick={() => void previewAttachment()}>
                {previewBusy ? "در حال دریافت…" : "نمایش"}
              </button>
            )}
            <button type="button" className="to-link" onClick={() => void downloadAttachment()}>دانلود</button>
            <button type="button" className="to-link" onClick={() => { setRemoveAttachment(true); setAttachmentFile(null); }}>
              حذف پیوست
            </button>
          </div>
        )}
        {removeAttachment && <p className="to-field__hint">پیوست فعلی پس از ذخیره حذف می‌شود.</p>}
        <Field label={savedIncome?.attachment_name && !removeAttachment ? "جایگزینی پیوست" : "انتخاب فایل"} htmlFor="income-attachment" hint="حداکثر اندازهٔ مجاز در سرور اعمال می‌شود.">
          <input
            id="income-attachment"
            type="file"
            onChange={(event) => {
              setAttachmentFile(event.target.files?.[0] ?? null);
              if (event.target.files?.length) setRemoveAttachment(false);
            }}
          />
        </Field>
        {attachmentFile && <p className="to-field__hint">فایل انتخاب‌شده: {attachmentFile.name}</p>}
      </FormSection>
    </FormDialog>
    <Modal
      title={savedIncome?.attachment_name ?? "پیوست درآمد"}
      open={Boolean(previewUrl)}
      onCancel={() => setPreviewUrl(null)}
      footer={null}
      width="min(92vw, 1100px)"
      destroyOnHidden
    >
      {previewUrl && <iframe title="پیوست درآمد" src={previewUrl} className="to-attachment__preview" />}
    </Modal>
    </>
  );
}
