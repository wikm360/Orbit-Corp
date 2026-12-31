"use client";

import { AutoComplete, Input } from "antd";
import { useState, type FormEvent } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Modal } from "@/shared/components/ui/Modal";
import { Field } from "@/shared/records/form/FormField";
import { JalaliDateInput } from "@/shared/records/form/JalaliDateInput";
import { MoneyInput } from "@/shared/records/form/MoneyInput";
import { useToast } from "@/shared/records/hooks/useToast";
import { formatRial } from "@/shared/records/lib/format";
import { formatJalali, parseJalali, todayJalali } from "@/shared/records/lib/jalali";

import { commerceApi } from "../api/commerceApi";
import { useBasics } from "../hooks/useCommerce";
import { lineAmount, num, plain, vatOf } from "../lib/math";
import type { Purchase, Source } from "../types";
import { CreatableSelect } from "./CreatableSelect";
import { QuantityInput } from "./QuantityInput";

function today(): string {
  const { year, month, day } = todayJalali();
  return formatJalali(year, month, day);
}

const UNITS = ["کیلو", "تن", "متر مکعب", "متر", "عدد", "لیتر"].map((value) => ({ value }));

/** A purchase, or (`source="production"`) goods the company made itself: no supplier, no VAT, cost optional. */
export function PurchaseDialog({ purchase, source = purchase?.source ?? "purchase", preset, onClose, onSaved }: { purchase?: Purchase; source?: Source; preset?: { productId?: string; date?: string }; onClose: () => void; onSaved: (saved: Purchase) => void }) {
  const made = source === "production";
  const toast = useToast();
  const basics = useBasics();
  const [form, setForm] = useState(() => ({
    product_id: purchase?.product_id ?? preset?.productId,
    supplier_id: purchase?.supplier_id ?? undefined,
    date: purchase?.date ?? preset?.date ?? today(),
    quantity: purchase ? plain(purchase.quantity) : "",
    unit_price: purchase?.unit_price ? plain(purchase.unit_price) : "",
    vat_rate: purchase ? plain(purchase.vat_rate) : "10",
    doc_no: purchase?.doc_no ?? "",
    note: purchase?.note ?? "",
  }));
  const [submitted, setSubmitted] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (patch: Partial<typeof form>) => setForm((current) => ({ ...current, ...patch }));

  const product = basics.products.find((item) => item.id === form.product_id);
  // The unit is asked only for a product that has no records yet (a new one is created as کیلو).
  const [unitDraft, setUnitDraft] = useState<string | null>(null);
  const unit = unitDraft ?? product?.unit ?? "کیلو";
  const amount = lineAmount(num(form.quantity), num(form.unit_price));
  const vat = vatOf(amount, num(form.vat_rate));
  const missing = {
    product_id: !form.product_id,
    supplier_id: !made && !form.supplier_id,
    date: !parseJalali(form.date),
    quantity: !(num(form.quantity) > 0),
    unit_price: !made && !(num(form.unit_price) > 0),
  };
  const bad = (key: keyof typeof missing) => (submitted && missing[key] ? "الزامی است" : null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSubmitted(true);
    setError(null);
    if (Object.values(missing).some(Boolean)) return;
    setSaving(true);
    try {
      if (product && !product.used && unit.trim() && unit.trim() !== product.unit) {
        await commerceApi.saveProduct({ name: product.name, unit: unit.trim() }, product.id);
      }
      const saved = await commerceApi.savePurchase(
        { ...form, source, product_id: form.product_id!, supplier_id: made ? null : form.supplier_id!, unit_price: form.unit_price || null, vat_rate: made ? "0" : form.vat_rate || "0", doc_no: form.doc_no.trim() || null, note: form.note.trim() || null },
        purchase?.id,
      );
      toast.success(made ? "تولید ثبت شد" : "خرید ثبت شد");
      onSaved(saved);
      onClose();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "ثبت ناموفق بود");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal isOpen onClose={onClose} title={made ? (purchase ? "ویرایش تولید" : "تولید جدید") : purchase ? "ویرایش خرید" : "خرید جدید"} maxWidthClassName="max-w-2xl">
      <form onSubmit={submit} noValidate>
        <div className="to-form-grid">
          <Field label="کالا" htmlFor="p-product" required error={bad("product_id")} hint={purchase ? "برای تغییر کالا، این ردیف را ابطال و دوباره ثبت کنید." : undefined}>
            <CreatableSelect
              id="p-product"
              placeholder="نام کالا را بنویسید"
              disabled={Boolean(purchase)}
              invalid={Boolean(bad("product_id"))}
              value={form.product_id}
              options={basics.products.map((item) => ({ value: item.id, label: item.name }))}
              onChange={(value) => {
                setUnitDraft(null);
                set({ product_id: value });
              }}
              onCreate={async (name) => {
                const created = await commerceApi.saveProduct({ name, unit: "کیلو" });
                await basics.reload();
                return created.id;
              }}
            />
          </Field>
          {!made && (
            <Field label="فروشنده" htmlFor="p-supplier" required error={bad("supplier_id")}>
              <CreatableSelect
                id="p-supplier"
                placeholder="نام فروشنده"
                invalid={Boolean(bad("supplier_id"))}
                value={form.supplier_id}
                options={basics.parties.map((item) => ({ value: item.id, label: item.name }))}
                onChange={(value) => set({ supplier_id: value })}
                onCreate={async (name) => {
                  const created = await commerceApi.saveParty({ name });
                  await basics.reload();
                  return created.id;
                }}
              />
            </Field>
          )}
          {product && !product.used && (
            <Field label="واحد کالا" htmlFor="p-unit">
              <AutoComplete id="p-unit" value={unit} options={UNITS} maxLength={30} onChange={setUnitDraft} style={{ width: "100%" }} />
            </Field>
          )}
          <Field label={made ? "تاریخ تولید" : "تاریخ خرید"} htmlFor="p-date" required error={bad("date")}>
            <JalaliDateInput id="p-date" value={form.date} onChange={(date) => set({ date })} />
          </Field>
          <Field label={`مقدار (${unit})`} htmlFor="p-qty" required error={bad("quantity")}>
            <QuantityInput id="p-qty" unit={unit} value={form.quantity} onChange={(quantity) => set({ quantity })} invalid={Boolean(bad("quantity"))} />
          </Field>
          <Field label={made ? "بهای تمام‌شدهٔ هر واحد (اختیاری)" : "فی خرید (بدون ارزش افزوده)"} htmlFor="p-price" required={!made} error={bad("unit_price")} hint={made ? "اگر هنوز معلوم نیست خالی بگذارید؛ سود فروشِ آن «نامشخص» می‌ماند تا وارد شود." : undefined}>
            <MoneyInput id="p-price" value={form.unit_price} onChange={(unit_price) => set({ unit_price })} invalid={Boolean(bad("unit_price"))} showWords={false} />
          </Field>
          {!made && (
            <Field label="درصد ارزش افزوده" htmlFor="p-vat">
              <QuantityInput id="p-vat" unit="٪" value={form.vat_rate} onChange={(vat_rate) => set({ vat_rate })} />
            </Field>
          )}
          <Field label={made ? "شماره سند" : "شماره سند خرید"} htmlFor="p-doc" hint="بعداً که مالی ثبت کرد هم می‌شود وارد کرد.">
            <Input id="p-doc" value={form.doc_no} maxLength={60} onChange={(event) => set({ doc_no: event.target.value })} />
          </Field>
          <Field label="توضیحات" htmlFor="p-note">
            <Input id="p-note" value={form.note} maxLength={1000} onChange={(event) => set({ note: event.target.value })} />
          </Field>
        </div>
        {made ? (
          num(form.unit_price) > 0 && (
            <dl className="com-summary">
              <div className="com-summary__main"><dt>بهای کل تولید</dt><dd>{formatRial(amount)}</dd></div>
            </dl>
          )
        ) : (
          <dl className="com-summary">
            <div><dt>مبلغ</dt><dd>{formatRial(amount)}</dd></div>
            <div><dt>ارزش افزوده</dt><dd>{formatRial(vat)}</dd></div>
            <div className="com-summary__main"><dt>جمع خرید</dt><dd>{formatRial(amount + vat)}</dd></div>
          </dl>
        )}
        {error && <p className="to-dialog__error" role="alert">{error}</p>}
        <div className="to-dialog__footer">
          <Button variant="ghost" onClick={onClose} disabled={saving}>انصراف</Button>
          <Button type="submit" isLoading={saving}>ذخیره</Button>
        </div>
      </form>
    </Modal>
  );
}
