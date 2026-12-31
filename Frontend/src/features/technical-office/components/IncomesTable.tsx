"use client";

/**
 * Income letters register: column filters, server sort, whole-set totals and bulk finalize.
 * Used by the standalone page and (with `fixed`/`embedded`) inside a contract's detail page.
 */

import { Segmented } from "antd";
import type { ColumnsType } from "antd/es/table";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import { Button } from "@/shared/components/ui/Button";

import { downloadTechnicalOfficeFile, technicalOfficeApi } from "../api/technicalOfficeApi";
import { useColumnVisibility } from "@/shared/records/hooks/useColumnVisibility";
import { useListExport } from "../hooks/useListExport";
import { useListQuery } from "@/shared/records/hooks/useListQuery";
import { useRemoteList } from "@/shared/records/hooks/useRemoteList";
import { useToast } from "@/shared/records/hooks/useToast";
import { formatRialSummary, formatNumber, toFa } from "../lib/format";
import type { Income, IncomeTypeSummary } from "../types";
import { DeleteDialog } from "./dialogs/DeleteDialog";
import { ImportDialog } from "./dialogs/ImportDialog";
import { IncomeFormDialog } from "./dialogs/IncomeFormDialog";
import { KpiStrip, RowMenu, TwoLine, WorkflowTag } from "./kit";
import { choiceFilter, rangeFilter, textFilter } from "@/shared/records/table/ColumnFilters";
import { ListToolbar, type ChipDef } from "@/shared/records/table/ListToolbar";
import { ServerTable, sortable } from "@/shared/records/table/ServerTable";

const TYPES = ["وضعیت", "تعدیل", "مابه‌التفاوت"];
const OPTIONAL = [
  { key: "date", label: "تاریخ نامه" },
  { key: "statement", label: "صورت‌وضعیت" },
  { key: "net_paid", label: "خالص پرداختنی" },
  { key: "vat", label: "ارزش افزوده" },
  { key: "status", label: "وضعیت" },
  { key: "attachment", label: "پیوست" },
];

export function IncomesTable({ fixed, embedded = false, onChanged }: { fixed?: Record<string, string>; embedded?: boolean; onChanged?: () => void }) {
  const router = useRouter();
  const toast = useToast();
  const query = useListQuery({ defaultSort: { orderBy: "created_at", order: "desc" }, fixed, syncUrl: !embedded });
  const { data, loading, error, reload } = useRemoteList(() => technicalOfficeApi.listIncomes(query.params), JSON.stringify(query.params));
  const exportList = useListExport("incomes", query.params);
  const columnsState = useColumnVisibility(embedded ? "incomes-embedded" : "incomes", ["date", "statement", "status", "attachment"]);
  const [selected, setSelected] = useState<string[]>([]);
  const [formOpen, setFormOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<Income | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Income | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const [bulkBusy, setBulkBusy] = useState(false);

  const refresh = () => {
    setSelected([]);
    void reload();
    onChanged?.();
  };
  const summary = data?.summary;
  const show = (key: string) => columnsState.visible.includes(key);

  async function toggle(income: Income) {
    try {
      if (income.workflow_status === "draft") await technicalOfficeApi.finalizeIncome(income.id);
      else await technicalOfficeApi.unfinalizeIncome(income.id);
      toast.success(income.workflow_status === "draft" ? "تأیید نهایی شد" : "تأیید لغو شد");
      refresh();
    } catch (caught) {
      toast.error(caught, "تغییر وضعیت ناموفق بود");
    }
  }

  async function bulk(action: "finalize" | "unfinalize") {
    setBulkBusy(true);
    try {
      const result = await technicalOfficeApi.bulkIncomeWorkflow(selected, action);
      toast.success(`${toFa(String(result.updated))} نامه ${action === "finalize" ? "تأیید نهایی شد" : "به پیش‌نویس برگشت"}`);
      refresh();
    } catch (caught) {
      toast.error(caught, "عملیات گروهی ناموفق بود");
    } finally {
      setBulkBusy(false);
    }
  }

  async function downloadLetter(income: Income) {
    const filename = `income-letter-${(income.letter_no || income.id).replace(/\//g, "-")}.pdf`;
    try {
      await downloadTechnicalOfficeFile(`/technical-office/incomes/${income.id}/letter.pdf`, filename);
    } catch (caught) {
      toast.error(caught, "دانلود نامه ناموفق بود");
    }
  }

  const columns = useMemo<ColumnsType<Income>>(() => {
    const cols: ColumnsType<Income> = [
      {
        title: "نامه",
        ...sortable(query, "letter_no"),
        ...textFilter(query, "letter_no", "شمارهٔ نامه"),
        width: 120,
        render: (_, row) => <TwoLine primary={<span className="to-link-strong" dir="ltr">{row.letter_no || "—"}</span>} secondary={show("date") ? undefined : row.letter_date ? toFa(row.letter_date) : undefined} dirSecondary="ltr" />,
      },
    ];
    if (show("date")) {
      cols.push({ title: "تاریخ", ...sortable(query, "letter_date"), ...rangeFilter(query, "date_from", "date_to", "date"), width: 95, render: (_, row) => <span dir="ltr">{row.letter_date ? toFa(row.letter_date) : "—"}</span> });
    }
    if (!embedded) {
      cols.push({
        title: "پروژه / قرارداد",
        ...sortable(query, "project_name"),
        ...textFilter(query, "project_name", "نام پروژه"),
        render: (_, row) => (
          <TwoLine
            primary={row.contract_id ? <Link href={`/technical-office/contracts/${row.contract_id}`} className="to-link-strong">{row.project_name || row.contract_display_name}</Link> : "—"}
            secondary={<><bdi dir="ltr">{row.contract_no}</bdi> · {row.contractor_company}</>}
          />
        ),
      });
    }
    if (show("statement")) {
      cols.push({
        title: "صورت‌وضعیت",
        ...sortable(query, "statement_type"),
        ...choiceFilter(query, "statement_type", TYPES.map((value) => ({ value, label: value })), true),
        width: 125,
        render: (_, row) => <TwoLine primary={<>{row.statement_type} <span dir="ltr">{row.statement_no}</span></>} secondary={row.statement_period_to ? <>تا {toFa(row.statement_period_to)}</> : undefined} />,
      });
    }
    cols.push({ title: "ناخالص (ریال)", ...sortable(query, "gross_amount"), ...rangeFilter(query, "gross_min", "gross_max", "amount"), className: "to-num-col", width: 130, render: (_, row) => <span className="to-num">{formatNumber(row.gross_amount)}</span> });
    if (show("net_paid")) cols.push({ title: "خالص پرداختنی", ...sortable(query, "net_paid_amount"), className: "to-num-col", width: 150, render: (_, row) => <span className="to-num">{formatNumber(row.net_paid_amount)}</span> });
    if (show("vat")) cols.push({ title: "ارزش افزوده", ...sortable(query, "vat_amount"), className: "to-num-col", width: 140, render: (_, row) => <span className="to-num">{formatNumber(row.vat_amount)}</span> });
    cols.push({ title: "خالص بستانکاری", ...sortable(query, "net_receivable_amount"), ...rangeFilter(query, "net_receivable_min", "net_receivable_max", "amount"), className: "to-num-col", width: 135, render: (_, row) => <span className="to-num to-num--strong">{formatNumber(row.net_receivable_amount)}</span> });
    if (show("status")) {
      cols.push({
        title: "وضعیت",
        ...sortable(query, "workflow_status"),
        ...choiceFilter(query, "workflow_status", [{ value: "draft", label: "پیش‌نویس" }, { value: "final", label: "تأیید نهایی" }]),
        width: 100,
        render: (_, row) => <WorkflowTag status={row.workflow_status} />,
      });
    }
    if (show("attachment")) {
      cols.push({
        title: "پیوست",
        key: "attachment",
        width: 120,
        render: (_, row) => row.attachment_name
          ? <button type="button" className="to-link" onClick={() => setEditTarget(row)}>مشاهده / تغییر</button>
          : <span className="to-muted">ندارد</span>,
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
            { key: "toggle", label: row.workflow_status === "draft" ? "تأیید نهایی" : "لغو تأیید", onClick: () => void toggle(row) },
            { key: "edit", label: "ویرایش", onClick: () => setEditTarget(row) },
            { key: "pdf", label: "دانلود نامه (PDF)", onClick: () => void downloadLetter(row) },
            ...(!embedded && row.contract_id ? [{ key: "contract", label: "مشاهدهٔ قرارداد", onClick: () => router.push(`/technical-office/contracts/${row.contract_id}`) }] : []),
            "divider" as const,
            { key: "delete", label: "حذف", danger: true, onClick: () => setDeleteTarget(row) },
          ]}
        />
      ),
    });
    return cols;
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `show`/handlers derive from the listed values.
  }, [query, embedded, columnsState.visible]);

  const chips: ChipDef[] = [
    { keys: ["contract_id"], label: "قرارداد", format: () => "فقط یک قرارداد" },
    { keys: ["letter_no"], label: "شمارهٔ نامه" },
    { keys: ["project_name"], label: "پروژه" },
    { keys: ["contract_no"], label: "شمارهٔ قرارداد" },
    { keys: ["contractor_company"], label: "پیمانکار" },
    { keys: ["statement_type"], label: "نوع صورت‌وضعیت", format: (f) => f.statement_type!.split(",").join("، ") },
    { keys: ["workflow_status"], label: "وضعیت", format: (f) => f.workflow_status!.split(",").map((value) => (value === "final" ? "تأیید نهایی" : "پیش‌نویس")).join("، ") },
    { keys: ["gross_min", "gross_max"], label: "ناخالص", format: (f) => `${f.gross_min ? formatNumber(f.gross_min) : "…"} تا ${f.gross_max ? formatNumber(f.gross_max) : "…"}` },
    { keys: ["net_receivable_min", "net_receivable_max"], label: "بستانکاری", format: (f) => `${f.net_receivable_min ? formatNumber(f.net_receivable_min) : "…"} تا ${f.net_receivable_max ? formatNumber(f.net_receivable_max) : "…"}` },
    { keys: ["date_from", "date_to"], label: "تاریخ", format: (f) => `${toFa(f.date_from ?? "…")} تا ${toFa(f.date_to ?? "…")}` },
  ];

  const gross = formatRialSummary(summary?.gross_total ?? "0");
  const receivable = formatRialSummary(summary?.net_receivable_total ?? "0");
  const finalReceivable = formatRialSummary(summary?.final_net_receivable_total ?? "0");
  /** One row per statement type (وضعیت / تعدیل / مابه‌التفاوت) under a headline figure. */
  const byType = (value: (row: IncomeTypeSummary) => string, title?: (row: IncomeTypeSummary) => string) =>
    (summary?.by_type ?? []).map((row) => ({ label: row.type, value: value(row), title: title?.(row) }));

  return (
    <div className="to-block">
      {!embedded && (
        <KpiStrip
          items={[
            { label: "نامه‌ها", value: toFa((summary?.total_count ?? 0).toLocaleString("en-US")), hint: `${toFa(String(summary?.final_count ?? 0))} نهایی · ${toFa(String(summary?.draft_count ?? 0))} پیش‌نویس`, breakdown: byType((row) => toFa(String(row.total_count))) },
            { label: "جمع ناخالص", value: gross.display, title: gross.full, breakdown: byType((row) => formatRialSummary(row.gross_total).display, (row) => formatRialSummary(row.gross_total).full) },
            { label: "جمع خالص بستانکاری", value: receivable.display, title: receivable.full, tone: "good", breakdown: byType((row) => formatRialSummary(row.net_receivable_total).display, (row) => formatRialSummary(row.net_receivable_total).full) },
            { label: "بستانکاری نهایی‌شده", value: finalReceivable.display, title: finalReceivable.full, breakdown: byType((row) => formatRialSummary(row.final_net_receivable_total).display, (row) => formatRialSummary(row.final_net_receivable_total).full) },
            { label: "در انتظار تأیید نهایی", value: toFa(String(summary?.draft_count ?? 0)), tone: (summary?.draft_count ?? 0) > 0 ? "warn" : "default", breakdown: byType((row) => toFa(String(row.draft_count))) },
          ]}
        />
      )}
      <ListToolbar
        query={query}
        searchPlaceholder="جست‌وجوی شمارهٔ نامه، پروژه، قرارداد یا پیمانکار…"
        chips={chips}
        sortLabels={{ letter_no: "نامه", letter_date: "تاریخ", project_name: "پروژه", statement_type: "صورت‌وضعیت", gross_amount: "ناخالص", net_paid_amount: "خالص پرداختنی", vat_amount: "ارزش افزوده", net_receivable_amount: "خالص بستانکاری", workflow_status: "وضعیت" }}
        primary={{ label: "ثبت درآمد جدید", onClick: () => setFormOpen(true) }}
        columns={{ choices: OPTIONAL, visible: columnsState.visible, onChange: columnsState.setVisible, onReset: columnsState.reset }}
        actions={[
          { key: "import", group: "import", label: "ورود از اکسل", onClick: () => setImportOpen(true) },
          { key: "xlsx", group: "export", label: "خروجی اکسل", onClick: () => void exportList("xlsx") },
          { key: "csv", group: "export", label: "خروجی CSV", onClick: () => void exportList("csv") },
          { key: "pdf", group: "export", label: "خروجی PDF (حداکثر ۱۰۰ نامه)", onClick: () => void exportList("pdf") },
        ]}
      >
        <Segmented
          className="to-quick"
          value={query.filters.workflow_status ?? ""}
          options={[{ label: "همه", value: "" }, { label: "پیش‌نویس", value: "draft" }, { label: "تأیید نهایی", value: "final" }]}
          onChange={(value) => query.setFilter("workflow_status", String(value) || undefined)}
        />
      </ListToolbar>

      {selected.length > 0 && (
        <div className="to-bulk" role="region" aria-label="عملیات گروهی">
          <span>{toFa(String(selected.length))} نامه انتخاب شده</span>
          <Button size="sm" onClick={() => void bulk("finalize")} isLoading={bulkBusy}>تأیید نهایی</Button>
          <Button size="sm" variant="secondary" onClick={() => void bulk("unfinalize")} isLoading={bulkBusy}>بازگشت به پیش‌نویس</Button>
          <Button size="sm" variant="ghost" onClick={() => setSelected([])}>لغو انتخاب</Button>
        </div>
      )}

      <ServerTable<Income>
        columns={columns}
        rows={data?.items ?? []}
        total={data?.total ?? 0}
        loading={loading}
        error={error}
        onRetry={() => void reload()}
        query={query}
        rowKey={(row) => row.id}
        onRowClick={(row) => setEditTarget(row)}
        rowSelection={{ selectedRowKeys: selected, onChange: (keys) => setSelected(keys as string[]) }}
        minWidth={embedded ? 900 : 1040}
        empty={
          <div className="to-empty">
            <p className="to-empty__title">هنوز نامهٔ درآمدی ثبت نشده است.</p>
            <p className="to-empty__text">کسورات و مالیات به‌صورت خودکار محاسبه می‌شوند.</p>
            <Button size="sm" onClick={() => setFormOpen(true)}>ثبت درآمد جدید</Button>
          </div>
        }
      />

      {formOpen && <IncomeFormDialog contractId={fixed?.contract_id} onClose={() => setFormOpen(false)} onSaved={refresh} />}
      {editTarget && <IncomeFormDialog statementId={editTarget.statement_id} income={editTarget} onClose={() => setEditTarget(null)} onSaved={refresh} />}
      {deleteTarget && <DeleteDialog kind="income" target={{ id: deleteTarget.id, label: `نامهٔ ${deleteTarget.letter_no || deleteTarget.id.slice(0, 8)}` }} onClose={() => setDeleteTarget(null)} onDeleted={refresh} />}
      {importOpen && <ImportDialog kind="incomes" onClose={() => setImportOpen(false)} onImported={refresh} />}
    </div>
  );
}
