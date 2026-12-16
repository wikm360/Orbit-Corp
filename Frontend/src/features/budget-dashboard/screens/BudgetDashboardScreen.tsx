"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useAuthStore } from "@/features/auth/hooks/useAuthStore";
import { PageHeader } from "@/shared/components/PageHeader";
import { StatTile } from "@/shared/components/StatTile";
import { ChartSkeleton } from "@/shared/components/Skeletons";
import { budgetDashboardApi } from "../api/budgetDashboardApi";
import { PieChart, GroupedBarChart } from "../components/DashboardCharts";
import { BudgetManagementPanel } from "../components/BudgetManagementPanel";
import { runSoon } from "../lib/defer";
import { FISCAL_MONTHS, formatMilliard, formatRatio, formatSharePct } from "../lib/format";
import type { BudgetDashboardResponse, FiscalYearOption } from "../types";

function variance(actual: number, budget: number | null | undefined, lowerIsBetter = false) {
  if (budget === null || budget === undefined || budget === 0) return null;
  const deviation = (actual - budget) / Math.abs(budget);
  const favorable = lowerIsBetter ? deviation <= 0 : deviation >= 0;
  const text = `${deviation > 0 ? "+" : deviation < 0 ? "−" : ""}${Math.abs(deviation * 100).toLocaleString("fa-IR", { maximumFractionDigits: 1 })}٪ نسبت به بودجه`;
  return { text, favorable };
}

function KpiCard({ title, value, comparison, hint, note, disabled }: { title: string; value: string; comparison?: ReturnType<typeof variance>; hint?: string; note?: string; disabled?: boolean }) {
  return <div title={hint}><StatTile label={title} value={disabled ? <span className="text-slate-400">—</span> : <span className="text-xl">{value}</span>} detail={<>
    {!disabled && <span className="text-[10px] text-slate-400">میلیارد ریال</span>}
    {comparison && <span className={`mt-1 block text-[11px] ${comparison.favorable ? "text-emerald-700" : "text-red-600"}`}>{comparison.text}</span>}
    {note && <span className="mt-1 block text-[10px] text-slate-400">{note}</span>}
    {disabled && hint && <span className="mt-1 block text-[11px] text-slate-400">{hint}</span>}
  </>} /></div>;
}

function MiniCompare({ title, actual, budget, lowerIsBetter = false }: { title: string; actual: number; budget: number | null | undefined; lowerIsBetter?: boolean }) {
  const max = Math.max(Math.abs(actual), Math.abs(budget ?? 0), 1);
  const bar = (value: number, color: string) => <div className="flex h-24 w-12 flex-col justify-end">
    <span className="mb-0.5 text-center text-[9px] text-slate-500">{formatMilliard(value)}</span>
    <div className={`${color} rounded-t-sm`} style={{ height: `${Math.max(4, (Math.abs(value) / max) * 76)}px` }} />
  </div>;
  const comparison = variance(actual, budget, lowerIsBetter);
  return <div className="rounded-xl border border-slate-100 bg-white px-3 py-3">
    <p className="text-[11px] text-slate-500">{title}</p>
    <div className="mt-2 flex items-end justify-center gap-4">{bar(actual, "bg-teal-600")}{budget !== null && budget !== undefined && bar(budget, "bg-stone-400")}</div>
    <div className="mt-1 flex justify-center gap-5 text-[9px] text-slate-400"><span>عملکرد</span>{budget !== null && budget !== undefined && <span>بودجه تعدیل‌شده</span>}</div>
    {comparison && <p className={`mt-1 text-center text-[11px] ${comparison.favorable ? "text-emerald-700" : "text-red-600"}`}>{comparison.text}</p>}
    {budget === null || budget === undefined ? <p className="mt-1 text-center text-[10px] text-slate-400">بودجه موجود نیست</p> : null}
  </div>;
}

function RatioRow({ label, actual, budget }: { label: string; actual: number | null; budget: number | null | undefined }) {
  return <div className="flex items-baseline justify-between gap-3 border-b border-slate-100 py-1.5 last:border-0">
    <span className="text-xs text-slate-600">{label}</span>
    <span className="text-left text-xs font-semibold text-slate-900">{formatSharePct(actual)}{budget !== null && budget !== undefined ? ` / ${formatSharePct(budget)}` : " / —"}</span>
  </div>;
}

function RatioText({ label, value }: { label: string; value: string }) {
  return <div className="flex items-baseline justify-between gap-3 border-b border-slate-100 py-1.5 last:border-0"><span className="text-xs text-slate-600">{label}</span><span className="text-sm font-semibold text-slate-900">{value}</span></div>;
}

export function BudgetDashboardScreen() {
  const currentUser = useAuthStore((state) => state.user);
  const [years, setYears] = useState<FiscalYearOption[]>([]);
  const [fiscalYear, setFiscalYear] = useState<number | null>(null);
  const [fromMonth, setFromMonth] = useState(1);
  const [toMonth, setToMonth] = useState(12);
  const [data, setData] = useState<BudgetDashboardResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [hasError, setHasError] = useState<string | null>(null);

  useEffect(() => {
    budgetDashboardApi.fiscalYears().then((items) => {
      setYears(items);
      const newest = (items.find((year) => year.is_current) ?? items[0])?.fiscal_year;
      if (newest !== undefined) setFiscalYear((current) => current ?? newest);
    }).catch(() => setHasError("دریافت فهرست سال‌های مالی ناموفق بود."));
  }, []);

  const load = useCallback(async (year: number, from: number, to: number) => {
    setIsLoading(true);
    setHasError(null);
    try { setData(await budgetDashboardApi.dashboard(year, from, to)); }
    catch { setHasError("دریافت داده‌های داشبورد ناموفق بود (دسترسی مالی یا اتصال دیتابیس را بررسی کنید)."); }
    finally { setIsLoading(false); }
  }, []);

  useEffect(() => {
    if (fiscalYear === null) return;
    return runSoon(() => { void load(fiscalYear, fromMonth, toMonth); });
  }, [fiscalYear, fromMonth, toMonth, load]);

  const actual = data?.current;
  const budget = data?.budget;
  const natures = useMemo(() => (data?.expense_natures ?? []).filter((nature) => nature.key !== "loan_interest"), [data]);
  const topNatures = useMemo(() => natures.slice(0, 24), [natures]);

  return <div className="mx-auto w-full max-w-[1400px] space-y-4 p-4 md:p-6" dir="rtl">
    <PageHeader
      title={<>داشبورد مقایسه‌ی عملکرد با بودجه‌ی سال مالی {fiscalYear !== null ? `${toFaDigits(fiscalYear)}-${toFaDigits(fiscalYear + 1)}` : ""}</>}
      description={<>دوره: <span className="font-medium text-slate-700">{data?.period_label ?? "—"}</span><span className="mx-2 text-slate-300">|</span>مبنای عملکرد: دیتابیس مالی راهکاران<span className="mx-2 text-slate-300">|</span>بودجه: {data?.budget_version ? `نسخه ${data.budget_version.version_number} مصوب` : "ثبت نشده"}</>}
      actions={<div className="flex flex-wrap items-center gap-2">
        <select aria-label="سال مالی" value={fiscalYear ?? ""} onChange={(event) => setFiscalYear(Number(event.target.value))} className="h-9 rounded-lg border border-slate-200 bg-white px-2 text-sm text-slate-700">
          {years.map((year) => <option key={year.fiscal_year} value={year.fiscal_year}>سال مالی {year.fiscal_year}{year.is_current ? " (جاری)" : year.closing_state?.startsWith("بسته") ? " (بسته)" : ""}</option>)}
        </select>
        <select aria-label="از ماه" value={fromMonth} onChange={(event) => { const next = Number(event.target.value); setFromMonth(next); if (next > toMonth) setToMonth(next); }} className="h-9 rounded-lg border border-slate-200 bg-white px-2 text-sm text-slate-700">
          {FISCAL_MONTHS.map((month, index) => <option key={month} value={index + 1}>از {month} {index < 6 ? fiscalYear : (fiscalYear ?? 0) + 1}</option>)}
        </select>
        <select aria-label="تا ماه" value={toMonth} onChange={(event) => { const next = Number(event.target.value); setToMonth(next); if (next < fromMonth) setFromMonth(next); }} className="h-9 rounded-lg border border-slate-200 bg-white px-2 text-sm text-slate-700">
          {FISCAL_MONTHS.map((month, index) => <option key={month} value={index + 1}>تا {month} {index < 6 ? fiscalYear : (fiscalYear ?? 0) + 1}</option>)}
        </select>
      </div>}
    />

    {currentUser?.budget_management_access && fiscalYear !== null && <BudgetManagementPanel fiscalYear={fiscalYear} onApproved={() => void load(fiscalYear, fromMonth, toMonth)} />}
    {hasError && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{hasError}</div>}
    {isLoading && <div className="grid gap-3 md:grid-cols-2"><ChartSkeleton /><ChartSkeleton /></div>}

    {data && actual && !isLoading && <>
      <p className={`rounded-xl border px-4 py-2 text-[11px] ${data.budget ? "border-slate-200 bg-slate-50 text-slate-700" : "border-amber-200 bg-amber-50 text-amber-800"}`}>{data.budget_note}{data.budget_version && <> · فایل: {data.budget_version.source_filename} · تصویب: {data.budget_version.approval_date}</>}</p>
      <section className="space-y-3">
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <KpiCard title="کل درآمدها" value={formatMilliard(actual.revenue_total)} comparison={variance(actual.revenue_total, budget?.revenue_total)} />
          <KpiCard title="کل هزینه‌ها" value={formatMilliard(actual.expense_total)} comparison={variance(actual.expense_total, budget?.expense_total, true)} />
          <KpiCard title="سود قبل از مالیات" value={formatMilliard(actual.profit_before_tax)} comparison={variance(actual.profit_before_tax, budget?.profit_before_tax)} hint="کل درآمدها منهای کل هزینه‌ها" />
          <KpiCard title="تحقق درآمد عملیاتی" value={data.budget_factor === null ? "—" : formatSharePct(data.budget_factor)} disabled={data.budget_factor === null} hint={data.budget_factor === null ? "برای این سال بودجه‌ی معتبر درآمد عملیاتی ثبت نشده" : `عملکرد ${formatMilliard(actual.revenue_operating)} از بودجه‌ی سالانه‌ی ${formatMilliard(data.budget_version?.annual_operating_revenue ?? 0)}`} />
        </div>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <MiniCompare title="سود عملیاتی" actual={actual.operating_profit} budget={budget?.operating_profit} />
          <MiniCompare title="درآمدهای غیرعملیاتی" actual={actual.revenue_non_operating} budget={budget?.revenue_non_operating} />
          <MiniCompare title="هزینه‌های عملیاتی" actual={actual.expense_operating} budget={budget?.expense_operating} lowerIsBetter />
          <MiniCompare title="هزینه‌های غیرعملیاتی" actual={actual.expense_non_operating} budget={budget?.expense_non_operating} lowerIsBetter />
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <div className="rounded-xl border border-slate-100 bg-white p-3"><p className="mb-1 text-center text-[11px] text-slate-500">ترکیب درآمد عملکرد</p><PieChart items={[{ title: "درآمد عملیاتی", value: actual.revenue_operating }, { title: "درآمد غیرعملیاتی", value: actual.revenue_non_operating }]} /></div>
          <div className="rounded-xl border border-slate-100 bg-white p-3"><p className="mb-1 text-center text-[11px] text-slate-500">ترکیب فروش عملکرد</p><PieChart items={data.sales_mix.filter((slice) => slice.current > 0).map((slice) => ({ title: slice.title, value: slice.current }))} /></div>
          <div className="rounded-xl border border-slate-100 bg-white p-3"><p className="mb-1 text-center text-[11px] text-slate-500">ترکیب هزینه عملکرد</p><PieChart items={[{ title: "هزینه عملیاتی", value: actual.expense_operating }, { title: "هزینه غیرعملیاتی", value: actual.expense_non_operating }]} /></div>
        </div>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <KpiCard title="هزینه حقوق و دستمزد" value={formatMilliard(actual.expense_payroll)} comparison={variance(actual.expense_payroll, budget?.expense_payroll, true)} />
          <KpiCard title="هزینه استهلاک" value={formatMilliard(actual.expense_depreciation)} comparison={variance(actual.expense_depreciation, budget?.expense_depreciation, true)} />
          <KpiCard title="هزینه پیمانکاران" value={formatMilliard(actual.expense_subcontract)} comparison={variance(actual.expense_subcontract, budget?.expense_subcontract, true)} />
          <KpiCard title="هزینه‌های مالی و بانکی" value={formatMilliard(actual.expense_financial)} comparison={variance(actual.expense_financial, budget?.expense_financial, true)} />
        </div>
      </section>

      <section className="space-y-3">
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <KpiCard title="درآمد غیرعملیاتی به کل درآمد" value={formatSharePct(data.ratios_current.non_operating_revenue_share)} comparison={data.ratios_current.non_operating_revenue_share === null ? undefined : variance(data.ratios_current.non_operating_revenue_share, data.budget_ratios?.non_operating_revenue_share)} />
          <KpiCard title="هزینه غیرعملیاتی به کل هزینه" value={formatSharePct(data.ratios_current.non_operating_expense_share)} comparison={data.ratios_current.non_operating_expense_share === null ? undefined : variance(data.ratios_current.non_operating_expense_share, data.budget_ratios?.non_operating_expense_share, true)} />
          <KpiCard title="حاشیه سود به درآمد" value={formatSharePct(data.ratios_current.profit_margin)} comparison={data.ratios_current.profit_margin === null ? undefined : variance(data.ratios_current.profit_margin, data.budget_ratios?.profit_margin)} />
          <KpiCard title="میانگین تعداد نیروی انسانی" value={data.average_headcount_current === null ? "—" : Math.round(data.average_headcount_current).toLocaleString("fa-IR")} note="بودجه‌ی میانگین ماهانه‌ی متناظر ثبت نشده" hint="میانگین ماهانه از حقوق و دستمزد" />
        </div>
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
          <div className="rounded-xl border border-slate-100 bg-white px-4 py-3">
            <p className="mb-2 text-[11px] text-slate-500">نسبت‌های حقوق و سود · عملکرد / بودجه</p>
            <RatioRow label="حقوق به درآمد عملیاتی" actual={data.ratios_current.payroll_to_operating_revenue} budget={data.budget_ratios?.payroll_to_operating_revenue} />
            <RatioRow label="حقوق و پیمانکار به درآمد عملیاتی" actual={data.ratios_current.payroll_to_operating_revenue_with_subcontract} budget={data.budget_ratios?.payroll_to_operating_revenue_with_subcontract} />
            <RatioRow label="حاشیه سود عملیاتی" actual={data.ratios_current.operating_margin} budget={data.budget_ratios?.operating_margin} />
          </div>
          <div className="rounded-xl border border-slate-100 bg-white px-4 py-3">
            <p className="mb-2 text-[11px] text-slate-500">وضعیت وصول مطالبات به پرداخت بدهی‌ها · عملکرد واقعی</p>
            <RatioText label="کل دریافتنی‌ها ÷ پرداختنی‌ها" value={formatRatio(data.ratios_current.receivables_to_payables_total)} />
            <RatioText label="دریافتنی تجاری ÷ پرداختنی‌ها" value={formatRatio(data.ratios_current.receivables_to_payables_trade)} />
            <RatioText label="موجودی نقد و بانک" value={formatMilliard(data.balances_current.bank)} />
            <p className="mt-2 text-[10px] text-slate-400">برای این مانده‌ها بودجه‌ی متناظر در فایل موجود نیست.</p>
          </div>
          <div className="rounded-xl border border-slate-100 bg-white px-4 py-3">
            <p className="mb-2 text-[11px] text-slate-500">مطالبات و بدهی‌ها تا پایان دوره · عملکرد واقعی</p>
            <RatioText label="دریافتنی تجاری (1113)" value={formatMilliard(data.balances_current.receivables_trade)} />
            <RatioText label="سایر دریافتنی‌ها (1114)" value={formatMilliard(data.balances_current.receivables_other)} />
            <RatioText label="جمع پرداختنی‌ها (2112/2113/2114)" value={formatMilliard(data.balances_current.payables)} />
            <RatioText label="دریافتنی دارای طرف‌حساب شخص/شرکت" value={formatMilliard(data.balances_current.receivables_party)} />
          </div>
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="text-sm font-bold text-slate-800">مقایسه‌ی هزینه‌ها به تفکیک ماهیت · عملکرد / بودجه‌ی تعدیل‌شده</h2>
        <div className="grid grid-cols-3 gap-2 md:grid-cols-6 lg:grid-cols-8">
          {natures.map((nature) => <div key={nature.key} className="rounded-xl border border-slate-100 bg-white px-2 py-2 text-center" title={`${nature.title}: عملکرد ${formatMilliard(nature.current)}؛ بودجه ${nature.budget === null ? "ثبت نشده" : formatMilliard(nature.budget)}`}>
            <p className="truncate text-[10px] text-slate-500">{nature.title}</p>
            <p className="mt-0.5 text-xs font-semibold text-slate-800">عملکرد {formatMilliard(nature.current)}</p>
            <p className="text-[10px] text-slate-500">بودجه {nature.budget === null ? "—" : formatMilliard(nature.budget)}</p>
            {nature.budget !== null && <p className={`text-[10px] ${(variance(nature.current, nature.budget, true)?.favorable ?? true) ? "text-emerald-700" : "text-red-600"}`}>{variance(nature.current, nature.budget, true)?.text ?? "برابر بودجه"}</p>}
          </div>)}
          {!natures.length && <p className="col-span-full py-3 text-center text-xs text-slate-400">هزینه‌ای در این دوره ثبت نشده است.</p>}
        </div>
        {topNatures.length > 0 && <div className="rounded-xl border border-slate-100 bg-white p-3"><GroupedBarChart categories={topNatures.map((nature) => nature.title)} series={[
          { title: "عملکرد", values: topNatures.map((nature) => nature.current) },
          ...(data.budget_factor !== null ? [{ title: "بودجه تعدیل‌شده", values: topNatures.map((nature) => nature.budget ?? 0) }] : []),
        ]} /></div>}
      </section>

      <footer className="pb-6 text-[10px] leading-5 text-slate-400">
        اسناد ملاک عملکرد: موقت + بررسی‌شده + قطعی (یادداشت‌ها خارج)؛ اسناد افتتاحیه/اختتامیه/بستن حساب‌ها در گردش لحاظ نشده است.
        {data.data_as_of["تاریخ جلالی آخرین سند حسابداری معتبر"] && <> آخرین سند معتبر: {data.data_as_of["تاریخ جلالی آخرین سند حسابداری معتبر"]} (ممکن است ماه‌های اخیر موقت باشند).</>}
        <Link href="/chat" className="text-teal-700 hover:underline">پرسش آزاد از داده مالی</Link>
      </footer>
    </>}
  </div>;
}

function toFaDigits(value: number): string {
  return String(value).replace(/\d/g, (digit) => "۰۱۲۳۴۵۶۷۸۹".charAt(Number(digit)));
}
