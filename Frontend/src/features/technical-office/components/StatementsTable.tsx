"use client";

/**
 * Statements register: one row per statement with column filters, server sort, whole-set KPIs and the approval
 * chain. Used by the standalone page and, with `fixed`/`embedded`, inside a contract's detail page.
 */

import { Segmented } from "antd";
import { Download } from "lucide-react";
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
import { APPROVAL_STAGE_LABEL, formatRialSummary, formatNumber, toFa } from "../lib/format";
import type { ApprovalStage, Income, Statement, StatementTypeTotal } from "../types";
import { DeleteDialog } from "./dialogs/DeleteDialog";
import { ImportDialog } from "./dialogs/ImportDialog";
import { IncomeFormDialog } from "./dialogs/IncomeFormDialog";
import { SECTIONS, StatementFormDialog } from "./dialogs/StatementFormDialog";
import { ApprovalStages, FinalTag, KpiStrip, RowMenu, TwoLine, WorkflowTag } from "./kit";
import { choiceFilter, rangeFilter, textFilter } from "@/shared/records/table/ColumnFilters";
import { ListToolbar, type ChipDef } from "@/shared/records/table/ListToolbar";
import { ServerTable, sortable } from "@/shared/records/table/ServerTable";

const TYPES = ["وضعیت", "تعدیل", "مابه‌التفاوت"];
const NEXT_STAGE: Record<ApprovalStage, "contractor_approved" | "consultant_approved" | "employer_approved"> = {
  contractor: "contractor_approved",
  consultant: "consultant_approved",
  employer: "employer_approved",
};
const OPTIONAL = [
  { key: "type", label: "نوع" },
  { key: "section", label: "بخش" },
  { key: "statement_no", label: "شماره" },
  { key: "period", label: "دوره" },
  { key: "final", label: "وضعیت قطعی" },
  { key: "approval", label: "گردش تأیید" },
];

function pendingStage(statement: Statement): ApprovalStage | null {
  if (!statement.contractor_approved) return "contractor";
  if (!statement.consultant_approved) return "consultant";
  if (!statement.employer_approved) return "employer";
  return null;
}

/** Incomes of one statement, loaded when its row is expanded (contract detail). Same grid for header and rows, so columns always line up. */
function StatementIncomes({ statement, onChanged }: { statement: Statement; onChanged: () => void }) {
  const { data, loading, error, reload } = useRemoteList(() => technicalOfficeApi.listStatementIncomes(statement.id), statement.id);
  const toast = useToast();
  const [editTarget, setEditTarget] = useState<Income | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Income | null>(null);

  const refresh = () => {
    void reload();
    onChanged();
  };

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

  async function download(income: Income) {
    const filename = `income-letter-${(income.letter_no || income.id).replace(/\//g, "-")}.pdf`;
    try {
      await downloadTechnicalOfficeFile(`/technical-office/incomes/${income.id}/letter.pdf`, filename);
    } catch (caught) {
      toast.error(caught, "دانلود نامه ناموفق بود");
    }
  }

  if (loading && !data) return <p className="to-nested__note">در حال بارگذاری…</p>;
  if (error) return <p className="to-nested__note" data-tone="error">{error}</p>;
  if (!data || data.length === 0) return <p className="to-nested__note">برای این صورت‌وضعیت نامهٔ درآمدی ثبت نشده است.</p>;
  return (
    <div className="to-nested" role="table" aria-label="نامه‌های درآمد این صورت‌وضعیت">
      <div className="to-nested__row to-nested__row--head" role="row">
        <span role="columnheader">نامه</span>
        <span role="columnheader">تاریخ</span>
        <span role="columnheader" className="to-nested__num">ناخالص (ریال)</span>
        <span role="columnheader" className="to-nested__num">خالص پرداختنی</span>
        <span role="columnheader" className="to-nested__num">خالص بستانکاری</span>
        <span role="columnheader">وضعیت</span>
        <span role="columnheader" />
      </div>
      {data.map((income) => (
        <div key={income.id} className="to-nested__row" role="row">
          <span role="cell" className="to-link-strong" dir="ltr">{income.letter_no || "—"}</span>
          <span role="cell" dir="ltr">{income.letter_date ? toFa(income.letter_date) : "—"}</span>
          <span role="cell" className="to-nested__num to-num">{formatNumber(income.gross_amount)}</span>
          <span role="cell" className="to-nested__num to-num">{formatNumber(income.net_paid_amount)}</span>
          <span role="cell" className="to-nested__num to-num to-num--strong">{formatNumber(income.net_receivable_amount)}</span>
          <span role="cell"><WorkflowTag status={income.workflow_status} /></span>
          <span role="cell" className="to-nested__actions">
            <Button size="sm" variant="secondary" onClick={() => void download(income)} aria-label={`دانلود نامهٔ ${income.letter_no ?? ""} (PDF)`}>
              <Download className="h-3.5 w-3.5" aria-hidden="true" />دانلود
            </Button>
            <RowMenu
              items={[
                { key: "toggle", label: income.workflow_status === "draft" ? "تأیید نهایی" : "لغو تأیید", onClick: () => void toggle(income) },
                { key: "edit", label: "ویرایش", onClick: () => setEditTarget(income) },
                "divider",
                { key: "delete", label: "حذف", danger: true, onClick: () => setDeleteTarget(income) },
              ]}
            />
          </span>
        </div>
      ))}
      {editTarget && <IncomeFormDialog statementId={editTarget.statement_id} income={editTarget} onClose={() => setEditTarget(null)} onSaved={refresh} />}
      {deleteTarget && <DeleteDialog kind="income" target={{ id: deleteTarget.id, label: `نامهٔ ${deleteTarget.letter_no || deleteTarget.id.slice(0, 8)}` }} onClose={() => setDeleteTarget(null)} onDeleted={refresh} />}
    </div>
  );
}

export function StatementsTable({ fixed, embedded = false, onChanged }: { fixed?: Record<string, string>; embedded?: boolean; onChanged?: () => void }) {
  const router = useRouter();
  const toast = useToast();
  const query = useListQuery({ defaultSort: { orderBy: "default", order: "asc" }, fixed, syncUrl: !embedded });
  const { data, loading, error, reload } = useRemoteList(() => technicalOfficeApi.listStatements(query.params), JSON.stringify(query.params));
  const exportList = useListExport("statements", query.params);
  const columnsState = useColumnVisibility(embedded ? "statements-embedded" : "statements", OPTIONAL.map((item) => item.key));
  const [formTarget, setFormTarget] = useState<{ contractId?: string; statement?: Statement | null } | null>(null);
  const [incomeTarget, setIncomeTarget] = useState<Statement | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Statement | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const [expanded, setExpanded] = useState<string[]>([]);
  const toggleExpanded = (id: string) => setExpanded((current) => (current.includes(id) ? current.filter((key) => key !== id) : [...current, id]));

  const refresh = () => {
    void reload();
    onChanged?.();
  };
  const summary = data?.summary;
  const show = (key: string) => columnsState.visible.includes(key);

  async function approve(statement: Statement, stage: ApprovalStage) {
    try {
      await technicalOfficeApi.updateStatement(statement.id, { [NEXT_STAGE[stage]]: true });
      toast.success(`تأیید ${APPROVAL_STAGE_LABEL[stage]} ثبت شد`);
      refresh();
    } catch (caught) {
      toast.error(caught, "ثبت تأیید ناموفق بود");
    }
  }

  const columns = useMemo<ColumnsType<Statement>>(() => {
    const cols: ColumnsType<Statement> = [];
    if (!embedded) {
      cols.push({
        title: "پروژه / قرارداد",
        ...sortable(query, "project_name"),
        ...textFilter(query, "project_name", "نام پروژه"),
        render: (_, row) => (
          <TwoLine
            primary={<Link href={`/technical-office/contracts/${row.contract_id}`} className="to-link-strong">{row.project_name || row.contract_display_name || "—"}</Link>}
            secondary={<><bdi dir="ltr">{row.contract_no}</bdi> · {row.contractor_company}</>}
          />
        ),
      });
    }
    if (show("type")) {
      cols.push({ title: "نوع", ...sortable(query, "type"), ...choiceFilter(query, "type", TYPES.map((value) => ({ value, label: value })), true), width: 90, render: (_, row) => row.type });
    }
    if (show("section")) {
      cols.push({ title: "بخش", ...choiceFilter(query, "section", [...SECTIONS, "بدون بخش"].map((value) => ({ value, label: value })), true), width: 100, render: (_, row) => row.section ?? "—" });
    }
    if (show("statement_no")) {
      cols.push({ title: "شماره", ...sortable(query, "statement_no"), ...textFilter(query, "statement_no", "شمارهٔ صورت‌وضعیت"), width: 70, render: (_, row) => <span dir="ltr">{row.statement_no}</span> });
    }
    if (show("period")) {
      cols.push({
        title: "دوره",
        ...sortable(query, "period_to"),
        ...rangeFilter(query, "period_from", "period_to", "date"),
        width: 165,
        render: (_, row) => (row.period_from || row.period_to ? <span className="to-period"><bdi dir="ltr">{row.period_from || "…"}</bdi> ← <bdi dir="ltr">{row.period_to || "…"}</bdi></span> : <span className="to-muted">—</span>),
      });
    }
    cols.push({
      title: "مبلغ (ریال)",
      ...sortable(query, "amount"),
      ...rangeFilter(query, "amount_min", "amount_max", "amount"),
      className: "to-num-col",
      width: 135,
      render: (_, row) => <span className="to-num">{formatNumber(row.amount)}</span>,
    });
    if (show("final")) {
      cols.push({
        title: "قطعی",
        ...sortable(query, "is_final"),
        ...choiceFilter(query, "is_final", [{ value: "true", label: "قطعی" }, { value: "false", label: "غیرقطعی" }]),
        width: 95,
        render: (_, row) => <FinalTag isFinal={row.is_final} />,
      });
    }
    if (show("approval")) {
      cols.push({
        title: "گردش تأیید",
        ...choiceFilter(query, "approval", [
          { value: "pending", label: "در انتظار تأیید (هر مرحله)" },
          { value: "pending_contractor", label: "منتظر پیمانکار" },
          { value: "pending_consultant", label: "منتظر مشاور" },
          { value: "pending_employer", label: "منتظر کارفرما" },
          { value: "approved", label: "تأیید کامل" },
        ]),
        width: 150,
        render: (_, row) => <ApprovalStages statement={row} />,
      });
    }
    cols.push({
      title: "",
      key: "actions",
      width: 44,
      fixed: "end",
      render: (_, row) => {
        const stage = pendingStage(row);
        return (
          <RowMenu
            items={[
              ...(stage ? [{ key: "approve", label: `ثبت تأیید ${APPROVAL_STAGE_LABEL[stage]}`, onClick: () => void approve(row, stage) }] : []),
              { key: "edit", label: "ویرایش", onClick: () => setFormTarget({ contractId: row.contract_id, statement: row }) },
              { key: "income", label: "ثبت نامهٔ درآمد", onClick: () => setIncomeTarget(row) },
              ...(!embedded ? [{ key: "contract", label: "مشاهدهٔ قرارداد", onClick: () => router.push(`/technical-office/contracts/${row.contract_id}`) }] : []),
              "divider" as const,
              { key: "delete", label: "حذف", danger: true, onClick: () => setDeleteTarget(row) },
            ]}
          />
        );
      },
    });
    return cols;
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `show`/handlers derive from the listed values.
  }, [query, embedded, columnsState.visible]);

  const chips: ChipDef[] = [
    { keys: ["contract_id"], label: "قرارداد", format: () => "فقط یک قرارداد" },
    { keys: ["project_name"], label: "پروژه" },
    { keys: ["contractor_company"], label: "پیمانکار" },
    { keys: ["contract_no"], label: "شمارهٔ قرارداد" },
    { keys: ["statement_no"], label: "شماره" },
    { keys: ["type"], label: "نوع", format: (f) => f.type!.split(",").join("، ") },
    { keys: ["section"], label: "بخش", format: (f) => f.section!.split(",").join("، ") },
    { keys: ["is_final"], label: "قطعی", format: (f) => (f.is_final === "true" ? "قطعی" : "غیرقطعی") },
    { keys: ["approval"], label: "تأیید", format: (f) => ({ pending: "در انتظار", pending_contractor: "منتظر پیمانکار", pending_consultant: "منتظر مشاور", pending_employer: "منتظر کارفرما", approved: "کامل" })[f.approval!] ?? f.approval! },
    { keys: ["amount_min", "amount_max"], label: "مبلغ", format: (f) => `${f.amount_min ? formatNumber(f.amount_min) : "…"} تا ${f.amount_max ? formatNumber(f.amount_max) : "…"}` },
    { keys: ["period_from", "period_to"], label: "دوره", format: (f) => `${toFa(f.period_from ?? "…")} تا ${toFa(f.period_to ?? "…")}` },
  ];

  const total = formatRialSummary(summary?.total_amount ?? "0");
  const final = formatRialSummary(summary?.final_amount ?? "0");
  const nonFinal = formatRialSummary(summary?.non_final_amount ?? "0");
  /** One row per statement type (وضعیت / تعدیل / مابه‌التفاوت) under a headline figure. */
  const byType = (value: (row: StatementTypeTotal) => string, title?: (row: StatementTypeTotal) => string) =>
    (summary?.by_type ?? []).map((row) => ({ label: row.type, value: value(row), title: title?.(row) }));

  return (
    <div className="to-block">
      {!embedded && (
        <KpiStrip
          items={[
            { label: "صورت‌وضعیت‌ها", value: toFa((summary?.total_count ?? 0).toLocaleString("en-US")), breakdown: byType((row) => toFa(String(row.count))) },
            { label: "جمع مبالغ", value: total.display, title: total.full, breakdown: byType((row) => formatRialSummary(row.amount).display, (row) => formatRialSummary(row.amount).full) },
            { label: "قطعی", value: final.display, title: final.full, tone: "good", hint: `${toFa(String(summary?.final_count ?? 0))} مورد`, breakdown: byType((row) => formatRialSummary(row.final_amount).display, (row) => formatRialSummary(row.final_amount).full) },
            { label: "غیرقطعی", value: nonFinal.display, title: nonFinal.full, tone: "warn", hint: `${toFa(String(summary?.non_final_count ?? 0))} مورد`, breakdown: byType((row) => formatRialSummary(Number(row.amount) - Number(row.final_amount)).display, (row) => formatRialSummary(Number(row.amount) - Number(row.final_amount)).full) },
          ]}
        />
      )}
      <ListToolbar
        query={query}
        searchPlaceholder="جست‌وجوی پروژه، شمارهٔ قرارداد یا صورت‌وضعیت…"
        chips={chips}
        sortLabels={{ project_name: "پروژه", type: "نوع", statement_no: "شماره", period_to: "دوره", amount: "مبلغ", is_final: "قطعی" }}
        primary={{ label: "صورت‌وضعیت جدید", onClick: () => setFormTarget({ contractId: fixed?.contract_id }) }}
        columns={{ choices: OPTIONAL, visible: columnsState.visible, onChange: columnsState.setVisible, onReset: columnsState.reset }}
        actions={[
          { key: "import", group: "import", label: "ورود از اکسل", onClick: () => setImportOpen(true) },
          { key: "xlsx", group: "export", label: "خروجی اکسل", onClick: () => void exportList("xlsx") },
          { key: "csv", group: "export", label: "خروجی CSV", onClick: () => void exportList("csv") },
        ]}
      >
        <Segmented
          className="to-quick"
          value={query.filters.type ?? ""}
          options={[{ label: "همه", value: "" }, ...TYPES.map((value) => ({ label: value, value }))]}
          onChange={(value) => query.setFilter("type", String(value) || undefined)}
        />
      </ListToolbar>

      <ServerTable<Statement>
        columns={columns}
        rows={data?.items ?? []}
        total={data?.total ?? 0}
        loading={loading}
        error={error}
        onRetry={() => void reload()}
        query={query}
        rowKey={(row) => row.id}
        // Inside a contract the whole row opens its letters; on the register page a row click edits the statement.
        onRowClick={(row) => (embedded ? toggleExpanded(row.id) : setFormTarget({ contractId: row.contract_id, statement: row }))}
        expandable={embedded ? { expandedRowKeys: expanded, onExpand: (_open, row) => toggleExpanded(row.id), expandedRowRender: (row) => <StatementIncomes statement={row} onChanged={onChanged ?? (() => {})} />, rowExpandable: () => true } : undefined}
        minWidth={embedded ? 820 : 1020}
        empty={
          <div className="to-empty">
            <p className="to-empty__title">هنوز صورت‌وضعیتی ثبت نشده است.</p>
            <Button size="sm" onClick={() => setFormTarget({ contractId: fixed?.contract_id })}>ثبت صورت‌وضعیت</Button>
          </div>
        }
      />

      {formTarget && <StatementFormDialog contractId={formTarget.contractId} statement={formTarget.statement} onClose={() => setFormTarget(null)} onSaved={refresh} />}
      {incomeTarget && <IncomeFormDialog statementId={incomeTarget.id} statementAmount={incomeTarget.amount} onClose={() => setIncomeTarget(null)} onSaved={refresh} />}
      {deleteTarget && <DeleteDialog kind="statement" target={{ id: deleteTarget.id, label: `${deleteTarget.type} ${deleteTarget.statement_no}` }} onClose={() => setDeleteTarget(null)} onDeleted={refresh} />}
      {importOpen && <ImportDialog kind="statements" onClose={() => setImportOpen(false)} onImported={refresh} />}
    </div>
  );
}
