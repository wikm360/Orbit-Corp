"use client";

/** جزئیات قرارداد — خلاصه و آمار، جدول صورت‌وضعیت‌ها و زیر آن ثبت‌های درآمد هر صورت‌وضعیت (ناوبری دوطرفه). */

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Fragment, useCallback, useEffect, useState } from "react";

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
import type { ContractDetail, Income, IncomeSummary, Statement } from "../types";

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
          <div className="overflow-x-auto">
            <table className="w-full min-w-[880px] text-right text-xs">
              <thead className="bg-slate-50 text-slate-500">
                <tr>
                  <th className="p-3">نوع</th>
                  <th className="p-3">بخش</th>
                  <th className="p-3">شماره</th>
                  <th className="p-3">دوره</th>
                  <th className="p-3">مبلغ</th>
                  <th className="p-3">وضعیت</th>
                  <th className="p-3">گردش تایید</th>
                  <th className="p-3">اقدامات</th>
                </tr>
              </thead>
              <tbody>
                {statements.map((statement) => (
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
