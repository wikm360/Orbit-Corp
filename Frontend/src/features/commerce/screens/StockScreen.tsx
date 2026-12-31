"use client";

/** انبار — what is on hand, per product, with the purchases it sits in. */

import { Input, Table } from "antd";
import type { ColumnsType } from "antd/es/table";
import { Download, Plus, Search } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { PageHeader } from "@/shared/components/PageHeader";
import { Button } from "@/shared/components/ui/Button";
import { JalaliDateInput } from "@/shared/records/form/JalaliDateInput";
import { useRemoteList } from "@/shared/records/hooks/useRemoteList";
import { formatNumber, formatRial, toFa } from "@/shared/records/lib/format";
import { parseJalali } from "@/shared/records/lib/jalali";
import { KpiStrip } from "@/shared/records/kit";

import { commerceApi } from "../api/commerceApi";
import { LedgerDrawer } from "../components/LedgerDrawer";
import { PurchaseDialog } from "../components/PurchaseDialog";
import { SaleDialog, type SalePreset } from "../components/SaleDialog";
import { useCanWrite, useExport } from "../hooks/useCommerce";
import type { Source, StockRow } from "../types";

export function StockScreen() {
  const canWrite = useCanWrite();
  const exportFile = useExport();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [search, setSearch] = useState("");
  const [ledger, setLedger] = useState<string | null>(null);
  const [selling, setSelling] = useState<SalePreset | null>(null);
  const [adding, setAdding] = useState<Source | null>(null);
  const period = { date_from: parseJalali(from) ? from : undefined, date_to: parseJalali(to) ? to : undefined };
  const { data, loading, error, reload } = useRemoteList(() => commerceApi.stock(period), JSON.stringify(period));

  const needle = search.trim().toLocaleLowerCase("fa-IR");
  const rows = (data?.items ?? []).filter((row) => !needle || row.product_name.toLocaleLowerCase("fa-IR").includes(needle));
  const missing = (data?.purchases_missing_doc ?? 0) + (data?.sales_missing_doc ?? 0);
  const scoped = period.date_from || period.date_to ? "در بازه" : "از ابتدا";

  const columns: ColumnsType<StockRow> = [
    { title: "کالا", key: "product", render: (_, row) => <button type="button" className="to-link to-link-strong" onClick={() => setLedger(row.product_id)} title="دیدن کاردکس">{row.product_name}</button> },
    { title: "واحد", dataIndex: "unit", key: "unit" },
    { title: "کل ورود", key: "in", render: (_, row) => formatNumber(row.purchased_quantity) },
    { title: "کل فروش", key: "out", render: (_, row) => formatNumber(row.sold_quantity) },
    { title: "موجودی", key: "left", render: (_, row) => <strong className={Number(row.remaining_quantity) === 0 ? "to-muted" : undefined}>{formatNumber(row.remaining_quantity)}</strong> },
    { title: "ارزش موجودی (ریال)", key: "value", render: (_, row) => (
      <>
        {formatNumber(row.stock_value)}
        {Number(row.unpriced_quantity) > 0 && <div className="com-pending">{formatNumber(row.unpriced_quantity)} {row.unit} بدون بها</div>}
      </>
    ) },
    {
      title: "",
      key: "actions",
      align: "left",
      render: (_, row) => (
        <span className="to-inline-actions">
          <button type="button" className="to-link" onClick={() => setLedger(row.product_id)}>کاردکس</button>
          {canWrite && <Button size="sm" variant="secondary" disabled={row.lots.length === 0} onClick={() => setSelling({ productId: row.product_id })}>فروش</Button>}
        </span>
      ),
    },
  ];

  return (
    <div className="to-page">
      <PageHeader
        title="انبار بازرگانی"
        description="موجودی هر کالا از روی خرید، تولید و فروش محاسبه می‌شود."
        actions={
          <div className="com-actions">
            <Button variant="secondary" onClick={() => void exportFile("workbook", {}, "بازرگانی")}><Download className="h-4 w-4" aria-hidden="true" />خروجی کامل</Button>
            {canWrite && <Button variant="secondary" onClick={() => setAdding("purchase")}><Plus className="h-4 w-4" aria-hidden="true" />خرید جدید</Button>}
            {canWrite && <Button variant="secondary" onClick={() => setAdding("production")}><Plus className="h-4 w-4" aria-hidden="true" />تولید جدید</Button>}
            {canWrite && <Button onClick={() => setSelling({})}><Plus className="h-4 w-4" aria-hidden="true" />فروش جدید</Button>}
          </div>
        }
      />
      <div className="com-period">
        <span className="to-muted">بازهٔ فروش و سود:</span>
        <JalaliDateInput value={from} onChange={setFrom} placeholder="از تاریخ" aria-label="از تاریخ" />
        <JalaliDateInput value={to} onChange={setTo} placeholder="تا تاریخ" aria-label="تا تاریخ" />
      </div>
      <KpiStrip
        items={[
          { label: "ارزش موجودی فعلی", value: formatRial(data?.stock_value), hint: "به بهای خرید، بدون ارزش افزوده" },
          { label: `خرید ${scoped}`, value: formatRial(data?.purchase_amount), hint: "بدون ارزش افزوده" },
          { label: `فروش ${scoped}`, value: formatRial(data?.sale_amount), hint: "بدون ارزش افزوده" },
          { label: `سود ${scoped}`, value: formatRial(data?.profit), tone: Number(data?.profit ?? 0) < 0 ? "bad" : "good", hint: data?.sales_unknown_cost ? `${toFa(String(data.sales_unknown_cost))} فروش با بهای نامعلوم حساب نشده` : undefined },
          {
            label: "ردیف بدون شماره سند",
            value: toFa(String(missing)),
            tone: missing > 0 ? "warn" : "default",
            hint: (
              <>
                <Link className="to-link" href="/commerce/purchases?missing_doc=true">خرید: {toFa(String(data?.purchases_missing_doc ?? 0))}</Link>
                <Link className="to-link" href="/commerce/sales?missing_doc=true">فروش: {toFa(String(data?.sales_missing_doc ?? 0))}</Link>
              </>
            ),
          },
        ]}
      />
      <div className="to-toolbar__row">
        <Input className="to-search" allowClear value={search} onChange={(event) => setSearch(event.target.value)} placeholder="جست‌وجوی کالا…" aria-label="جست‌وجوی کالا" prefix={<Search className="h-4 w-4 text-[var(--text-muted)]" aria-hidden="true" />} />
        <span className="to-toolbar__spacer" />
        <Button variant="secondary" onClick={() => void exportFile("stock", {}, "موجودی انبار")}><Download className="h-4 w-4" aria-hidden="true" />خروجی موجودی</Button>
      </div>
      <div className="to-table">
        <Table<StockRow>
          rowKey={(row) => row.product_id}
          columns={columns}
          dataSource={rows}
          loading={loading}
          pagination={rows.length > 50 ? { pageSize: 50, size: "small" } : false}
          scroll={{ x: 760 }}
          locale={{
            emptyText: error ? (
              <div className="to-empty"><p className="to-empty__title" data-tone="error">{error}</p><Button size="sm" variant="secondary" onClick={() => void reload()}>تلاش دوباره</Button></div>
            ) : loading ? (
              <div className="to-empty to-empty--loading" />
            ) : (
              <div className="to-empty"><p className="to-empty__title">هنوز کالایی وارد انبار نشده است.</p><p className="to-empty__text">با ثبت اولین خرید یا تولید، موجودی این‌جا دیده می‌شود.</p></div>
            ),
          }}
          expandable={{
            rowExpandable: (row) => row.lots.length > 0,
            expandedRowRender: (row) => (
              <div className="com-lots__scroll">
                <table className="com-ledger">
                  <thead><tr><th>تاریخ</th><th>منبع</th><th>فی تمام‌شده (ریال)</th><th>مقدار</th><th>مانده</th><th /></tr></thead>
                  <tbody>
                    {row.lots.map((lot) => (
                      <tr key={lot.purchase_id}>
                        <td>{toFa(lot.date)}</td>
                        <td>{lot.supplier_name}</td>
                        <td>{lot.unit_price === null ? <span className="com-pending">نامعلوم</span> : formatNumber(lot.unit_price)}</td>
                        <td>{formatNumber(lot.quantity)}</td>
                        <td><strong>{formatNumber(lot.remaining_quantity)}</strong></td>
                        <td>{canWrite && <button type="button" className="to-link" onClick={() => setSelling({ productId: row.product_id, purchaseId: lot.purchase_id })}>فروش از این ردیف</button>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ),
          }}
        />
      </div>
      {ledger && <LedgerDrawer productId={ledger} onClose={() => setLedger(null)} />}
      {selling && <SaleDialog preset={selling} onClose={() => setSelling(null)} onSaved={() => void reload()} />}
      {adding && <PurchaseDialog source={adding} onClose={() => setAdding(null)} onSaved={() => void reload()} />}
    </div>
  );
}
