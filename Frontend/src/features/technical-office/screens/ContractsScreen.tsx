"use client";

/** قراردادها — کارت‌های خلاصه، نوار ابزار فیلتر/جست‌وجو، جدول با مرتب‌سازی و صفحه‌بندی،
 *  فرم ساخت/ویرایش، دیالوگ ورود از اکسل و خروجی اکسل/CSV. */

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { downloadTechnicalOfficeFile, technicalOfficeApi } from "../api/technicalOfficeApi";
import { runSoon } from "../lib/defer";
import { ContractFormDialog } from "../components/ContractFormDialog";
import { DeleteDialog, RowAction } from "../components/DeleteDialog";
import { ImportDialog } from "../components/ImportDialog";
import { Button, EmptyState, ErrorState, Pagination, StatusBadge, SummaryCard } from "../components/ui";
import { formatRial } from "../lib/format";
import type { Contract, ContractStatus } from "../types";

const PAGE_SIZE = 25;

type SortKey = "display_name" | "contract_no" | "contractor_company" | "amount" | "status";

export function ContractsScreen() {
  const [items, setItems] = useState<Contract[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [province, setProvince] = useState("");
  const [employer, setEmployer] = useState("");
  const [company, setCompany] = useState("");
  const [status, setStatus] = useState<"" | ContractStatus>("");
  const [offset, setOffset] = useState(0);
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "display_name", dir: 1 });
  const [formTarget, setFormTarget] = useState<Contract | null | undefined>(undefined); // undefined = closed
  const [deleteTarget, setDeleteTarget] = useState<Contract | null>(null);
  const [importOpen, setImportOpen] = useState(false);

  const filters = useMemo(
    () => ({ q: q || undefined, province: province || undefined, employer: employer || undefined, contractor_company: company || undefined, status: (status || undefined) as ContractStatus | undefined }),
    [q, province, employer, company, status]
  );

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const page = await technicalOfficeApi.listContracts({ ...filters, limit: 500, offset: 0 });
      setItems(page.items);
      setTotal(page.total);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "دریافت قراردادها ناموفق بود");
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => runSoon(() => void load()), [load]);

  const stats = useMemo(() => {
    const active = items.filter((item) => item.status === "active").length;
    const closed = items.filter((item) => item.status === "closed").length;
    const cancelled = items.filter((item) => item.status === "cancelled").length;
    const amountSum = items.reduce((sum, item) => sum + (Number(item.amount) || 0), 0);
    return { total, active, closed, cancelled, amountSum };
  }, [items, total]);

  const sorted = useMemo(() => {
    const rows = [...items];
    rows.sort((a, b) => {
      if (sort.key === "amount") {
        return ((Number(a.amount) || 0) - (Number(b.amount) || 0)) * sort.dir;
      }
      const left = String(a[sort.key] ?? "");
      const right = String(b[sort.key] ?? "");
      return left.localeCompare(right, "fa-IR") * sort.dir;
    });
    return rows.slice(offset, offset + PAGE_SIZE);
  }, [items, sort, offset]);

  function toggleSort(key: SortKey) {
    setSort((current) => ({ key, dir: current.key === key && current.dir === 1 ? -1 : 1 }));
    setOffset(0);
  }

  async function download(format: "csv" | "xlsx") {
    const params = new URLSearchParams({ format });
    Object.entries(filters).forEach(([key, value]) => value && params.set(key, String(value)));
    await downloadTechnicalOfficeFile(`/technical-office/contracts/export?${params}`, `contracts.${format}`);
  }

  const th = (key: SortKey, label: string) => (
    <th className="p-3">
      <button type="button" onClick={() => toggleSort(key)} className="inline-flex items-center gap-1 hover:text-teal-700">
        {label}
        {sort.key === key && <span aria-hidden="true">{sort.dir === 1 ? "▲" : "▼"}</span>}
      </button>
    </th>
  );

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <SummaryCard title="کل قراردادها" value={stats.total.toLocaleString("fa-IR")} />
        <SummaryCard title="فعال" value={stats.active.toLocaleString("fa-IR")} tone="green" />
        <SummaryCard title="مختوم" value={stats.closed.toLocaleString("fa-IR")} />
        <SummaryCard title="لغو شده" value={stats.cancelled.toLocaleString("fa-IR")} tone="red" />
        <SummaryCard title="جمع مبالغ (صفحهٔ فعلی)" value={formatRial(stats.amountSum)} hint="فیلترها روی جمع اثر می‌گذارند" />
      </div>

      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-100 bg-white p-3">
        <input
          value={q}
          onChange={(event) => {
            setQ(event.target.value);
            setOffset(0);
          }}
          placeholder="جست‌وجو در شماره قرارداد و نام‌ها…"
          className="h-9 min-w-48 flex-1 rounded-lg border border-slate-200 px-2.5 text-xs outline-none focus:border-teal-400"
          aria-label="جست‌وجو"
        />
        <input value={province} onChange={(event) => { setProvince(event.target.value); setOffset(0); }} placeholder="استان" className="h-9 w-28 rounded-lg border border-slate-200 px-2.5 text-xs outline-none focus:border-teal-400" aria-label="استان" />
        <input value={employer} onChange={(event) => { setEmployer(event.target.value); setOffset(0); }} placeholder="کارفرما" className="h-9 w-36 rounded-lg border border-slate-200 px-2.5 text-xs outline-none focus:border-teal-400" aria-label="کارفرما" />
        <input value={company} onChange={(event) => { setCompany(event.target.value); setOffset(0); }} placeholder="شرکت" className="h-9 w-40 rounded-lg border border-slate-200 px-2.5 text-xs outline-none focus:border-teal-400" aria-label="شرکت" />
        <select value={status} onChange={(event) => { setStatus(event.target.value as ContractStatus | ""); setOffset(0); }} className="h-9 rounded-lg border border-slate-200 px-2 text-xs outline-none focus:border-teal-400" aria-label="وضعیت">
          <option value="">همهٔ وضعیت‌ها</option>
          <option value="active">فعال</option>
          <option value="closed">مختوم</option>
          <option value="cancelled">لغو شده</option>
        </select>
        <span className="flex-1" />
        <Button onClick={() => setFormTarget(null)}>رکورد جدید</Button>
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
          <EmptyState
            message="هنوز قراردادی ثبت نشده است — اولین قرارداد را ایجاد کنید یا از اکسل وارد کنید."
            action={<Button onClick={() => setFormTarget(null)}>ایجاد قرارداد</Button>}
          />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[880px] text-right text-xs">
                <thead className="bg-slate-50 text-slate-500">
                  <tr>
                    {th("display_name", "قرارداد")}
                    {th("contract_no", "شماره قرارداد")}
                    {th("contractor_company", "پیمانکار")}
                    <th className="p-3">کارفرما</th>
                    <th className="p-3">استان</th>
                    {th("amount", "مبلغ قرارداد")}
                    {th("status", "وضعیت")}
                    <th className="p-3">اقدامات</th>
                  </tr>
                </thead>
                <tbody>
                  {sorted.map((contract) => (
                    <tr key={contract.id} className="border-t border-slate-100 transition hover:bg-slate-50/60">
                      <td className="max-w-56 truncate p-3 font-medium text-slate-800" title={contract.display_name}>
                        <Link href={`/technical-office/contracts/${contract.id}`} className="hover:text-teal-700">
                          {contract.display_name}
                        </Link>
                      </td>
                      <td className="p-3" dir="ltr">{contract.contract_no}</td>
                      <td className="p-3 text-slate-600">{contract.contractor_company}</td>
                      <td className="p-3 text-slate-600">{contract.employer ?? "—"}</td>
                      <td className="p-3 text-slate-600">{contract.province ?? "—"}</td>
                      <td className="p-3" dir="ltr">{formatRial(contract.amount)}</td>
                      <td className="p-3"><StatusBadge status={contract.status} /></td>
                      <td className="p-3">
                        <span className="flex flex-wrap gap-0.5">
                          <RowAction onClick={() => setFormTarget(contract)}>ویرایش</RowAction>
                          <RowAction tone="danger" onClick={() => setDeleteTarget(contract)}>حذف</RowAction>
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

      {formTarget !== undefined && (
        <ContractFormDialog contract={formTarget} onClose={() => setFormTarget(undefined)} onSaved={() => void load()} />
      )}
      {deleteTarget && <DeleteDialog kind="contract" target={{ id: deleteTarget.id, label: deleteTarget.display_name }} onClose={() => setDeleteTarget(null)} onDeleted={() => void load()} />}
      {importOpen && <ImportDialog kind="contracts" onClose={() => setImportOpen(false)} onImported={() => void load()} />}
    </div>
  );
}
