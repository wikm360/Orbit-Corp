"use client";

/** صورت‌وضعیت‌ها — لیست سراسری با فیلتر قرارداد/نوع/قطعی، گردش تایید سه‌مرحله‌ای و ناوبری به ثبت‌های درآمد. */

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { downloadTechnicalOfficeFile, technicalOfficeApi } from "../api/technicalOfficeApi";
import { runSoon } from "../lib/defer";
import { DeleteDialog, RowAction } from "../components/DeleteDialog";
import { ImportDialog } from "../components/ImportDialog";
import { StatementFormDialog } from "../components/StatementFormDialog";
import { ApprovalMarks, Button, EmptyState, ErrorState, FinalBadge, Pagination, SummaryCard } from "../components/ui";
import { formatRial } from "../lib/format";
import type { Statement, StatementType } from "../types";

const PAGE_SIZE = 25;

export function StatementsScreen() {
  const [items, setItems] = useState<Statement[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [type, setType] = useState<"" | StatementType>("");
  const [isFinal, setIsFinal] = useState<"" | "true" | "false">("");
  const [offset, setOffset] = useState(0);
  const [formTarget, setFormTarget] = useState<{ contractId: string; statement?: Statement | null } | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Statement | null>(null);
  const [importOpen, setImportOpen] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const page = await technicalOfficeApi.listStatements({
        q: q || undefined,
        type: (type || undefined) as StatementType | undefined,
        is_final: isFinal === "" ? undefined : isFinal === "true",
        limit: PAGE_SIZE,
        offset,
      });
      setItems(page.items);
      setTotal(page.total);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "دریافت صورت‌وضعیت‌ها ناموفق بود");
    } finally {
      setLoading(false);
    }
  }, [q, type, isFinal, offset]);

  useEffect(() => runSoon(() => void load()), [load]);

  const stats = useMemo(() => {
    const finalSum = items.filter((item) => item.is_final).reduce((sum, item) => sum + (Number(item.amount) || 0), 0);
    const openSum = items.filter((item) => !item.is_final).reduce((sum, item) => sum + (Number(item.amount) || 0), 0);
    return { total, finalSum, openSum };
  }, [items, total]);

  async function download(format: "csv" | "xlsx") {
    const params = new URLSearchParams({ format });
    if (q) params.set("q", q);
    if (type) params.set("type", type);
    if (isFinal) params.set("is_final", isFinal);
    await downloadTechnicalOfficeFile(`/technical-office/statements/export?${params}`, `statements.${format}`);
  }

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <SummaryCard title="کل صورت‌وضعیت‌ها (با فیلتر فعلی)" value={total.toLocaleString("fa-IR")} />
        <SummaryCard title="جمع مبالغ قطعی (صفحهٔ فعلی)" value={formatRial(stats.finalSum)} tone="green" />
        <SummaryCard title="جمع مبالغ غیرقطعی (صفحهٔ فعلی)" value={formatRial(stats.openSum)} tone="amber" />
      </div>

      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-100 bg-white p-3">
        <input
          value={q}
          onChange={(event) => {
            setQ(event.target.value);
            setOffset(0);
          }}
          placeholder="جست‌وجو در شماره قرارداد، نام پروژه و شماره صورت‌وضعیت…"
          className="h-9 min-w-56 flex-1 rounded-lg border border-slate-200 px-2.5 text-xs outline-none focus:border-teal-400"
          aria-label="جست‌وجو"
        />
        <select value={type} onChange={(event) => { setType(event.target.value as StatementType | ""); setOffset(0); }} className="h-9 rounded-lg border border-slate-200 px-2 text-xs outline-none focus:border-teal-400" aria-label="نوع">
          <option value="">همهٔ انواع</option>
          <option value="وضعیت">وضعیت</option>
          <option value="تعدیل">تعدیل</option>
          <option value="مابه‌التفاوت">مابه‌التفاوت</option>
        </select>
        <select value={isFinal} onChange={(event) => { setIsFinal(event.target.value as "" | "true" | "false"); setOffset(0); }} className="h-9 rounded-lg border border-slate-200 px-2 text-xs outline-none focus:border-teal-400" aria-label="قطعی">
          <option value="">قطعی و غیرقطعی</option>
          <option value="true">قطعی</option>
          <option value="false">غیرقطعی</option>
        </select>
        <span className="flex-1" />
        <Button onClick={() => setFormTarget({ contractId: "" })}>رکورد جدید</Button>
        <Button variant="soft" onClick={() => setImportOpen(true)}>ورود از اکسل</Button>
        <Button variant="soft" onClick={() => void download("xlsx")}>خروجی اکسل</Button>
        <Button variant="soft" onClick={() => void download("csv")}>خروجی CSV</Button>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
        {loading ? (
          <p className="p-8 text-center text-sm text-slate-400">در حال بارگذاری…</p>
        ) : error ? (
          <ErrorState message={error} onRetry={() => void load()} />
        ) : items.length === 0 ? (
          <EmptyState message="هنوز صورت‌وضعیتی ثبت نشده است — از صفحهٔ جزئیات یک قرارداد یا از ورود اکسل شروع کنید." />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[900px] text-right text-xs">
                <thead className="bg-slate-50 text-slate-500">
                  <tr>
                    <th className="p-3">نام پروژه</th>
                    <th className="p-3">شماره قرارداد</th>
                    <th className="p-3">نوع</th>
                    <th className="p-3">شماره</th>
                    <th className="p-3">دوره</th>
                    <th className="p-3">مبلغ</th>
                    <th className="p-3">وضعیت</th>
                    <th className="p-3">گردش تایید</th>
                    <th className="p-3">اقدامات</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((statement) => (
                    <tr key={statement.id} className="border-t border-slate-100 transition hover:bg-slate-50/60">
                      <td className="max-w-56 truncate p-3 text-slate-700" title={statement.contract_display_name ?? undefined}>
                        <Link href={`/technical-office/contracts/${statement.contract_id}`} className="hover:text-teal-700">
                          {statement.project_name || statement.contract_display_name || "—"}
                        </Link>
                      </td>
                      <td className="p-3" dir="ltr">{statement.contract_no}</td>
                      <td className="p-3 text-slate-600">{statement.type}</td>
                      <td className="p-3" dir="ltr">{statement.statement_no}</td>
                      <td className="p-3 text-slate-600" dir="ltr">
                        {statement.period_from ? `${statement.period_from}${statement.period_to ? " ← " + statement.period_to : ""}` : "—"}
                      </td>
                      <td className="p-3" dir="ltr">{formatRial(statement.amount)}</td>
                      <td className="p-3"><FinalBadge isFinal={statement.is_final} /></td>
                      <td className="p-3"><ApprovalMarks statement={statement} /></td>
                      <td className="p-3">
                        <span className="flex flex-wrap gap-0.5">
                          <RowAction onClick={() => setFormTarget({ contractId: statement.contract_id, statement })}>ویرایش</RowAction>
                          <RowAction tone="danger" onClick={() => setDeleteTarget(statement)}>حذف</RowAction>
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

      {formTarget && (
        <StatementFormDialog contractId={formTarget.contractId} statement={formTarget.statement} onClose={() => setFormTarget(null)} onSaved={() => void load()} />
      )}
      {deleteTarget && <DeleteDialog kind="statement" target={{ id: deleteTarget.id, label: `${deleteTarget.type} ${deleteTarget.statement_no}` }} onClose={() => setDeleteTarget(null)} onDeleted={() => void load()} />}
      {importOpen && <ImportDialog kind="statements" onClose={() => setImportOpen(false)} onImported={() => void load()} />}
    </div>
  );
}
