"use client";

/** ثبت درآمد — لیست سراسری با فیلتر وضعیت/قرارداد/صورت‌وضعیت، دانلود کاربرگ PDF و تأیید نهایی/لغو آن. */

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { downloadTechnicalOfficeFile, technicalOfficeApi } from "../api/technicalOfficeApi";
import { runSoon } from "../lib/defer";
import { DeleteDialog, RowAction } from "../components/DeleteDialog";
import { IncomeFormDialog } from "../components/IncomeFormDialog";
import { ImportDialog } from "../components/ImportDialog";
import { Button, EmptyState, ErrorState, Pagination, SummaryCard, WorkflowBadge } from "../components/ui";
import { formatRial } from "../lib/format";
import type { Income, IncomeWorkflow } from "../types";

const PAGE_SIZE = 25;

export function IncomesScreen() {
  const [items, setItems] = useState<Income[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [workflow, setWorkflow] = useState<"" | IncomeWorkflow>("");
  const [offset, setOffset] = useState(0);
  const [formOpen, setFormOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<Income | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Income | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const page = await technicalOfficeApi.listIncomes({ q: q || undefined, workflow_status: (workflow || undefined) as IncomeWorkflow | undefined, limit: PAGE_SIZE, offset });
      setItems(page.items);
      setTotal(page.total);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "دریافت ثبت‌های درآمد ناموفق بود");
    } finally {
      setLoading(false);
    }
  }, [q, workflow, offset]);

  useEffect(() => runSoon(() => void load()), [load]);

  const stats = items.reduce(
    (acc, income) => ({
      receivable: acc.receivable + (Number(income.net_receivable_amount) || 0),
      draft: acc.draft + (income.workflow_status === "draft" ? 1 : 0),
    }),
    { receivable: 0, draft: 0 }
  );

  async function toggleFinal(income: Income) {
    if (income.workflow_status === "draft") await technicalOfficeApi.finalizeIncome(income.id);
    else await technicalOfficeApi.unfinalizeIncome(income.id);
    void load();
  }

  async function downloadLetter(income: Income) {
    const filename = `income-letter-${(income.letter_no || income.id).replace(/\//g, "-")}.pdf`;
    await downloadTechnicalOfficeFile(`/technical-office/incomes/${income.id}/letter.pdf`, filename);
  }

  async function download(format: "csv" | "xlsx" | "pdf") {
    const params = new URLSearchParams({ format });
    if (q) params.set("q", q);
    if (workflow) params.set("workflow_status", workflow);
    await downloadTechnicalOfficeFile(`/technical-office/incomes/export?${params}`, `incomes.${format}`);
  }

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <SummaryCard title="کل نامه‌ها (با فیلتر فعلی)" value={total.toLocaleString("fa-IR")} />
        <SummaryCard title="جمع خالص بستانکاری (صفحهٔ فعلی)" value={formatRial(stats.receivable)} tone="green" />
        <SummaryCard title="در انتظار تأیید نهایی (صفحهٔ فعلی)" value={stats.draft.toLocaleString("fa-IR")} tone="amber" />
      </div>

      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-100 bg-white p-3">
        <input
          value={q}
          onChange={(event) => {
            setQ(event.target.value);
            setOffset(0);
          }}
          placeholder="جست‌وجو در شماره نامه…"
          className="h-9 min-w-48 flex-1 rounded-lg border border-slate-200 px-2.5 text-xs outline-none focus:border-teal-400"
          aria-label="جست‌وجو"
        />
        <select value={workflow} onChange={(event) => { setWorkflow(event.target.value as IncomeWorkflow | ""); setOffset(0); }} className="h-9 rounded-lg border border-slate-200 px-2 text-xs outline-none focus:border-teal-400" aria-label="وضعیت">
          <option value="">همهٔ وضعیت‌ها</option>
          <option value="draft">پیش‌نویس</option>
          <option value="final">تأیید نهایی</option>
        </select>
        <span className="flex-1" />
        <Button onClick={() => setFormOpen(true)}>رکورد جدید</Button>
        <Button variant="soft" onClick={() => setImportOpen(true)}>ورود از اکسل</Button>
        <Button variant="soft" onClick={() => void download("pdf")} title="همهٔ نامه‌های فیلترشده در یک PDF">خروجی PDF</Button>
        <Button variant="soft" onClick={() => void download("xlsx")}>خروجی اکسل</Button>
        <Button variant="soft" onClick={() => void download("csv")}>خروجی CSV</Button>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
        {loading ? (
          <p className="p-8 text-center text-sm text-slate-400">در حال بارگذاری…</p>
        ) : error ? (
          <ErrorState message={error} onRetry={() => void load()} />
        ) : items.length === 0 ? (
          <EmptyState
            message="هنوز نامه‌ای ثبت نشده است — یک ثبت درآمد جدید بسازید؛ محاسبهٔ کسرها به‌صورت خودکار انجام می‌شود."
            action={<Button onClick={() => setFormOpen(true)}>ثبت درآمد جدید</Button>}
          />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1020px] text-right text-xs">
                <thead className="bg-slate-50 text-slate-500">
                  <tr>
                    <th className="p-3">نامه</th>
                    <th className="p-3">تاریخ</th>
                    <th className="p-3">قرارداد / صورت‌وضعیت</th>
                    <th className="p-3">ناخالص</th>
                    <th className="p-3">خالص پرداخته</th>
                    <th className="p-3">مالیات ارزش افزوده</th>
                    <th className="p-3">خالص بستانکاری</th>
                    <th className="p-3">وضعیت</th>
                    <th className="p-3">اقدامات</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((income) => (
                    <tr key={income.id} className="border-t border-slate-100 transition hover:bg-slate-50/60">
                      <td className="p-3 font-medium text-slate-800" dir="ltr">{income.letter_no || "—"}</td>
                      <td className="p-3 text-slate-600" dir="ltr">{income.letter_date || "—"}</td>
                      <td className="max-w-64 p-3 text-slate-600">
                        {income.contract_id && (
                          <Link href={`/technical-office/contracts/${income.contract_id}`} className="block truncate hover:text-teal-700">
                            {income.project_name || income.contract_display_name}
                          </Link>
                        )}
                        <span className="text-[10px] text-slate-400" dir="ltr">
                          {income.contract_no} · {income.statement_type} {income.statement_no}
                        </span>
                        {(income.statement_period_from || income.statement_period_to) && (
                          <span className="block text-[10px] text-slate-400" dir="ltr">
                            از {income.statement_period_from || "…"} تا {income.statement_period_to || "…"}
                          </span>
                        )}
                      </td>
                      <td className="p-3" dir="ltr">{formatRial(income.gross_amount)}</td>
                      <td className="p-3" dir="ltr">{formatRial(income.net_paid_amount)}</td>
                      <td className="p-3" dir="ltr">{formatRial(income.vat_amount)}</td>
                      <td className="p-3 font-semibold text-emerald-700" dir="ltr">{formatRial(income.net_receivable_amount)}</td>
                      <td className="p-3"><WorkflowBadge status={income.workflow_status} /></td>
                      <td className="p-3">
                        <span className="flex flex-wrap gap-0.5">
                          <RowAction onClick={() => void downloadLetter(income)}>دانلود PDF</RowAction>
                          <RowAction onClick={() => void toggleFinal(income)}>{income.workflow_status === "draft" ? "تأیید نهایی" : "لغو تأیید"}</RowAction>
                          <RowAction onClick={() => setEditTarget(income)}>ویرایش</RowAction>
                          <RowAction tone="danger" onClick={() => setDeleteTarget(income)}>حذف</RowAction>
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination offset={offset} limit={PAGE_SIZE} total={total} onPage={setOffset} />
          </>
        )}
      </div>

      {formOpen && <IncomeFormDialog onClose={() => setFormOpen(false)} onSaved={() => void load()} />}
      {importOpen && <ImportDialog kind="incomes" onClose={() => setImportOpen(false)} onImported={() => void load()} />}
      {editTarget && <IncomeFormDialog statementId={editTarget.statement_id} income={editTarget} onClose={() => setEditTarget(null)} onSaved={() => void load()} />}
      {deleteTarget && (
        <DeleteDialog
          kind="income"
          target={{ id: deleteTarget.id, label: `نامهٔ ${deleteTarget.letter_no || deleteTarget.id.slice(0, 8)}` }}
          onClose={() => setDeleteTarget(null)}
          onDeleted={() => void load()}
        />
      )}
    </div>
  );
}
