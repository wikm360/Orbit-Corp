"use client";

/** جزئیات قرارداد — خلاصه و آمار، جدول صورت‌وضعیت‌ها و زیر آن ثبت‌های درآمد هر صورت‌وضعیت (ناوبری دوطرفه). */

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Fragment, useCallback, useEffect, useMemo, useState } from "react";

import { downloadTechnicalOfficeFile, technicalOfficeApi } from "../api/technicalOfficeApi";
import { runSoon } from "../lib/defer";
import { DeleteDialog, RowAction } from "../components/DeleteDialog";
import { IncomeFormDialog } from "../components/IncomeFormDialog";
import { StatementFormDialog } from "../components/StatementFormDialog";
import {
  ApprovalMarks,
  Breadcrumb,
  Button,
  EmptyState,
  ErrorState,
  FinalBadge,
  StatusBadge,
  SummaryCard,
  WorkflowBadge,
} from "../components/ui";
import { formatJalaliDate, formatRial } from "../lib/format";
import type { ContractDetail, Income, IncomeSummary, Statement, StatementSection, StatementType } from "../types";

type StatementColumnFilter = "type" | "section" | "statement_no" | "period" | "amount" | "is_final" | "contractor_approved" | "consultant_approved" | "employer_approved";

const STATEMENT_FILTER_LABELS: Record<StatementColumnFilter, string> = {
  type: "نوع", section: "بخش", statement_no: "شماره", period: "دوره", amount: "مبلغ",
  is_final: "وضعیت", contractor_approved: "تأیید پیمانکار", consultant_approved: "تأیید مشاور", employer_approved: "تأیید کارفرما",
};
const STATEMENT_SECTIONS: StatementSection[] = ["پسماند", "AR2", "خرید(کالا)", "اجرا", "مهندسی", "مین روبی"];

export function ContractDetailScreen() {
  const params = useParams<{ id: string }>();
  const contractId = params.id;
  const router = useRouter();
  const [contract, setContract] = useState<ContractDetail | null>(null);
  const [statements, setStatements] = useState<Statement[]>([]);
  const [summary, setSummary] = useState<IncomeSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [openIncomes, setOpenIncomes] = useState<Record<string, Income[]>>({});
  const [statementForm, setStatementForm] = useState<{ statement?: Statement | null } | null>(null);
  const [incomeForm, setIncomeForm] = useState<{ statement: Statement; income?: Income | null } | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<{ kind: "statement" | "income"; id: string; label: string } | null>(null);
  const [columnFilters, setColumnFilters] = useState<Partial<Record<StatementColumnFilter, string>>>({});
  const [activeFilter, setActiveFilter] = useState<StatementColumnFilter | null>(null);

  const filteredStatements = useMemo(() => statements.filter((statement) => {
    const textMatches = (key: "statement_no" | "period" | "amount", candidate: string) => {
      const filter = columnFilters[key]?.trim();
      return !filter || candidate.toLocaleLowerCase().includes(filter.toLocaleLowerCase());
    };
    if (columnFilters.type && statement.type !== columnFilters.type) return false;
    if (columnFilters.section && statement.section !== columnFilters.section) return false;
    if (!textMatches("statement_no", statement.statement_no)) return false;
    if (!textMatches("period", `${statement.period_from ?? ""} ${statement.period_to ?? ""}`)) return false;
    if (!textMatches("amount", String(statement.amount))) return false;
    if (columnFilters.is_final && String(statement.is_final) !== columnFilters.is_final) return false;
    if (columnFilters.contractor_approved && String(statement.contractor_approved) !== columnFilters.contractor_approved) return false;
    if (columnFilters.consultant_approved && String(statement.consultant_approved) !== columnFilters.consultant_approved) return false;
    if (columnFilters.employer_approved && String(statement.employer_approved) !== columnFilters.employer_approved) return false;
    return true;
  }), [columnFilters, statements]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [detail, statementList, incomeSummary] = await Promise.all([
        technicalOfficeApi.getContract(contractId),
        technicalOfficeApi.listContractStatements(contractId),
        technicalOfficeApi.contractIncomeSummary(contractId),
      ]);
      setContract(detail);
      setStatements(statementList);
      setSummary(incomeSummary);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "دریافت جزئیات قرارداد ناموفق بود");
    } finally {
      setLoading(false);
    }
  }, [contractId]);

  useEffect(() => runSoon(() => void load()), [load]);

  async function toggleIncomes(statement: Statement) {
    if (openIncomes[statement.id]) {
      setOpenIncomes((current) => {
        const next = { ...current };
        delete next[statement.id];
        return next;
      });
      return;
    }
    const incomes = await technicalOfficeApi.listStatementIncomes(statement.id);
    setOpenIncomes((current) => ({ ...current, [statement.id]: incomes }));
  }

  async function downloadLetter(income: Income) {
    const filename = `income-letter-${(income.letter_no || income.id).replace(/\//g, "-")}.pdf`;
    await downloadTechnicalOfficeFile(`/technical-office/incomes/${income.id}/letter.pdf`, filename);
  }

  async function toggleFinal(income: Income) {
    if (income.workflow_status === "draft") await technicalOfficeApi.finalizeIncome(income.id);
    else await technicalOfficeApi.unfinalizeIncome(income.id);
    await load();
    setOpenIncomes({});
  }

  if (loading) return <p className="p-8 text-center text-sm text-slate-400">در حال بارگذاری…</p>;
  if (error || !contract)
    return (
      <ErrorState
        message={error ?? "قرارداد پیدا نشد"}
        onRetry={() => {
          if (error) void load();
          else router.push("/technical-office/contracts");
        }}
      />
    );

  return (
    <div className="space-y-4">
      <Breadcrumb
        items={[
          { label: "دفتر فنی", href: "/technical-office/contracts" },
          { label: "قراردادها", href: "/technical-office/contracts" },
          { label: contract.display_name },
        ]}
      />

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-bold text-slate-900">{contract.display_name}</h1>
          <p className="mt-0.5 text-xs text-slate-500" dir="ltr">
            {contract.contract_no} · {contract.contractor_company}
            {contract.contract_date ? ` · ${contract.contract_date}` : ""}
          </p>
        </div>
        <StatusBadge status={contract.status} />
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <SummaryCard title="مبلغ قرارداد" value={formatRial(contract.amount)} />
        <SummaryCard title="تعداد صورت‌وضعیت‌ها" value={contract.statement_count.toLocaleString("fa-IR")} />
        <SummaryCard title="جمع ناخالص قطعی‌ها" value={formatRial(contract.final_gross_total)} />
        <SummaryCard title="جمع خالص بستانکاری قطعی‌ها" value={formatRial(contract.final_net_total)} tone="green" />
        {summary && (
          <SummaryCard
            title="نامه‌های درآمد"
            value={`${summary.total_count.toLocaleString("fa-IR")} (${summary.draft_count.toLocaleString("fa-IR")} در انتظار تأیید)`}
            hint={`جمع بستانکاری همه: ${formatRial(summary.net_receivable_total)}`}
          />
        )}
        <SummaryCard title="کارفرما" value={contract.employer ?? "—"} />
        <SummaryCard title="دستگاه نظارت" value={contract.supervisor ?? "—"} />
        <SummaryCard title="ثبت‌کننده / تاریخ ثبت" value={formatJalaliDate(contract.created_at)} />
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={() => setStatementForm({ statement: null })}>صورت‌وضعیت جدید</Button>
        <Link href={`/technical-office/statements?contract_id=${contract.id}`} className="text-xs text-teal-700 hover:underline">
          مشاهده در صفحهٔ صورت‌وضعیت‌ها
        </Link>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
        {statements.length === 0 ? (
          <EmptyState message="برای این قرارداد هنوز صورت‌وضعیتی ثبت نشده است." action={<Button onClick={() => setStatementForm({ statement: null })}>ایجاد صورت‌وضعیت</Button>} />
        ) : (
          <>
          {activeFilter && (
            <div className="flex flex-wrap items-center gap-2 border-b border-teal-200 bg-teal-50/60 p-3 text-xs">
              <span className="font-medium text-slate-700">فیلتر ستون «{STATEMENT_FILTER_LABELS[activeFilter]}»</span>
              <StatementColumnFilterEditor
                filterKey={activeFilter}
                value={columnFilters[activeFilter] ?? ""}
                onChange={(value) => setColumnFilters((current) => ({ ...current, [activeFilter]: value }))}
              />
              <button type="button" className="rounded px-2 py-1 text-slate-600 hover:bg-white" onClick={() => setColumnFilters((current) => { const next = { ...current }; delete next[activeFilter]; return next; })}>پاک‌کردن این فیلتر</button>
              <button type="button" className="rounded px-2 py-1 text-slate-600 hover:bg-white" onClick={() => setActiveFilter(null)}>بستن</button>
            </div>
          )}
          <div className="overflow-x-auto">
            <table className="w-full min-w-[880px] text-right text-xs">
              <thead className="bg-slate-50 text-slate-500">
                <tr>
                  <StatementFilterHeader label="نوع" active={!!columnFilters.type} onClick={() => setActiveFilter(activeFilter === "type" ? null : "type")} />
                  <StatementFilterHeader label="بخش" active={!!columnFilters.section} onClick={() => setActiveFilter(activeFilter === "section" ? null : "section")} />
                  <StatementFilterHeader label="شماره" active={!!columnFilters.statement_no} onClick={() => setActiveFilter(activeFilter === "statement_no" ? null : "statement_no")} />
                  <StatementFilterHeader label="دوره" active={!!columnFilters.period} onClick={() => setActiveFilter(activeFilter === "period" ? null : "period")} />
                  <StatementFilterHeader label="مبلغ" active={!!columnFilters.amount} onClick={() => setActiveFilter(activeFilter === "amount" ? null : "amount")} />
                  <StatementFilterHeader label="وضعیت" active={!!columnFilters.is_final} onClick={() => setActiveFilter(activeFilter === "is_final" ? null : "is_final")} />
                  <th className="p-3"><div className="flex gap-1"><StatementFilterButton label="پیمانکار" active={!!columnFilters.contractor_approved} onClick={() => setActiveFilter(activeFilter === "contractor_approved" ? null : "contractor_approved")} /><StatementFilterButton label="مشاور" active={!!columnFilters.consultant_approved} onClick={() => setActiveFilter(activeFilter === "consultant_approved" ? null : "consultant_approved")} /><StatementFilterButton label="کارفرما" active={!!columnFilters.employer_approved} onClick={() => setActiveFilter(activeFilter === "employer_approved" ? null : "employer_approved")} /></div></th>
                  <th className="p-3">اقدامات</th>
                </tr>
              </thead>
              <tbody>
                {filteredStatements.length === 0 ? (
                  <tr><td colSpan={8} className="p-6 text-center text-slate-400">صورت‌وضعیتی با فیلترهای انتخاب‌شده پیدا نشد.</td></tr>
                ) : filteredStatements.map((statement) => (
                  <Fragment key={statement.id}>
                    <tr className="border-t border-slate-100 transition hover:bg-slate-50/60">
                      <td className="p-3 text-slate-700">{statement.type}</td>
                      <td className="p-3 text-slate-700">{statement.section}</td>
                      <td className="p-3" dir="ltr">{statement.statement_no}</td>
                      <td className="p-3 text-slate-600" dir="ltr">
                        {statement.period_from ? `${statement.period_from}${statement.period_to ? " ← " + statement.period_to : ""}` : "—"}
                      </td>
                      <td className="p-3" dir="ltr">{formatRial(statement.amount)}</td>
                      <td className="p-3"><FinalBadge isFinal={statement.is_final} /></td>
                      <td className="p-3"><ApprovalMarks statement={statement} /></td>
                      <td className="p-3">
                        <span className="flex flex-wrap gap-0.5">
                          <RowAction onClick={() => void toggleIncomes(statement)}>
                            {openIncomes[statement.id] ? "بستن ثبت‌های درآمد" : "مشاهده ثبت‌های درآمد"}
                          </RowAction>
                          <RowAction onClick={() => setIncomeForm({ statement, income: null })}>ثبت درآمد جدید</RowAction>
                          <RowAction onClick={() => setStatementForm({ statement })}>ویرایش</RowAction>
                          <RowAction tone="danger" onClick={() => setDeleteTarget({ kind: "statement", id: statement.id, label: `${statement.type} ${statement.statement_no}` })}>حذف</RowAction>
                        </span>
                      </td>
                    </tr>
                    {openIncomes[statement.id]?.map((income) => (
                      <tr key={income.id} className="border-t border-slate-50 bg-slate-50/40 text-[11px]">
                        <td className="p-2.5" colSpan={2} dir="ltr">{income.letter_no || "—"}</td>
                        <td className="p-2.5 text-slate-500">ناخالص: <span dir="ltr">{formatRial(income.gross_amount)}</span></td>
                        <td className="p-2.5 text-slate-500" colSpan={2}>خالص پرداخته: <span dir="ltr">{formatRial(income.net_paid_amount)}</span></td>
                        <td className="p-2.5 font-semibold text-emerald-700" colSpan={2}>بستانکاری: <span dir="ltr">{formatRial(income.net_receivable_amount)}</span></td>
                        <td className="p-2.5">
                          <span className="flex flex-wrap items-center gap-0.5">
                            <WorkflowBadge status={income.workflow_status} />
                            <RowAction onClick={() => void downloadLetter(income)}>PDF</RowAction>
                            <RowAction onClick={() => void toggleFinal(income)}>{income.workflow_status === "draft" ? "تأیید نهایی" : "لغو تأیید"}</RowAction>
                            <RowAction onClick={() => setIncomeForm({ statement, income })}>ویرایش</RowAction>
                            <RowAction tone="danger" onClick={() => setDeleteTarget({ kind: "income", id: income.id, label: `نامهٔ ${income.letter_no || income.id.slice(0, 8)}` })}>حذف</RowAction>
                          </span>
                        </td>
                      </tr>
                    ))}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
          </>
        )}
      </div>

      {statementForm && (
        <StatementFormDialog contractId={contractId} statement={statementForm.statement} onClose={() => setStatementForm(null)} onSaved={() => void load()} />
      )}
      {incomeForm && (
        <IncomeFormDialog statementId={incomeForm.statement.id} statementAmount={incomeForm.statement.amount} income={incomeForm.income} onClose={() => setIncomeForm(null)} onSaved={() => void load()} />
      )}
      {deleteTarget && (
        <DeleteDialog kind={deleteTarget.kind} target={{ id: deleteTarget.id, label: deleteTarget.label }} onClose={() => setDeleteTarget(null)} onDeleted={() => { void load(); setOpenIncomes({}); }} />
      )}
    </div>
  );
}

function StatementFilterHeader({ label, active, onClick }: { label: string; active: boolean; onClick: () => void }) {
  return <th className="p-3"><StatementFilterButton label={label} active={active} onClick={onClick} /></th>;
}

function StatementFilterButton({ label, active, onClick }: { label: string; active: boolean; onClick: () => void }) {
  return <button type="button" title={`فیلتر ${label}`} onClick={onClick} className={`whitespace-nowrap rounded px-1 py-0.5 ${active ? "bg-teal-100 text-teal-800" : "hover:bg-slate-100"}`}>{label} <span aria-hidden="true">▾</span></button>;
}

function StatementColumnFilterEditor({ filterKey, value, onChange }: { filterKey: StatementColumnFilter; value: string; onChange: (value: string) => void }) {
  const common = "h-9 min-w-48 rounded-lg border border-slate-200 bg-white px-2.5 text-xs outline-none focus:border-teal-400";
  if (filterKey === "type") return <select className={common} value={value} onChange={(event) => onChange(event.target.value)}><option value="">همهٔ نوع‌ها</option>{(["وضعیت", "تعدیل", "مابه‌التفاوت"] as StatementType[]).map((type) => <option key={type} value={type}>{type}</option>)}</select>;
  if (filterKey === "section") return <select className={common} value={value} onChange={(event) => onChange(event.target.value)}><option value="">همهٔ بخش‌ها</option>{STATEMENT_SECTIONS.map((section) => <option key={section} value={section}>{section}</option>)}</select>;
  if (["is_final", "contractor_approved", "consultant_approved", "employer_approved"].includes(filterKey)) return <select className={common} value={value} onChange={(event) => onChange(event.target.value)}><option value="">همه</option><option value="true">بله</option><option value="false">خیر</option></select>;
  return <input className={common} type="text" value={value} onChange={(event) => onChange(event.target.value)} placeholder={filterKey === "period" ? "بخشی از تاریخ شمسی" : filterKey === "amount" ? "بخشی از مبلغ" : `جست‌وجو در ${STATEMENT_FILTER_LABELS[filterKey]}`} />;
}
