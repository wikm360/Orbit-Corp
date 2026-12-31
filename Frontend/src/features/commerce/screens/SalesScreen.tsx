"use client";

/** فروش‌ها — one row per sale; expanding it shows which purchases it came from. */

import { Checkbox } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useState } from "react";

import { PageHeader } from "@/shared/components/PageHeader";
import { useListQuery } from "@/shared/records/hooks/useListQuery";
import { useRemoteList } from "@/shared/records/hooks/useRemoteList";
import { formatNumber, formatRial, toFa } from "@/shared/records/lib/format";
import { KpiStrip, RowMenu } from "@/shared/records/kit";
import { choiceFilter, rangeFilter } from "@/shared/records/table/ColumnFilters";
import { ListToolbar, type ChipDef } from "@/shared/records/table/ListToolbar";
import { ServerTable, sortable } from "@/shared/records/table/ServerTable";

import { commerceApi } from "../api/commerceApi";
import { ConfirmDialog, DocNumberBar } from "../components/dialogs";
import { LedgerDrawer } from "../components/LedgerDrawer";
import { SaleDialog } from "../components/SaleDialog";
import { useBasics, useCanWrite, useExport } from "../hooks/useCommerce";
import type { Sale } from "../types";

export function SalesScreen() {
  const canWrite = useCanWrite();
  const exportFile = useExport();
  const basics = useBasics();
  const query = useListQuery({ defaultSort: { orderBy: "date", order: "desc" } });
  const { data, loading, error, reload } = useRemoteList(() => commerceApi.sales(query.params), JSON.stringify(query.params));
  const [selected, setSelected] = useState<string[]>([]);
  const [editing, setEditing] = useState<Sale | "new" | null>(null);
  const [voiding, setVoiding] = useState<Sale | null>(null);
  const [ledger, setLedger] = useState<string | null>(null);

  const products = basics.products.map((item) => ({ value: item.id, label: item.name }));
  const parties = basics.parties.map((item) => ({ value: item.id, label: item.name }));
  const nameOf = (options: { value: string; label: string }[], id: string | undefined) => options.find((o) => o.value === id)?.label ?? "";
  const chips: ChipDef[] = [
    { keys: ["product_id"], label: "کالا", format: (f) => nameOf(products, f.product_id) },
    { keys: ["buyer_id"], label: "خریدار", format: (f) => nameOf(parties, f.buyer_id) },
    { keys: ["date_from", "date_to"], label: "تاریخ", format: (f) => toFa(`${f.date_from ?? "…"} تا ${f.date_to ?? "…"}`) },
    { keys: ["missing_doc"], label: "سند", format: () => "ثبت‌نشده" },
    { keys: ["q"], label: "جست‌وجو" },
  ];

  const columns: ColumnsType<Sale> = [
    { title: "تاریخ فروش", className: "com-nowrap", ...sortable(query, "date"), ...rangeFilter(query, "date_from", "date_to", "date"), render: (_, row) => toFa(row.date) },
    { title: "کالا", ...sortable(query, "product"), ...choiceFilter(query, "product_id", products), render: (_, row) => <button type="button" className="to-link to-link-strong" onClick={() => setLedger(row.product_id)} title="دیدن کاردکس">{row.product_name}</button> },
    { title: "خریدار", ...sortable(query, "buyer"), ...choiceFilter(query, "buyer_id", parties), render: (_, row) => row.buyer_name },
    { title: "مقدار", className: "com-nowrap", ...sortable(query, "quantity"), render: (_, row) => `${formatNumber(row.quantity)} ${row.unit}` },
    { title: "فی فروش", className: "com-nowrap", ...sortable(query, "unit_price"), render: (_, row) => formatNumber(row.unit_price) },
    { title: "ارزش افزوده", className: "com-nowrap", key: "vat", render: (_, row) => formatNumber(row.vat_amount) },
    { title: "جمع فروش (ریال)", className: "com-nowrap", ...sortable(query, "total"), render: (_, row) => <strong>{formatNumber(row.total)}</strong> },
    { title: "سود", className: "com-nowrap", ...sortable(query, "profit"), render: (_, row) => (row.profit === null ? <span className="com-pending">نامشخص</span> : <span className={Number(row.profit) < 0 ? "com-loss" : "com-profit"}><bdi dir="ltr">{formatNumber(row.profit)}</bdi></span>) },
    { title: "شماره سند", ...sortable(query, "doc_no"), render: (_, row) => row.doc_no ?? <span className="com-pending">ثبت‌نشده</span> },
    {
      title: "",
      key: "menu",
      width: 48,
      render: (_, row) => (
        <RowMenu
          items={[
            { key: "ledger", label: "کاردکس کالا", onClick: () => setLedger(row.product_id) },
            ...(canWrite
              ? [
                  { key: "edit", label: "ویرایش", onClick: () => setEditing(row) },
                  "divider" as const,
                  { key: "void", label: "ابطال", danger: true, onClick: () => setVoiding(row) },
                ]
              : []),
          ]}
        />
      ),
    },
  ];

  return (
    <div className="to-page">
      <PageHeader title="فروش‌ها" />
      <ListToolbar
        query={query}
        searchPlaceholder="کالا، خریدار، شماره سند…"
        chips={chips}
        sortLabels={{ date: "تاریخ", product: "کالا", buyer: "خریدار", quantity: "مقدار", unit_price: "فی", total: "جمع", profit: "سود", doc_no: "سند" }}
        primary={canWrite ? { label: "فروش جدید", onClick: () => setEditing("new") } : undefined}
        actions={[{ key: "xlsx", group: "export", label: "خروجی اکسل (با همین فیلترها)", onClick: () => void exportFile("sales", query.params, "فروش‌ها") }]}
      >
        <Checkbox checked={query.filters.missing_doc === "true"} onChange={(event) => query.setFilter("missing_doc", event.target.checked ? "true" : undefined)}>بدون سند</Checkbox>
      </ListToolbar>
      <KpiStrip
        items={[
          { label: "مبلغ فروش (بدون ارزش افزوده)", value: formatRial(data?.summary.amount) },
          { label: "ارزش افزوده", value: formatRial(data?.summary.vat_amount) },
          { label: "جمع فروش", value: formatRial(data?.summary.total) },
          { label: "سود", value: formatRial(data?.summary.profit), tone: Number(data?.summary.profit ?? 0) < 0 ? "bad" : "good", hint: data?.summary.unknown_cost ? `${toFa(String(data.summary.unknown_cost))} فروش با بهای نامعلوم حساب نشده` : undefined },
          { label: "بدون شماره سند", value: toFa(String(data?.summary.missing_doc ?? 0)), tone: data?.summary.missing_doc ? "warn" : "default" },
        ]}
      />
      {canWrite && selected.length > 0 && (
        <DocNumberBar count={selected.length} onClear={() => setSelected([])} onApply={async (docNo) => { await commerceApi.setDocNumber("sale", selected, docNo); await reload(); }} />
      )}
      <ServerTable<Sale>
        columns={columns}
        rows={data?.items ?? []}
        total={data?.total ?? 0}
        loading={loading}
        error={error}
        onRetry={() => void reload()}
        query={query}
        rowKey={(row) => row.id}
        rowSelection={canWrite ? { selectedRowKeys: selected, onChange: (keys) => setSelected(keys as string[]), preserveSelectedRowKeys: true } : undefined}
        expandable={{
          expandedRowRender: (row) => (
            <table className="com-ledger">
              <thead><tr><th>تاریخ ورود</th><th>منبع</th><th>مقدار</th><th>فی تمام‌شده (ریال)</th></tr></thead>
              <tbody>
                {row.allocations.map((item) => (
                  <tr key={item.purchase_id}><td>{toFa(item.purchase_date)}</td><td>{item.supplier_name}</td><td>{formatNumber(item.quantity)}</td><td>{formatNumber(item.unit_cost)}</td></tr>
                ))}
              </tbody>
            </table>
          ),
        }}
        empty={<div className="to-empty"><p className="to-empty__title">هنوز فروشی ثبت نشده است.</p></div>}
        minWidth={1100}
      />
      {editing && <SaleDialog sale={editing === "new" ? undefined : editing} onClose={() => setEditing(null)} onSaved={() => { void reload(); void basics.reload(); }} />}
      {voiding && (
        <ConfirmDialog
          title="ابطال فروش"
          question={`فروش «${voiding.product_name}» به ${voiding.buyer_name} در ${toFa(voiding.date)} ابطال شود؟ مقدار آن به موجودی برمی‌گردد.`}
          confirmLabel="ابطال"
          run={() => commerceApi.voidSale(voiding.id)}
          onClose={() => setVoiding(null)}
          onDone={() => { setSelected((keys) => keys.filter((key) => key !== voiding.id)); void reload(); }}
        />
      )}
      {ledger && <LedgerDrawer productId={ledger} onClose={() => setLedger(null)} />}
    </div>
  );
}
