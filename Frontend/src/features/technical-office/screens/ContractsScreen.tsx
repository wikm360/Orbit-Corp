"use client";

/** قراردادها — فهرست سمت‌سرور با فیلتر روی هر ستون، مرتب‌سازی، جمع‌های کل نتایج و خروجی هم‌فیلتر. */

import type { ColumnsType } from "antd/es/table";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import { Button } from "@/shared/components/ui/Button";

import { technicalOfficeApi } from "../api/technicalOfficeApi";
import { ContractFormDialog } from "../components/dialogs/ContractFormDialog";
import { DeleteDialog } from "../components/dialogs/DeleteDialog";
import { ImportDialog } from "../components/dialogs/ImportDialog";
import { ContractStatusTag, KpiStrip, RowMenu, TwoLine } from "../components/kit";
import { PageTitle } from "../components/PageTitle";
import { choiceFilter, rangeFilter, textFilter } from "@/shared/records/table/ColumnFilters";
import { ListToolbar, type ChipDef } from "@/shared/records/table/ListToolbar";
import { ServerTable, sortable } from "@/shared/records/table/ServerTable";
import { useColumnVisibility } from "@/shared/records/hooks/useColumnVisibility";
import { useListExport } from "../hooks/useListExport";
import { useListQuery } from "@/shared/records/hooks/useListQuery";
import { useRemoteList } from "@/shared/records/hooks/useRemoteList";
import { CONTRACT_STATUS_LABEL, formatRialSummary, formatNumber, toFa } from "../lib/format";
import type { Contract } from "../types";

const OPTIONAL = [
  { key: "contractor", label: "پیمانکار" },
  { key: "employer", label: "کارفرما" },
  { key: "province", label: "استان" },
  { key: "date", label: "تاریخ قرارداد" },
  { key: "status", label: "وضعیت" },
  { key: "discipline", label: "رشته کار" },
  { key: "supervisor", label: "دستگاه نظارت" },
  { key: "duration", label: "مدت (ماه)" },
];
const DEFAULT_VISIBLE = ["contractor", "employer", "province", "date", "status"];

export function ContractsScreen() {
  const router = useRouter();
  const query = useListQuery({ defaultSort: { orderBy: "created_at", order: "desc" } });
  const { data, loading, error, reload } = useRemoteList(() => technicalOfficeApi.listContracts(query.params), JSON.stringify(query.params));
  const { data: facets } = useRemoteList(() => technicalOfficeApi.contractFacets(), "facets");
  const exportList = useListExport("contracts", query.params);
  const columnsState = useColumnVisibility("contracts", DEFAULT_VISIBLE);
  const [formTarget, setFormTarget] = useState<Contract | null | undefined>(undefined);
  const [deleteTarget, setDeleteTarget] = useState<Contract | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const summary = data?.summary;
  const show = (key: string) => columnsState.visible.includes(key);

  const columns = useMemo<ColumnsType<Contract>>(() => {
    const cols: ColumnsType<Contract> = [
      {
        title: "قرارداد",
        ...sortable(query, "display_name"),
        render: (_, row) => (
          <TwoLine primary={<Link href={`/technical-office/contracts/${row.id}`} className="to-link-strong">{row.display_name}</Link>} secondary={row.contract_no} dirSecondary="ltr" />
        ),
      },
    ];
    if (show("contractor")) cols.push({ title: "پیمانکار", ...sortable(query, "contractor_company"), ...textFilter(query, "contractor_company", "پیمانکار", facets?.contractor_companies), width: 150, render: (_, row) => row.contractor_company });
    if (show("employer")) cols.push({ title: "کارفرما", ...sortable(query, "employer"), ...textFilter(query, "employer", "کارفرما", facets?.employers), width: 130, render: (_, row) => row.employer ?? <span className="to-muted">—</span> });
    if (show("province")) cols.push({ title: "استان", ...sortable(query, "province"), ...textFilter(query, "province", "استان", facets?.provinces), width: 90, render: (_, row) => row.province ?? <span className="to-muted">—</span> });
    if (show("discipline")) cols.push({ title: "رشته کار", ...textFilter(query, "discipline", "رشته کار", facets?.disciplines), width: 140, render: (_, row) => row.discipline ?? <span className="to-muted">—</span> });
    if (show("supervisor")) cols.push({ title: "دستگاه نظارت", ...textFilter(query, "supervisor", "دستگاه نظارت", facets?.supervisors), width: 160, render: (_, row) => row.supervisor ?? <span className="to-muted">—</span> });
    if (show("date")) cols.push({ title: "تاریخ", ...sortable(query, "contract_date"), ...rangeFilter(query, "date_from", "date_to", "date"), width: 100, render: (_, row) => (row.contract_date ? <span dir="ltr">{toFa(row.contract_date)}</span> : <span className="to-muted">—</span>) });
    if (show("duration")) cols.push({ title: "مدت", ...sortable(query, "duration_months"), className: "to-num-col", width: 90, render: (_, row) => (row.duration_months != null ? <span className="to-num">{toFa(String(row.duration_months))}</span> : <span className="to-muted">—</span>) });
    cols.push({ title: "مبلغ (ریال)", ...sortable(query, "amount"), ...rangeFilter(query, "amount_min", "amount_max", "amount"), className: "to-num-col", width: 140, render: (_, row) => (row.amount ? <span className="to-num">{formatNumber(row.amount)}</span> : <span className="to-muted">—</span>) });
    if (show("status")) {
      cols.push({
        title: "وضعیت",
        ...sortable(query, "status"),
        ...choiceFilter(query, "status", Object.entries(CONTRACT_STATUS_LABEL).map(([value, label]) => ({ value, label })), true),
        width: 120,
        render: (_, row) => <ContractStatusTag status={row.status} />,
      });
    }
    cols.push({
      title: "",
      key: "actions",
      width: 44,
      fixed: "end",
      render: (_, row) => (
        <RowMenu
          items={[
            { key: "open", label: "باز کردن", onClick: () => router.push(`/technical-office/contracts/${row.id}`) },
            { key: "edit", label: "ویرایش", onClick: () => setFormTarget(row) },
            { key: "statements", label: "صورت‌وضعیت‌ها", onClick: () => router.push(`/technical-office/statements?contract_id=${row.id}`) },
            "divider" as const,
            { key: "delete", label: "حذف", danger: true, onClick: () => setDeleteTarget(row) },
          ]}
        />
      ),
    });
    return cols;
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `show` derives from `columnsState.visible`.
  }, [query, facets, columnsState.visible]);

  const chips: ChipDef[] = [
    { keys: ["q"], label: "جست‌وجو" },
    { keys: ["contractor_company"], label: "پیمانکار" },
    { keys: ["employer"], label: "کارفرما" },
    { keys: ["province"], label: "استان" },
    { keys: ["discipline"], label: "رشته" },
    { keys: ["supervisor"], label: "نظارت" },
    { keys: ["status"], label: "وضعیت", format: (f) => f.status!.split(",").map((value) => CONTRACT_STATUS_LABEL[value] ?? value).join("، ") },
    { keys: ["amount_min", "amount_max"], label: "مبلغ", format: (f) => `${f.amount_min ? formatNumber(f.amount_min) : "…"} تا ${f.amount_max ? formatNumber(f.amount_max) : "…"}` },
    { keys: ["date_from", "date_to"], label: "تاریخ", format: (f) => `${toFa(f.date_from ?? "…")} تا ${toFa(f.date_to ?? "…")}` },
  ];
  // The search box shows `q` itself; its chip would just repeat it.
  const visibleChips = chips.filter((chip) => chip.keys[0] !== "q");

  const amount = formatRialSummary(summary?.amount_total ?? "0");

  return (
    <div className="to-page">
      <PageTitle title="قراردادها" crumbs={[{ label: "دفتر فنی", href: "/technical-office/contracts" }, { label: "قراردادها" }]} />
      <KpiStrip
        items={[
          { label: "قراردادها", value: toFa(String(summary?.total_count ?? 0)) },
          { label: "فعال", value: toFa(String(summary?.active_count ?? 0)), tone: "good" },
          { label: "مختوم", value: toFa(String(summary?.closed_count ?? 0)) },
          { label: "لغو شده", value: toFa(String(summary?.cancelled_count ?? 0)), tone: (summary?.cancelled_count ?? 0) > 0 ? "bad" : "default" },
          { label: "جمع مبلغ قراردادها", value: amount.display, title: amount.full, hint: query.activeFilterCount ? "با فیلتر فعلی" : undefined },
        ]}
      />
      <ListToolbar
        query={query}
        searchPlaceholder="جست‌وجوی نام، شمارهٔ قرارداد یا پیمانکار…"
        chips={visibleChips}
        sortLabels={{ display_name: "قرارداد", contractor_company: "پیمانکار", employer: "کارفرما", province: "استان", contract_date: "تاریخ", duration_months: "مدت", amount: "مبلغ", status: "وضعیت" }}
        primary={{ label: "قرارداد جدید", onClick: () => setFormTarget(null) }}
        columns={{ choices: OPTIONAL, visible: columnsState.visible, onChange: columnsState.setVisible, onReset: columnsState.reset }}
        actions={[
          { key: "import", group: "import", label: "ورود از اکسل", onClick: () => setImportOpen(true) },
          { key: "xlsx", group: "export", label: "خروجی اکسل", onClick: () => void exportList("xlsx") },
          { key: "csv", group: "export", label: "خروجی CSV", onClick: () => void exportList("csv") },
        ]}
      />
      <ServerTable<Contract>
        columns={columns}
        rows={data?.items ?? []}
        total={data?.total ?? 0}
        loading={loading}
        error={error}
        onRetry={() => void reload()}
        query={query}
        rowKey={(row) => row.id}
        onRowClick={(row) => router.push(`/technical-office/contracts/${row.id}`)}
        minWidth={1000}
        empty={
          <div className="to-empty">
            <p className="to-empty__title">هنوز قراردادی ثبت نشده است.</p>
            <p className="to-empty__text">اولین قرارداد را بسازید یا از اکسل وارد کنید.</p>
            <Button size="sm" onClick={() => setFormTarget(null)}>قرارداد جدید</Button>
          </div>
        }
      />
      {formTarget !== undefined && <ContractFormDialog contract={formTarget} onClose={() => setFormTarget(undefined)} onSaved={() => void reload()} />}
      {deleteTarget && <DeleteDialog kind="contract" target={{ id: deleteTarget.id, label: deleteTarget.display_name }} onClose={() => setDeleteTarget(null)} onDeleted={() => void reload()} />}
      {importOpen && <ImportDialog kind="contracts" onClose={() => setImportOpen(false)} onImported={() => void reload()} />}
    </div>
  );
}
