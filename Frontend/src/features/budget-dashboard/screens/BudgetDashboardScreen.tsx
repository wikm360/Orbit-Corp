"use client";

/** داشبورد مدیریت مقایسه بودجه — بازسازی داشبورد Power BI مالی (PDF اسکن‌شده) روی داده‌ی راهکاران.
 *  همه‌ی مقادیر ریال است و به میلیارد ریال نمایش داده می‌شود؛ مقایسه‌ی فعلی «سال قبلِ مشابه» است
 *  و مقایسه با بودجه (برنامه عملکرد) در فاز بعد با خواندن فایل بودجه فعال می‌شود. */

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { budgetDashboardApi } from "../api/budgetDashboardApi";
import { runSoon } from "../lib/defer";
import { PieChart, GroupedBarChart } from "../components/DashboardCharts";
import { FISCAL_MONTHS, formatChangePct, formatMilliard, formatRatio, formatSharePct } from "../lib/format";
import type { BudgetDashboardResponse, FiscalYearOption } from "../types";

function KpiCard({
  title,
  value,
  change,
  hint,
  disabled,
}: {
  title: string;
  value: string;
  change?: string | null;
  hint?: string;
  disabled?: boolean;
}) {
  return (
    <div className="rounded-xl border border-slate-100 bg-white px-4 py-3" title={hint}>
      <p className="text-[11px] text-slate-500">{title}</p>
      {disabled ? (
        <p className="mt-1 text-lg font-semibold text-slate-300">—</p>
      ) : (
        <p className="mt-1 flex items-baseline gap-2 text-xl font-semibold text-slate-900">
          {value}
          <span className="text-[10px] font-normal text-slate-400">میلیارد ریال</span>
        </p>
      )}
      {change && (
        <p className={`mt-1 text-[11px] ${change.startsWith("−") || change.startsWith("-") ? "text-red-600" : "text-emerald-700"}`}>
          تغییر نسبت به سال قبل: {change}
        </p>
      )}
      {disabled && hint && <p className="mt-1 text-[11px] text-slate-400">{hint}</p>}
    </div>
  );
}

/** Mini comparison of two amounts as CSS bars (current vs prior-year same months). */
function MiniCompare({ title, current, previous }: { title: string; current: number; previous: number }) {
  const max = Math.max(Math.abs(current), Math.abs(previous), 1);
  const change = formatChangePct(current, previous);
  const bar = (value: number, color: string) => (
    <div className="flex h-24 w-10 flex-col justify-end">
      <span className="mb-0.5 text-center text-[9px] text-slate-500">{formatMilliard(value)}</span>
      <div className={`${color} rounded-t-sm`} style={{ height: `${Math.max(4, (Math.abs(value) / max) * 76)}px` }} />
    </div>
  );
  return (
    <div className="rounded-xl border border-slate-100 bg-white px-3 py-3">
      <p className="text-[11px] text-slate-500">{title}</p>
      <div className="mt-2 flex items-end justify-center gap-4">
        {bar(current, "bg-teal-600")}
        {bar(previous, "bg-stone-400")}
      </div>
      <div className="mt-1 flex justify-center gap-5 text-[9px] text-slate-400">
        <span>جاری</span>
        <span>سال قبل</span>
      </div>
      {change && (
        <p className={`mt-1 text-center text-[11px] ${change.startsWith("−") || change.startsWith("-") ? "text-red-600" : "text-emerald-700"}`}>{change}</p>
      )}
    </div>
  );
}

function RatioRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-slate-100 py-1.5 last:border-0">
      <span className="text-xs text-slate-600">{label}</span>
      <span className="text-sm font-semibold text-slate-900">{value}</span>
    </div>
  );
}

function BalanceBar({ title, current, previous }: { title: string; current: number; previous: number }) {
  const max = Math.max(Math.abs(current), Math.abs(previous), 1);
  const row = (label: string, value: number, color: string) => (
    <div className="flex items-center gap-2">
      <span className="w-14 shrink-0 text-[10px] text-slate-500">{label}</span>
      <div className="h-3.5 flex-1 overflow-hidden rounded-full bg-slate-100">
        <div className={`${color} h-full rounded-full`} style={{ width: `${Math.max(2, (Math.abs(value) / max) * 100)}%` }} />
      </div>
      <span className="w-24 shrink-0 text-left text-[11px] font-medium text-slate-700">{formatMilliard(value)}</span>
    </div>
  );
  return (
    <div className="rounded-xl border border-slate-100 bg-white px-4 py-3">
      <p className="mb-2 text-[11px] text-slate-500">{title}</p>
      <div className="space-y-2">
        {row("جاری", current, "bg-teal-600")}
        {row("سال قبل", previous, "bg-stone-400")}
      </div>
    </div>
  );
}

export function BudgetDashboardScreen() {
  const [years, setYears] = useState<FiscalYearOption[]>([]);
  const [fiscalYear, setFiscalYear] = useState<number | null>(null);
  const [toMonth, setToMonth] = useState(12);
  const [data, setData] = useState<BudgetDashboardResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [hasError, setHasError] = useState<string | null>(null);

  useEffect(() => {
    budgetDashboardApi
      .fiscalYears()
      .then((items) => {
        setYears(items);
        const newest = (items.find((year) => year.is_current) ?? items[0])?.fiscal_year;
        if (newest !== undefined) setFiscalYear((current) => current ?? newest);
      })
      .catch(() => setHasError("دریافت فهرست سال‌های مالی ناموفق بود."));
  }, []);

  const load = useCallback(async (year: number, month: number) => {
    setIsLoading(true);
    setHasError(null);
    try {
      setData(await budgetDashboardApi.dashboard(year, month));
    } catch {
      setHasError("دریافت داده‌های داشبورد ناموفق بود (دسترسی مالی یا اتصال دیتابیس را بررسی کنید).");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (fiscalYear === null) return;
    return runSoon(() => {
      void load(fiscalYear, toMonth);
    });
  }, [fiscalYear, toMonth, load]);

  const current = data?.current;
  const previous = data?.previous;
  const natures = useMemo(() => data?.expense_natures ?? [], [data]);
  const natureChange = (nature: { current: number; previous: number }) => formatChangePct(nature.current, nature.previous);

  const topNatures = useMemo(() => natures.slice(0, 24), [natures]);

  return (
    <div className="mx-auto w-full max-w-[1400px] space-y-4 p-4 md:p-6" dir="rtl">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-slate-900">داشبورد مدیریت مقایسه بودجه — عملکرد در سال مالی {data ? toFaDigits(data.fiscal_year) : ""}-{data ? toFaDigits(data.fiscal_year + 1) : ""}</h1>
          <p className="mt-1 text-xs text-slate-500">
            دوره: <span className="font-medium text-slate-700">{data?.period_label ?? "—"}</span>
            <span className="mx-2 text-slate-300">|</span>
            مقایسه با: {data?.comparison_label ?? "—"}
            <span className="mx-2 text-slate-300">|</span>
            منبع: دیتابیس مالی راهکاران
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            aria-label="سال مالی"
            value={fiscalYear ?? ""}
            onChange={(event) => setFiscalYear(Number(event.target.value))}
            className="h-9 rounded-lg border border-slate-200 bg-white px-2 text-sm text-slate-700"
          >
            {years.map((year) => (
              <option key={year.fiscal_year} value={year.fiscal_year}>
                سال مالی {year.fiscal_year}
                {year.is_current ? " (جاری)" : year.closing_state?.startsWith("بسته") ? " (بسته)" : ""}
              </option>
            ))}
          </select>
          <select
            aria-label="تا ماه"
            value={toMonth}
            onChange={(event) => setToMonth(Number(event.target.value))}
            className="h-9 rounded-lg border border-slate-200 bg-white px-2 text-sm text-slate-700"
          >
            {FISCAL_MONTHS.map((month, index) => {
              // Fiscal month k belongs to the labeled year for k<=6 (مهر..اسفند) and to year+1 after.
              const year = index < 6 ? fiscalYear : fiscalYear !== null ? fiscalYear + 1 : null;
              return (
                <option key={month} value={index + 1}>
                  تا {month}
                  {year ? ` ${year}` : ""}
                </option>
              );
            })}
          </select>
        </div>
      </header>

      {hasError && <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{hasError}</div>}
      {isLoading && <div className="animate-pulse rounded-xl border border-slate-100 bg-white p-16 text-center text-sm text-slate-400">در حال دریافت داده از دیتابیس مالی…</div>}

      {data && current && previous && !isLoading && (
        <>
          <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2 text-[11px] text-amber-800">{data.budget_note}</p>

          {/* ---------- بخش ۱: خلاصه سود و زیان ---------- */}
          <section className="space-y-3">
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <KpiCard title="کل درآمدها" value={formatMilliard(current.revenue_total)} change={formatChangePct(current.revenue_total, previous.revenue_total)} />
              <KpiCard title="کل هزینه‌ها" value={formatMilliard(current.expense_total)} change={formatChangePct(current.expense_total, previous.expense_total)} />
              <KpiCard
                title="سود قبل از مالیات"
                value={formatMilliard(current.profit_before_tax)}
                change={formatChangePct(current.profit_before_tax, previous.profit_before_tax)}
                hint="کل درآمدها منهای کل هزینه‌ها"
              />
              <KpiCard title="درصد تحقق نسبت به بودجه" value="—" disabled hint="در انتظار فایل بودجه (فاز بعد)" />
            </div>

            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <MiniCompare title="درآمدهای عملیاتی" current={current.revenue_operating} previous={previous.revenue_operating} />
              <MiniCompare title="سود عملیاتی" current={current.operating_profit} previous={previous.operating_profit} />
              <MiniCompare title="درآمدهای غیرعملیاتی" current={current.revenue_non_operating} previous={previous.revenue_non_operating} />
              <MiniCompare title="سود قبل از کسر مالیات" current={current.profit_before_tax} previous={previous.profit_before_tax} />
            </div>

            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              <div className="rounded-xl border border-slate-100 bg-white p-3">
                <p className="mb-1 text-center text-[11px] text-slate-500">ترکیب درآمدها</p>
                <PieChart
                  items={[
                    { title: "درآمد عملیاتی", value: current.revenue_operating },
                    { title: "درآمد غیرعملیاتی", value: current.revenue_non_operating },
                  ]}
                />
              </div>
              <div className="rounded-xl border border-slate-100 bg-white p-3">
                <p className="mb-1 text-center text-[11px] text-slate-500">ترکیب فروش</p>
                <PieChart items={data.sales_mix.filter((slice) => slice.current > 0).map((slice) => ({ title: slice.title, value: slice.current }))} />
              </div>
              <div className="rounded-xl border border-slate-100 bg-white p-3">
                <p className="mb-1 text-center text-[11px] text-slate-500">ترکیب هزینه‌ها</p>
                <PieChart
                  items={[
                    { title: "هزینه عملیاتی", value: current.expense_operating },
                    { title: "هزینه غیرعملیاتی", value: current.expense_non_operating },
                  ]}
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <KpiCard title="هزینه حقوق و دستمزد" value={formatMilliard(current.expense_payroll)} change={formatChangePct(current.expense_payroll, previous.expense_payroll)} />
              <KpiCard title="هزینه استهلاک" value={formatMilliard(current.expense_depreciation)} change={formatChangePct(current.expense_depreciation, previous.expense_depreciation)} />
              <KpiCard title="هزینه پیمانکاران" value={formatMilliard(current.expense_subcontract)} change={formatChangePct(current.expense_subcontract, previous.expense_subcontract)} />
              <KpiCard title="هزینه‌های مالی و بانکی" value={formatMilliard(current.expense_financial)} change={formatChangePct(current.expense_financial, previous.expense_financial)} />
            </div>
          </section>

          {/* ---------- بخش ۲: وضعیت خالص و نسبت‌های مدیریتی ---------- */}
          <section className="space-y-3">
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <KpiCard title="نسبت درآمد غیرعملیاتی به کل درآمد" value={formatSharePct(data.ratios_current.non_operating_revenue_share)} hint="سهم درآمدهای غیرعملیاتی از کل" />
              <KpiCard title="نسبت هزینه غیرعملیاتی به کل هزینه" value={formatSharePct(data.ratios_current.non_operating_expense_share)} />
              <KpiCard
                title="نسبت حاشیه سود به درآمد"
                value={formatSharePct(data.ratios_current.profit_margin)}
                hint="سود قبل از مالیات تقسیم بر کل درآمدها"
              />
              <KpiCard title="میانگین تعداد نیروی انسانی" value={data.average_headcount_current === null ? "—" : Math.round(data.average_headcount_current).toLocaleString("fa-IR")} hint="میانگین ماهانه از حقوق و دستمزد" />
            </div>

            <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
              <div className="rounded-xl border border-slate-100 bg-white px-4 py-3">
                <p className="mb-2 text-[11px] text-slate-500">نسبت‌های حقوق و سود</p>
                <RatioRow label="درصد حقوق به درآمد عملیاتی" value={formatSharePct(data.ratios_current.payroll_to_operating_revenue)} />
                <RatioRow label="درصد حقوق به درآمد عملیاتی - با پیمانکاران" value={formatSharePct(data.ratios_current.payroll_to_operating_revenue_with_subcontract)} />
                <RatioRow label="درصد حقوق به درآمد عملیاتی - بدون پیمانکاران" value={formatSharePct(data.ratios_current.payroll_to_operating_revenue_without_subcontract)} />
                <RatioRow label="نسبت حاشیه سود عملیاتی به درآمد عملیاتی" value={formatSharePct(data.ratios_current.operating_margin)} />
              </div>
              <div className="rounded-xl border border-slate-100 bg-white px-4 py-3">
                <p className="mb-2 text-[11px] text-slate-500">وضعیت وصول مطالبات به پرداخت بدهی‌ها</p>
                <RatioRow label="کل (دریافتنی‌ها ÷ پرداختنی‌ها)" value={formatRatio(data.ratios_current.receivables_to_payables_total)} />
                <RatioRow label="مطالبات تجاری ÷ پرداختنی‌ها" value={formatRatio(data.ratios_current.receivables_to_payables_trade)} />
                <BalanceBar title="موجودی نقد و بانک" current={data.balances_current.bank} previous={data.balances_previous.bank} />
              </div>
              <div className="rounded-xl border border-slate-100 bg-white px-4 py-3">
                <p className="mb-2 text-[11px] text-slate-500">مطالبات و بدهی‌ها تا پایان دوره</p>
                <RatioRow label="دریافتنی تجاری (1113)" value={formatMilliard(data.balances_current.receivables_trade)} />
                <RatioRow label="سایر دریافتنی‌ها (1114)" value={formatMilliard(data.balances_current.receivables_other)} />
                <RatioRow label="جمع پرداختنی‌ها (2112/2113/2114)" value={formatMilliard(data.balances_current.payables)} />
                <RatioRow label="دریافتنی دارای طرف‌حساب شخص/شرکت" value={formatMilliard(data.balances_current.receivables_party)} />
              </div>
            </div>
          </section>

          {/* ---------- بخش ۳: مقایسه هزینه‌ها به تفکیک ماهیت ---------- */}
          <section className="space-y-3">
            <h2 className="text-sm font-bold text-slate-800">مقایسه هزینه‌ها به تفکیک ماهیت (مبنای برنامه عملکرد — فاز بعد)</h2>
            <div className="grid grid-cols-3 gap-2 md:grid-cols-6 lg:grid-cols-8">
              {natures.map((nature) => (
                <div key={nature.key} className="rounded-xl border border-slate-100 bg-white px-2 py-2 text-center" title={`${nature.title}: ${formatMilliard(nature.current)} میلیارد ریال`}>
                  <p className="truncate text-[10px] text-slate-500">{nature.title}</p>
                  <p className="mt-0.5 text-xs font-semibold text-slate-800">{formatMilliard(nature.current)}</p>
                  {natureChange(nature) && (
                    <p className={`text-[10px] ${(natureChange(nature) ?? "").startsWith("−") || (natureChange(nature) ?? "").startsWith("-") ? "text-red-600" : "text-emerald-700"}`}>{natureChange(nature)}</p>
                  )}
                </div>
              ))}
              {!natures.length && <p className="col-span-full py-3 text-center text-xs text-slate-400">هزینه‌ای در این دوره ثبت نشده است.</p>}
            </div>
            {topNatures.length > 0 && (
              <div className="rounded-xl border border-slate-100 bg-white p-3">
                <GroupedBarChart
                  categories={topNatures.map((nature) => nature.title)}
                  series={[
                    { title: "دوره جاری", values: topNatures.map((nature) => nature.current) },
                    { title: "سال قبل مشابه", values: topNatures.map((nature) => nature.previous) },
                  ]}
                />
              </div>
            )}
          </section>

          <footer className="pb-6 text-[10px] leading-5 text-slate-400">
            اسناد ملاک گزارش: موقت + بررسی‌شده + قطعی (یادداشت‌ها خارج)؛ اسناد افتتاحیه/اختتامیه/بستن حساب‌ها در گردش لحاظ نشده است.
            {data.data_as_of["تاریخ جلالی آخرین سند حسابداری معتبر"] && (
              <> آخرین سند معتبر: {data.data_as_of["تاریخ جلالی آخرین سند حسابداری معتبر"]} (ممکن است ماه‌های اخیر موقت باشند).</>
            )}
            <Link href="/chat" className="text-teal-700 hover:underline">پرسش آزاد از داده مالی</Link>
          </footer>
        </>
      )}
    </div>
  );
}

function toFaDigits(value: number): string {
  return String(value).replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹".charAt(Number(d)));
}
