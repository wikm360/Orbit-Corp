"use client";

/** A sale: choose the product, tick the purchases it comes from, say how much from each. */

import { Checkbox, Input, Spin } from "antd";
import { useEffect, useState, type FormEvent } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Modal } from "@/shared/components/ui/Modal";
import { Field } from "@/shared/records/form/FormField";
import { JalaliDateInput } from "@/shared/records/form/JalaliDateInput";
import { MoneyInput } from "@/shared/records/form/MoneyInput";
import { useToast } from "@/shared/records/hooks/useToast";
import { formatNumber, formatRial, toFa } from "@/shared/records/lib/format";
import { runSoon } from "@/shared/records/lib/defer";
import { formatJalali, parseJalali, todayJalali } from "@/shared/records/lib/jalali";

import { commerceApi } from "../api/commerceApi";
import { useBasics, useCanWrite } from "../hooks/useCommerce";
import { lineAmount, num, plain, round3, vatOf } from "../lib/math";
import type { Lot, Sale } from "../types";
import { CreatableSelect } from "./CreatableSelect";
import { PurchaseDialog } from "./PurchaseDialog";
import { QuantityInput } from "./QuantityInput";

function today(): string {
  const { year, month, day } = todayJalali();
  return formatJalali(year, month, day);
}

export interface SalePreset {
  productId?: string;
  purchaseId?: string;
}

export function SaleDialog({ sale, preset, onClose, onSaved }: { sale?: Sale; preset?: SalePreset; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const basics = useBasics();
  const canWrite = useCanWrite();
  const [producing, setProducing] = useState(false);
  const [form, setForm] = useState(() => ({
    product_id: sale?.product_id ?? preset?.productId,
    buyer_id: sale?.buyer_id,
    date: sale?.date ?? today(),
    unit_price: sale ? plain(sale.unit_price) : "",
    vat_rate: sale ? plain(sale.vat_rate) : "10",
    doc_no: sale?.doc_no ?? "",
    note: sale?.note ?? "",
  }));
  // purchase id → typed quantity; a key being present means the purchase is ticked.
  const [picked, setPicked] = useState<Record<string, string>>(() =>
    Object.fromEntries(sale?.allocations.map((a) => [a.purchase_id, plain(a.quantity)]) ?? []),
  );
  const [lots, setLots] = useState<Lot[] | null>(null);
  const [submitted, setSubmitted] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (patch: Partial<typeof form>) => setForm((current) => ({ ...current, ...patch }));

  const productId = form.product_id;
  const saleId = sale?.id;
  const presetPurchase = preset?.purchaseId;
  useEffect(() => {
    if (!productId) return;
    let live = true;
    const cancel = runSoon(() => {
      setLots(null);
      commerceApi
        .lots(productId, saleId)
        .then((result) => {
          if (!live) return;
          setLots(result);
          // Only one possible source (or the one the user clicked «فروش» on): tick it for them.
          const auto = result.find((lot) => lot.purchase_id === presetPurchase) ?? (result.length === 1 ? result[0] : undefined);
          if (!saleId && auto) setPicked({ [auto.purchase_id]: "" });
        })
        .catch((caught) => live && setError(caught instanceof Error ? caught.message : "دریافت خریدها ناموفق بود"));
    });
    return () => {
      live = false;
      cancel();
    };
  }, [productId, saleId, presetPurchase]);

  const product = basics.products.find((item) => item.id === productId);
  const unit = product?.unit ?? "";
  const chosen = (lots ?? []).filter((lot) => lot.purchase_id in picked);
  const quantity = round3(chosen.reduce((sum, lot) => sum + num(picked[lot.purchase_id]), 0));
  const amount = lineAmount(quantity, num(form.unit_price));
  const vat = vatOf(amount, num(form.vat_rate));
  const costKnown = chosen.every((lot) => lot.unit_price !== null);
  const cost = chosen.reduce((sum, lot) => sum + lineAmount(num(picked[lot.purchase_id]), num(lot.unit_price)), 0);
  const profit = amount - cost;

  const lotProblem = (lot: Lot): string | null => {
    if (!(lot.purchase_id in picked)) return null;
    if (num(picked[lot.purchase_id]) > num(lot.remaining_quantity)) return "بیشتر از مانده است";
    if (parseJalali(form.date) && lot.date > form.date) return "تاریخ ورود این کالا بعد از تاریخ فروش است";
    if (submitted && !(num(picked[lot.purchase_id]) > 0)) return "مقدار را وارد کنید";
    return null;
  };
  const missing = {
    product_id: !productId,
    buyer_id: !form.buyer_id,
    date: !parseJalali(form.date),
    unit_price: !(num(form.unit_price) > 0),
    lots: chosen.length === 0,
  };
  const bad = (key: keyof typeof missing) => (submitted && missing[key] ? "الزامی است" : null);
  const invalidLots = chosen.some((lot) => !(num(picked[lot.purchase_id]) > 0) || num(picked[lot.purchase_id]) > num(lot.remaining_quantity) || lot.date > form.date);

  function toggle(lot: Lot, on: boolean) {
    setPicked((current) => {
      const next = { ...current };
      if (on) next[lot.purchase_id] = next[lot.purchase_id] ?? "";
      else delete next[lot.purchase_id];
      return next;
    });
  }

  /** Sold straight off the plant: record the production, then take the whole of it in this sale. */
  async function takeProduced(lot: { id: string; quantity: string }) {
    void basics.reload();
    try {
      setLots(await commerceApi.lots(productId!, saleId));
      // Rows that were ticked automatically but never given a quantity would block the sale: drop them.
      setPicked((current) => ({ ...Object.fromEntries(Object.entries(current).filter(([, typed]) => num(typed) > 0)), [lot.id]: plain(lot.quantity) }));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "دریافت موجودی ناموفق بود");
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSubmitted(true);
    setError(null);
    if (Object.values(missing).some(Boolean) || invalidLots) return;
    setSaving(true);
    try {
      await commerceApi.saveSale(
        {
          ...form,
          product_id: productId!,
          buyer_id: form.buyer_id!,
          vat_rate: form.vat_rate || "0",
          doc_no: form.doc_no.trim() || null,
          note: form.note.trim() || null,
          allocations: chosen.map((lot) => ({ purchase_id: lot.purchase_id, quantity: picked[lot.purchase_id]! })),
        },
        sale?.id,
      );
      toast.success("فروش ثبت شد");
      onSaved();
      onClose();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "ثبت ناموفق بود");
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <Modal isOpen onClose={onClose} title={sale ? "ویرایش فروش" : "فروش جدید"} maxWidthClassName="max-w-4xl">
        <form onSubmit={submit} noValidate>
          <div className="to-form-grid">
            <Field label="کالا" htmlFor="s-product" required error={bad("product_id")}>
              <CreatableSelect
                id="s-product"
                placeholder="کدام کالا را می‌فروشید؟"
                disabled={Boolean(sale)}
                invalid={Boolean(bad("product_id"))}
                value={productId}
                options={basics.products.map((item) => ({ value: item.id, label: item.name }))}
                onChange={(value) => {
                  set({ product_id: value });
                  setPicked({});
                  setLots(null);
                }}
              />
            </Field>
            <Field label="خریدار" htmlFor="s-buyer" required error={bad("buyer_id")}>
              <CreatableSelect
                id="s-buyer"
                placeholder="نام خریدار"
                invalid={Boolean(bad("buyer_id"))}
                value={form.buyer_id}
                options={basics.parties.map((item) => ({ value: item.id, label: item.name }))}
                onChange={(value) => set({ buyer_id: value })}
                onCreate={async (name) => {
                  const created = await commerceApi.saveParty({ name });
                  await basics.reload();
                  return created.id;
                }}
              />
            </Field>
            <Field label="تاریخ فروش" htmlFor="s-date" required error={bad("date")}>
              <JalaliDateInput id="s-date" value={form.date} onChange={(date) => set({ date })} />
            </Field>
            <Field label="فی فروش (بدون ارزش افزوده)" htmlFor="s-price" required error={bad("unit_price")}>
              <MoneyInput id="s-price" value={form.unit_price} onChange={(unit_price) => set({ unit_price })} invalid={Boolean(bad("unit_price"))} showWords={false} />
            </Field>
          </div>

          <fieldset className="com-lots">
            <legend>از کدام خرید یا تولید فروخته می‌شود؟</legend>
            {!productId ? (
              <p className="com-lots__note">اول کالا را انتخاب کنید.</p>
            ) : lots === null ? (
              <p className="com-lots__note"><Spin size="small" /></p>
            ) : lots.length === 0 ? (
              <p className="com-lots__note">از این کالا موجودی نمانده است.</p>
            ) : (
              <div className="com-lots__scroll">
                <table>
                  <thead>
                    <tr><th aria-label="انتخاب" /><th>تاریخ</th><th>منبع</th><th>فی تمام‌شده (ریال)</th><th>مانده</th><th>مقدار فروش</th><th>مانده بعد</th></tr>
                  </thead>
                  <tbody>
                    {lots.map((lot) => {
                      const on = lot.purchase_id in picked;
                      const problem = lotProblem(lot);
                      const left = round3(num(lot.remaining_quantity) - num(picked[lot.purchase_id]));
                      return (
                        <tr key={lot.purchase_id} data-on={on || undefined}>
                          <td><Checkbox checked={on} onChange={(event) => toggle(lot, event.target.checked)} aria-label={`${lot.date} ${lot.supplier_name}`} /></td>
                          <td>{toFa(lot.date)}</td>
                          <td>{lot.supplier_name}</td>
                          <td>{lot.unit_price === null ? <span className="com-pending">نامعلوم</span> : formatNumber(lot.unit_price)}</td>
                          <td>{formatNumber(lot.remaining_quantity)}</td>
                          <td className="com-lots__qty">
                            <div>
                              <QuantityInput aria-label={`مقدار از ${lot.supplier_name} ${lot.date}`} unit={unit} invalid={Boolean(problem)} value={picked[lot.purchase_id] ?? ""} onChange={(value) => setPicked((current) => ({ ...current, [lot.purchase_id]: value }))} />
                              <button type="button" className="to-link" onClick={() => setPicked((current) => ({ ...current, [lot.purchase_id]: plain(lot.remaining_quantity) }))}>همه</button>
                            </div>
                            {problem && <p className="to-field__error" role="alert">{problem}</p>}
                          </td>
                          <td>{on && left >= 0 ? formatNumber(left) : "—"}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
            {canWrite && productId && (
              <button type="button" className="to-link com-lots__produce" onClick={() => setProducing(true)}>＋ همین الان تولید شده؟ ثبت تولید</button>
            )}
            {bad("lots") && <p className="to-field__error" role="alert">دست‌کم یک ردیف را انتخاب کنید.</p>}
          </fieldset>

          <div className="to-form-grid">
            <Field label="درصد ارزش افزوده" htmlFor="s-vat">
              <QuantityInput id="s-vat" unit="٪" value={form.vat_rate} onChange={(vat_rate) => set({ vat_rate })} />
            </Field>
            <Field label="شماره سند فروش" htmlFor="s-doc">
              <Input id="s-doc" value={form.doc_no} maxLength={60} onChange={(event) => set({ doc_no: event.target.value })} />
            </Field>
            <Field label="توضیحات" htmlFor="s-note" className="to-field--wide">
              <Input id="s-note" value={form.note} maxLength={1000} onChange={(event) => set({ note: event.target.value })} />
            </Field>
          </div>

          <dl className="com-summary" aria-live="polite">
            <div><dt>مقدار کل</dt><dd>{formatNumber(quantity)} {unit}</dd></div>
            <div><dt>مبلغ فروش</dt><dd>{formatRial(amount)}</dd></div>
            <div><dt>ارزش افزوده</dt><dd>{formatRial(vat)}</dd></div>
            <div className="com-summary__main"><dt>جمع فروش</dt><dd>{formatRial(amount + vat)}</dd></div>
            {quantity > 0 && num(form.unit_price) > 0 && (
              costKnown ? (
                <div data-tone={profit >= 0 ? "good" : "bad"}><dt>{profit >= 0 ? "سود" : "زیان"}</dt><dd>{formatRial(Math.abs(profit))}</dd></div>
              ) : (
                <div><dt>سود</dt><dd>نامشخص (بهای تولید وارد نشده)</dd></div>
              )
            )}
          </dl>
          {error && <p className="to-dialog__error" role="alert">{error}</p>}
          <div className="to-dialog__footer">
            <Button variant="ghost" onClick={onClose} disabled={saving}>انصراف</Button>
            <Button type="submit" isLoading={saving}>ثبت فروش</Button>
          </div>
        </form>
      </Modal>
    {/* Outside the sale form: a portal still bubbles its submit event through React parents. */}
    {producing && <PurchaseDialog source="production" preset={{ productId, date: parseJalali(form.date) ? form.date : undefined }} onClose={() => setProducing(false)} onSaved={(saved) => void takeProduced(saved)} />}
    </>
  );
}
