"use client";

/** خریدها / تولید — one row per stock receipt with what is left of it. */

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
import { PurchaseDialog } from "../components/PurchaseDialog";
import { SaleDialog } from "../components/SaleDialog";
import { useBasics, useCanWrite, useExport } from "../hooks/useCommerce";
import type { Purchase, Source } from "../types";

export function PurchasesScreen({ source = "purchase" }: { source?: Source }) {
  const made = source === "production";
  const noun = made ? "تولید" : "خرید";
  const canWrite = useCanWrite();
  const exportFile = useExport();
  const basics = useBasics();
  const query = useListQuery({ defaultSort: { orderBy: "date", order: "desc" }, fixed: { source } });
  const { data, loading, error, reload } = useRemoteList(() => commerceApi.purchases(query.params), JSON.stringify(query.params));
  const [selected, setSelected] = useState<string[]>([]);
  const [editing, setEditing] = useState<Purchase | "new" | null>(null);
  const [selling, setSelling] = useState<Purchase | null>(null);
  const [voiding, setVoiding] = useState<Purchase | null>(null);
  const [ledger, setLedger] = useState<string | null>(null);
  const refresh = () => {
    void reload();
    void basics.reload();
  };

  const products = basics.products.map((item) => ({ value: item.id, label: item.name }));
  const parties = basics.parties.map((item) => ({ value: item.id, label: item.name }));
  const nameOf = (options: { value: string; label: string }[], id: string | undefined) => options.find((o) => o.value === id)?.label ?? "";
  const chips: ChipDef[] = [
    { keys: ["product_id"], label: "کالا", format: (f) => nameOf(products, f.product_id) },
    { keys: ["supplier_id"], label: "فروشنده", format: (f) => nameOf(parties, f.supplier_id) },
    { keys: ["date_from", "date_to"], label: "تاریخ", format: (f) => toFa(`${f.date_from ?? "…"} تا ${f.date_to ?? "…"}`) },
    { keys: ["missing_doc"], label: "سند", format: () => "ثبت‌نشده" },
    { keys: ["in_stock"], label: "موجودی", format: () => "دارای مانده" },
    { keys: ["missing_cost"], label: "بها", format: () => "وارد نشده" },
    { keys: ["q"], label: "جست‌وجو" },
  ];

  const unknown = <span className="com-pending">نامعلوم</span>;
  const priceColumns: ColumnsType<Purchase> = made
    ? [
        { title: "بهای هر واحد", className: "com-nowrap", ...sortable(query, "unit_price"), render: (_, row) => (row.unit_price === null ? unknown : formatNumber(row.unit_price)) },
        { title: "بهای کل (ریال)", className: "com-nowrap", ...sortable(query, "total"), render: (_, row) => (row.total === null ? "—" : <strong>{formatNumber(row.total)}</strong>) },
      ]
    : [
        { title: "فی خرید", className: "com-nowrap", ...sortable(query, "unit_price"), render: (_, row) => formatNumber(row.unit_price) },
        { title: "ارزش افزوده", className: "com-nowrap", key: "vat", render: (_, row) => formatNumber(row.vat_amount) },
        { title: "جمع خرید (ریال)", className: "com-nowrap", ...sortable(query, "total"), render: (_, row) => <strong>{formatNumber(row.total)}</strong> },
      ];

  const columns: ColumnsType<Purchase> = [
    { title: `تاریخ ${noun}`, className: "com-nowrap", ...sortable(query, "date"), ...rangeFilter(query, "date_from", "date_to", "date"), render: (_, row) => toFa(row.date) },
    { title: "کالا", ...sortable(query, "product"), ...choiceFilter(query, "product_id", products), render: (_, row) => <button type="button" className="to-link to-link-strong" onClick={() => setLedger(row.product_id)} title="دیدن کاردکس">{row.product_name}</button> },
    ...(made ? [] : [{ title: "فروشنده", ...sortable(query, "supplier"), ...choiceFilter(query, "supplier_id", parties), render: (_: unknown, row: Purchase) => row.supplier_name }]),
    { title: "مقدار", className: "com-nowrap", ...sortable(query, "quantity"), render: (_, row) => `${formatNumber(row.quantity)} ${row.unit}` },
    ...priceColumns,
    { title: "مانده", className: "com-nowrap", ...sortable(query, "remaining"), render: (_, row) => <span className={Number(row.remaining_quantity) === 0 ? "to-muted" : undefined}>{formatNumber(row.remaining_quantity)}</span> },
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
                  { key: "sell", label: `فروش از این ${noun}`, disabled: Number(row.remaining_quantity) === 0, onClick: () => setSelling(row) },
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
      <PageHeader title={made ? "تولید" : "خریدها"} description={made ? "کالاهایی که خودتان تولید کرده‌اید (مثلاً آسفالت کارخانه)." : undefined} />
      <ListToolbar
        query={query}
        searchPlaceholder={made ? "کالا، شماره سند…" : "کالا، فروشنده، شماره سند…"}
        chips={chips}
        sortLabels={{ date: "تاریخ", product: "کالا", supplier: "فروشنده", quantity: "مقدار", unit_price: "فی", total: "جمع", remaining: "مانده", doc_no: "سند" }}
        primary={canWrite ? { label: `${noun} جدید`, onClick: () => setEditing("new") } : undefined}
        actions={[{ key: "xlsx", group: "export", label: "خروجی اکسل (با همین فیلترها)", onClick: () => void exportFile("purchases", query.params, made ? "تولید" : "خریدها") }]}
      >
        <Checkbox checked={query.filters.in_stock === "true"} onChange={(event) => query.setFilter("in_stock", event.target.checked ? "true" : undefined)}>فقط دارای مانده</Checkbox>
        <Checkbox checked={query.filters.missing_doc === "true"} onChange={(event) => query.setFilter("missing_doc", event.target.checked ? "true" : undefined)}>بدون سند</Checkbox>
        {made && <Checkbox checked={query.filters.missing_cost === "true"} onChange={(event) => query.setFilter("missing_cost", event.target.checked ? "true" : undefined)}>بدون بها</Checkbox>}
      </ListToolbar>
      <KpiStrip
        items={[
          ...(made
            ? [
                { label: "بهای تولید (ردیف‌های دارای بها)", value: formatRial(data?.summary.amount) },
                { label: "بدون بهای تمام‌شده", value: toFa(String(data?.summary.missing_cost ?? 0)), tone: data?.summary.missing_cost ? ("warn" as const) : ("default" as const) },
              ]
            : [
                { label: "مبلغ خرید (بدون ارزش افزوده)", value: formatRial(data?.summary.amount) },
                { label: "ارزش افزوده", value: formatRial(data?.summary.vat_amount) },
                { label: "جمع خرید", value: formatRial(data?.summary.total) },
              ]),
          { label: "بدون شماره سند", value: toFa(String(data?.summary.missing_doc ?? 0)), tone: data?.summary.missing_doc ? "warn" : "default" },
        ]}
      />
      {canWrite && selected.length > 0 && (
        <DocNumberBar count={selected.length} onClear={() => setSelected([])} onApply={async (docNo) => { await commerceApi.setDocNumber("purchase", selected, docNo); await reload(); }} />
      )}
      <ServerTable<Purchase>
        columns={columns}
        rows={data?.items ?? []}
        total={data?.total ?? 0}
        loading={loading}
        error={error}
        onRetry={() => void reload()}
        query={query}
        rowKey={(row) => row.id}
        rowSelection={canWrite ? { selectedRowKeys: selected, onChange: (keys) => setSelected(keys as string[]), preserveSelectedRowKeys: true } : undefined}
        empty={<div className="to-empty"><p className="to-empty__title">{made ? "هنوز تولیدی ثبت نشده است." : "هنوز خریدی ثبت نشده است."}</p></div>}
        minWidth={1100}
      />
      {editing && <PurchaseDialog source={source} purchase={editing === "new" ? undefined : editing} onClose={() => setEditing(null)} onSaved={refresh} />}
      {selling && <SaleDialog preset={{ productId: selling.product_id, purchaseId: selling.id }} onClose={() => setSelling(null)} onSaved={refresh} />}
      {voiding && (
        <ConfirmDialog
          title={`ابطال ${noun}`}
          question={`${noun} «${voiding.product_name}» ${made ? "" : `از ${voiding.supplier_name} `}در ${toFa(voiding.date)} ابطال شود؟`}
          confirmLabel="ابطال"
          run={() => commerceApi.voidPurchase(voiding.id)}
          onClose={() => setVoiding(null)}
          onDone={() => { setSelected((keys) => keys.filter((key) => key !== voiding.id)); refresh(); }}
        />
      )}
      {ledger && <LedgerDrawer productId={ledger} onClose={() => setLedger(null)} />}
    </div>
  );
}
