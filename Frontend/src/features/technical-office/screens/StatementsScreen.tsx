"use client";

/** صورت‌وضعیت‌ها — نمای گروهی: ردیف‌ها قراردادها (پروژه‌ها) هستند و با کلیک، صورت‌وضعیت‌های همان
 * قرارداد به‌صورت کشویی (به‌ترتیب از آخرین به اولین) باز می‌شود. کارت‌های بالای صفحه و پنل جمع
 * هر نوع در انتهای صفحه از سرور می‌آیند و روی «کلِ نتایج فیلترشده» اعمال می‌شوند، نه فقط صفحهٔ فعلی. */

import Link from "next/link";
import { Fragment, useCallback, useEffect, useState } from "react";

import { downloadTechnicalOfficeFile, technicalOfficeApi } from "../api/technicalOfficeApi";
import { runSoon } from "../lib/defer";
import { DeleteDialog, RowAction } from "../components/DeleteDialog";
import { ImportDialog } from "../components/ImportDialog";
import { StatementFormDialog } from "../components/StatementFormDialog";
import { ApprovalMarks, Button, EmptyState, ErrorState, FinalBadge, Pagination, SummaryCard } from "../components/ui";
import { formatRial } from "../lib/format";
import type { Contract, Statement, StatementGroup, StatementsSummary, StatementSection, StatementType } from "../types";

const PAGE_SIZE = 25;

const ORDER_OPTIONS = [
  { value: "newest", label: "از آخرین به اولین", order_by: "created_at", order: "desc" },
  { value: "oldest", label: "از اولین به آخرین", order_by: "created_at", order: "asc" },
  { value: "amount_desc", label: "مبلغ: بیشتر به کمتر", order_by: "amount", order: "desc" },
  { value: "amount_asc", label: "مبلغ: کمتر به بیشتر", order_by: "amount", order: "asc" },
  { value: "statement_no", label: "شماره صورت‌وضعیت", order_by: "statement_no", order: "asc" },
] as const;

type OrderKey = (typeof ORDER_OPTIONS)[number]["value"];
type ColumnFilterKey = "project" | "contract_no" | "company" | "type" | "section" | "statement_no" | "period" | "amount" | "is_final" | "contractor_approved" | "consultant_approved" | "employer_approved" | "statement_count" | "statements_amount";
const FILTER_LABELS: Record<ColumnFilterKey, string> = {
  project: "نام پروژه", contract_no: "شماره قرارداد", company: "شرکت پیمانکار", type: "نوع",
  section: "بخش", statement_no: "شماره", period: "دوره", amount: "مبلغ", is_final: "وضعیت",
  contractor_approved: "تایید پیمانکار", consultant_approved: "تایید مشاور", employer_approved: "تایید کارفرما",
  statement_count: "تعداد صورت‌وضعیت", statements_amount: "جمع مبالغ",
};

export function StatementsScreen() {
  const [groups, setGroups] = useState<StatementGroup[]>([]);
  const [total, setTotal] = useState(0);
  const [summary, setSummary] = useState<StatementsSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [type, setType] = useState<"" | StatementType>("");
  const [isFinal, setIsFinal] = useState<"" | "true" | "false">("");
  const [contractId, setContractId] = useState("");
  const [columnFilters, setColumnFilters] = useState<Partial<Record<ColumnFilterKey, string>>>({});
  const [activeFilter, setActiveFilter] = useState<ColumnFilterKey | null>(null);
  const [orderKey, setOrderKey] = useState<OrderKey>("newest");
  const [offset, setOffset] = useState(0);
  const [contracts, setContracts] = useState<Contract[]>([]);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [formTarget, setFormTarget] = useState<{ contractId: string; statement?: Statement | null } | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Statement | null>(null);
  const [importOpen, setImportOpen] = useState(false);

  const currentOrder = ORDER_OPTIONS.find((option) => option.value === orderKey) ?? ORDER_OPTIONS[0];

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const page = await technicalOfficeApi.listStatementsGrouped({
        contract_id: contractId || undefined,
        type: (columnFilters.type || type || undefined) as StatementType | undefined,
        q: q || undefined,
        project: columnFilters.project || undefined,
        contract_no: columnFilters.contract_no || undefined,
        company: columnFilters.company || undefined,
        statement_count: columnFilters.statement_count ? Number(columnFilters.statement_count) : undefined,
        statements_amount: columnFilters.statements_amount || undefined,
        section: columnFilters.section as StatementSection | undefined,
        statement_no: columnFilters.statement_no || undefined,
        period: columnFilters.period || undefined,
        amount: columnFilters.amount || undefined,
        is_final: columnFilters.is_final ? columnFilters.is_final === "true" : (isFinal === "" ? undefined : isFinal === "true"),
        contractor_approved: columnFilters.contractor_approved ? columnFilters.contractor_approved === "true" : undefined,
        consultant_approved: columnFilters.consultant_approved ? columnFilters.consultant_approved === "true" : undefined,
        employer_approved: columnFilters.employer_approved ? columnFilters.employer_approved === "true" : undefined,
        order_by: currentOrder.order_by,
        order: currentOrder.order,
        limit: PAGE_SIZE,
        offset,
      });
      setGroups(page.items);
      setTotal(page.total);
      setSummary(page.summary);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "دریافت صورت‌وضعیت‌ها ناموفق بود");
    } finally {
      setLoading(false);
    }
  }, [columnFilters, contractId, isFinal, offset, q, type, currentOrder.order, currentOrder.order_by]);

  useEffect(() => runSoon(() => void load()), [load]);

  // لینک «مشاهده در صفحهٔ صورت‌وضعیت‌ها» از جزئیات قرارداد با ?contract_id= می‌آید.
  useEffect(
    () =>
      runSoon(() => {
        const fromUrl = new URLSearchParams(window.location.search).get("contract_id");
        if (fromUrl) setContractId(fromUrl);
      }),
    [],
  );

  // فهرست قراردادهای دراپ‌داون فقط یک بار بارگذاری می‌شود؛ خطایش توسط خطای بارگذاری اصلی پوشش داده می‌شود.
  useEffect(() => {
    runSoon(async () => {
      try {
        const page = await technicalOfficeApi.listContracts({ limit: 500 });
        setContracts(page.items);
      } catch {
        /* دراپ‌داون کمکی است */
      }
    });
  }, []);

  function selectContract(id: string) {
    setContractId(id);
    setOffset(0);
    if (id) setExpanded((prev) => ({ ...prev, [id]: true }));
    // فیلتر فعال را در URL نگه می‌داریم تا لینک قابل اشتراک باشد.
    const url = new URL(window.location.href);
    if (id) url.searchParams.set("contract_id", id);
    else url.searchParams.delete("contract_id");
    window.history.replaceState(null, "", url);
  }

  function toggleGroup(id: string) {
    setExpanded((prev) => ({ ...prev, [id]: !prev[id] }));
  }

  async function download(format: "csv" | "xlsx") {
    const params = new URLSearchParams({ format });
    if (q) params.set("q", q);
    if (columnFilters.type || type) params.set("type", columnFilters.type || type);
    if (isFinal) params.set("is_final", isFinal);
    if (contractId) params.set("contract_id", contractId);
    Object.entries(columnFilters).forEach(([key, value]) => { if (value) params.set(key, value); });
    await downloadTechnicalOfficeFile(`/technical-office/statements/export?${params}`, `statements.${format}`);
  }

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <SummaryCard title="کل صورت‌وضعیت‌ها (با فیلتر فعلی)" value={(summary?.total_count ?? 0).toLocaleString("fa-IR")} />
        <SummaryCard title="جمع کل مبالغ" value={formatRial(summary?.total_amount ?? "0")} />
        <SummaryCard title="جمع مبالغ قطعی" value={formatRial(summary?.final_amount ?? "0")} tone="green" />
        <SummaryCard title="جمع مبالغ غیرقطعی" value={formatRial(summary?.non_final_amount ?? "0")} tone="amber" />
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
        <select
          value={contractId}
          onChange={(event) => selectContract(event.target.value)}
          className="h-9 max-w-72 rounded-lg border border-slate-200 px-2 text-xs outline-none focus:border-teal-400"
          aria-label="قرارداد"
        >
          <option value="">همهٔ قراردادها</option>
          {contracts.map((contract) => (
            <option key={contract.id} value={contract.id}>
              {contract.display_name} — {contract.contract_no}
            </option>
          ))}
        </select>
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
        <select
          value={orderKey}
          onChange={(event) => { setOrderKey(event.target.value as OrderKey); setOffset(0); }}
          className="h-9 rounded-lg border border-slate-200 px-2 text-xs outline-none focus:border-teal-400"
          aria-label="ترتیب صورت‌وضعیت‌ها"
        >
          {ORDER_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>{option.label}</option>
          ))}
        </select>
        <span className="flex-1" />
        <Button onClick={() => setFormTarget({ contractId: contractId || "" })}>رکورد جدید</Button>
        <Button variant="soft" onClick={() => setImportOpen(true)}>ورود از اکسل</Button>
        <Button variant="soft" onClick={() => void download("xlsx")}>خروجی اکسل</Button>
        <Button variant="soft" onClick={() => void download("csv")}>خروجی CSV</Button>
      </div>

      {activeFilter && (
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-teal-200 bg-teal-50/60 p-3 text-xs">
          <span className="font-medium text-slate-700">فیلتر ستون «{FILTER_LABELS[activeFilter]}»</span>
          <ColumnFilterEditor
            filterKey={activeFilter}
            value={columnFilters[activeFilter] ?? (activeFilter === "type" ? type : activeFilter === "is_final" ? isFinal : "")}
            onChange={(value) => { setColumnFilters((current) => ({ ...current, [activeFilter]: value })); setOffset(0); }}
          />
          <Button variant="soft" onClick={() => { setColumnFilters((current) => { const next = { ...current }; delete next[activeFilter]; return next; }); setOffset(0); }}>پاک‌کردن این فیلتر</Button>
          <Button variant="soft" onClick={() => setActiveFilter(null)}>بستن</Button>
        </div>
      )}

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
        {loading ? (
          <p className="p-8 text-center text-sm text-slate-400">در حال بارگذاری…</p>
        ) : error ? (
          <ErrorState message={error} onRetry={() => void load()} />
        ) : groups.length === 0 ? (
          <EmptyState message="هنوز صورت‌وضعیتی ثبت نشده است — از صفحهٔ جزئیات یک قرارداد یا از ورود اکسل شروع کنید." />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[960px] text-right text-xs">
                <thead className="bg-slate-50 text-slate-500">
                  <tr>
                    <FilterHeader label="نام پروژه" filterKey="project" active={!!columnFilters.project} onClick={() => setActiveFilter(activeFilter === "project" ? null : "project")} />
                    <FilterHeader label="شماره قرارداد" filterKey="contract_no" active={!!columnFilters.contract_no} onClick={() => setActiveFilter(activeFilter === "contract_no" ? null : "contract_no")} />
                    <FilterHeader label="شرکت پیمانکار" filterKey="company" active={!!columnFilters.company} onClick={() => setActiveFilter(activeFilter === "company" ? null : "company")} />
                    <FilterHeader label="تعداد صورت‌وضعیت" filterKey="statement_count" active={!!columnFilters.statement_count} onClick={() => setActiveFilter(activeFilter === "statement_count" ? null : "statement_count")} />
                    <FilterHeader label="جمع مبالغ" filterKey="statements_amount" active={!!columnFilters.statements_amount} onClick={() => setActiveFilter(activeFilter === "statements_amount" ? null : "statements_amount")} />
                    <th className="p-3">اقدامات</th>
                  </tr>
                </thead>
                <tbody>
                  {groups.map((group) => {
                    const contract = group.contract;
                    const open = !!expanded[contract.id];
                    return (
                      <Fragment key={contract.id}>
                        <tr
                          className={`cursor-pointer border-t border-slate-100 transition ${open ? "bg-teal-50/40" : "hover:bg-slate-50/60"}`}
                          onClick={() => toggleGroup(contract.id)}
                        >
                          <td className="max-w-56 truncate p-3 text-slate-700" title={contract.display_name}>
                            <button
                              type="button"
                              aria-expanded={open}
                              aria-label={open ? "بستن صورت‌وضعیت‌های این قرارداد" : "نمایش صورت‌وضعیت‌های این قرارداد"}
                              className="me-1.5 inline-flex h-5 w-5 items-center justify-center rounded border border-slate-200 bg-white text-[10px] text-slate-500"
                              onClick={(event) => { event.stopPropagation(); toggleGroup(contract.id); }}
                            >
                              {open ? "▾" : "▸"}
                            </button>
                            <Link
                              href={`/technical-office/contracts/${contract.id}`}
                              className="hover:text-teal-700"
                              onClick={(event) => event.stopPropagation()}
                            >
                              {contract.project_name || contract.display_name || "—"}
                            </Link>
                          </td>
                          <td className="p-3" dir="ltr">{contract.contract_no}</td>
                          <td className="max-w-48 truncate p-3 text-slate-600" title={contract.contractor_company}>
                            {contract.contractor_company}
                          </td>
                          <td className="p-3">{group.statement_count.toLocaleString("fa-IR")}</td>
                          <td className="p-3" dir="ltr">{formatRial(group.statements_amount)}</td>
                          <td className="p-3" onClick={(event) => event.stopPropagation()}>
                            <span className="flex flex-wrap gap-0.5">
                              <RowAction onClick={() => toggleGroup(contract.id)}>{open ? "بستن" : "مشاهده صورت‌وضعیت‌ها"}</RowAction>
                              <RowAction onClick={() => setFormTarget({ contractId: contract.id })}>افزودن صورت‌وضعیت</RowAction>
                            </span>
                          </td>
                        </tr>
                        {open && (
                          <tr className="border-t border-slate-100 bg-slate-50/40">
                            <td colSpan={6} className="p-0">
                              {group.statements.length === 0 ? (
                                <p className="p-4 text-center text-[11px] text-slate-400">
                                  برای این قرارداد صورت‌وضعیتی منطبق با فیلتر فعلی وجود ندارد.
                                </p>
                              ) : (
                                <table className="w-full text-right text-[11px]">
                                  <thead className="text-slate-400">
                                    <tr>
                                      <FilterHeader label="نوع" filterKey="type" active={!!type || !!columnFilters.type} onClick={() => setActiveFilter(activeFilter === "type" ? null : "type")} />
                                      <FilterHeader label="بخش" filterKey="section" active={!!columnFilters.section} onClick={() => setActiveFilter(activeFilter === "section" ? null : "section")} />
                                      <FilterHeader label="شماره" filterKey="statement_no" active={!!columnFilters.statement_no} onClick={() => setActiveFilter(activeFilter === "statement_no" ? null : "statement_no")} />
                                      <FilterHeader label="دوره" filterKey="period" active={!!columnFilters.period} onClick={() => setActiveFilter(activeFilter === "period" ? null : "period")} />
                                      <FilterHeader label="مبلغ" filterKey="amount" active={!!columnFilters.amount} onClick={() => setActiveFilter(activeFilter === "amount" ? null : "amount")} />
                                      <FilterHeader label="وضعیت" filterKey="is_final" active={!!columnFilters.is_final || isFinal !== ""} onClick={() => setActiveFilter(activeFilter === "is_final" ? null : "is_final")} />
                                      <th className="px-4 py-2 font-medium"><div className="flex gap-1"><FilterHeaderButton label="پیمانکار" active={!!columnFilters.contractor_approved} onClick={() => setActiveFilter(activeFilter === "contractor_approved" ? null : "contractor_approved")} /><FilterHeaderButton label="مشاور" active={!!columnFilters.consultant_approved} onClick={() => setActiveFilter(activeFilter === "consultant_approved" ? null : "consultant_approved")} /><FilterHeaderButton label="کارفرما" active={!!columnFilters.employer_approved} onClick={() => setActiveFilter(activeFilter === "employer_approved" ? null : "employer_approved")} /></div></th>
                                      <th className="px-4 py-2 font-medium">اقدامات</th>
                                    </tr>
                                  </thead>
                                  <tbody>
                                    {group.statements.map((statement) => (
                                      <tr key={statement.id} className="border-t border-slate-100">
                                        <td className="px-4 py-2 text-slate-600">{statement.type}</td>
                                        <td className="px-4 py-2 text-slate-600">{statement.section}</td>
                                        <td className="px-4 py-2" dir="ltr">{statement.statement_no}</td>
                                        <td className="px-4 py-2 text-slate-600" dir="ltr">
                                          {statement.period_from ? `${statement.period_from}${statement.period_to ? " ← " + statement.period_to : ""}` : "—"}
                                        </td>
                                        <td className="px-4 py-2" dir="ltr">{formatRial(statement.amount)}</td>
                                        <td className="px-4 py-2"><FinalBadge isFinal={statement.is_final} /></td>
                                        <td className="px-4 py-2"><ApprovalMarks statement={statement} /></td>
                                        <td className="px-4 py-2">
                                          <span className="flex flex-wrap gap-0.5">
                                            <RowAction onClick={() => setFormTarget({ contractId: statement.contract_id, statement })}>ویرایش</RowAction>
                                            <RowAction tone="danger" onClick={() => setDeleteTarget(statement)}>حذف</RowAction>
                                          </span>
                                        </td>
                                      </tr>
                                    ))}
                                  </tbody>
                                </table>
                              )}
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <Pagination offset={offset} limit={PAGE_SIZE} total={total} onPage={setOffset} />
            {summary && (
              <div className="border-t border-slate-200 p-3">
                <div className="mb-2 flex flex-wrap items-baseline justify-between gap-1">
                  <h2 className="text-xs font-semibold text-slate-600">جمع هر نوع صورت‌وضعیت</h2>
                  <span className="text-[11px] text-slate-400">روی کلِ نتایج فیلترشده — نه فقط این صفحه</span>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[420px] text-right text-xs">
                    <thead className="bg-slate-50 text-slate-500">
                      <tr>
                        <th className="p-2.5">نوع</th>
                        <th className="p-2.5">تعداد</th>
                        <th className="p-2.5">جمع مبلغ</th>
                      </tr>
                    </thead>
                    <tbody>
                      {summary.by_type.map((row) => (
                        <tr key={row.type} className="border-t border-slate-100">
                          <td className="p-2.5 text-slate-600">{row.type}</td>
                          <td className="p-2.5">{row.count.toLocaleString("fa-IR")}</td>
                          <td className="p-2.5" dir="ltr">{formatRial(row.amount)}</td>
                        </tr>
                      ))}
                      <tr className="border-t-2 border-slate-200 font-semibold text-slate-700">
                        <td className="p-2.5">جمع کل</td>
                        <td className="p-2.5">{summary.total_count.toLocaleString("fa-IR")}</td>
                        <td className="p-2.5" dir="ltr">{formatRial(summary.total_amount)}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>
            )}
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


function FilterHeader({ label, active, onClick }: { label: string; filterKey: ColumnFilterKey; active: boolean; onClick: () => void }) {
  return <th className="px-3 py-2 font-medium"><FilterHeaderButton label={label} active={active} onClick={onClick} /></th>;
}

function FilterHeaderButton({ label, active, onClick }: { label: string; active: boolean; onClick: () => void }) {
  return <button type="button" title={`فیلتر ${label}`} onClick={(event) => { event.stopPropagation(); onClick(); }} className={`whitespace-nowrap rounded px-1 py-0.5 ${active ? "bg-teal-100 text-teal-800" : "hover:bg-slate-100"}`}>{label} <span aria-hidden="true">▾</span></button>;
}

function ColumnFilterEditor({ filterKey, value, onChange }: { filterKey: ColumnFilterKey; value: string; onChange: (value: string) => void }) {
  const common = "h-9 min-w-48 rounded-lg border border-slate-200 bg-white px-2.5 text-xs outline-none focus:border-teal-400";
  if (filterKey === "type") return <select className={common} value={value} onChange={(event) => onChange(event.target.value)}><option value="">همهٔ نوع‌ها</option><option value="وضعیت">وضعیت</option><option value="تعدیل">تعدیل</option><option value="مابه‌التفاوت">مابه‌التفاوت</option></select>;
  if (filterKey === "section") return <select className={common} value={value} onChange={(event) => onChange(event.target.value)}><option value="">همهٔ بخش‌ها</option>{["پسماند", "AR2", "خرید(کالا)", "اجرا", "مهندسی", "مین روبی"].map((section) => <option key={section} value={section}>{section}</option>)}</select>;
  if (["is_final", "contractor_approved", "consultant_approved", "employer_approved"].includes(filterKey)) return <select className={common} value={value} onChange={(event) => onChange(event.target.value)}><option value="">همه</option><option value="true">بله</option><option value="false">خیر</option></select>;
  return <input className={common} type={filterKey === "statement_count" ? "number" : "text"} min={filterKey === "statement_count" ? 0 : undefined} value={value} onChange={(event) => onChange(event.target.value)} placeholder={filterKey === "period" ? "بخشی از تاریخ شمسی" : filterKey === "amount" || filterKey === "statements_amount" ? "بخشی از مبلغ" : `جست‌وجو در ${FILTER_LABELS[filterKey]}`} />;
}
