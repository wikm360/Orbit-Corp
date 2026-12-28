"use client";

import "../budget-dashboard.css";

import { SlidersHorizontal } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { useAuthStore } from "@/features/auth/hooks/useAuthStore";
import { Button } from "@/shared/components/ui/Button";
import { PageHeader } from "@/shared/ui";

import { budgetDashboardApi } from "../api/budgetDashboardApi";
import { BudgetManagementPanel } from "../components/BudgetManagementPanel";
import { DonutChart, PnlCompareChart, useSeriesColors, type DonutItem } from "../components/DashboardCharts";
import { BulletLegend, KpiCard } from "../components/KpiCard";
import { NatureSection } from "../components/NatureSection";
import { PnlChainTable } from "../components/PnlChainTable";
import { PeriodPicker } from "../components/PeriodPicker";
import { RatiosSection } from "../components/RatiosSection";
import { RealizationCard } from "../components/RealizationCard";
import { ShareList } from "../components/ShareList";
import { fiscalYearLabel, toFa } from "../lib/format";
import type { BudgetDashboardResponse, FiscalYearOption } from "../types";

interface LoadResult {
  key: string;
  data?: BudgetDashboardResponse;
  error?: string;
}

const LOAD_ERROR = "دریافت داده‌های داشبورد ناموفق بود (دسترسی مالی یا اتصال به دیتابیس راهکاران را بررسی کنید).";

function DashboardSkeleton() {
  return (
    <div className="bd-skeleton" aria-hidden="true">
      <div className="hp-skeleton" style={{ minHeight: 120 }} />
      <div className="bd-grid bd-grid--kpi">
        {[0, 1, 2, 3].map((item) => <div key={item} className="hp-skeleton" style={{ minHeight: 132 }} />)}
      </div>
      <div className="hp-skeleton" style={{ minHeight: 340 }} />
    </div>
  );
}

export function BudgetDashboardScreen() {
  const canManageBudget = useAuthStore((state) => state.user?.budget_management_access) === true;
  const [years, setYears] = useState<FiscalYearOption[]>([]);
  const [fiscalYear, setFiscalYear] = useState<number | null>(null);
  const [fromMonth, setFromMonth] = useState(1);
  const [toMonth, setToMonth] = useState(12);
  const [anchor, setAnchor] = useState<number | null>(null);
  const [reloadToken, setReloadToken] = useState(0);
  const [manageOpen, setManageOpen] = useState(false);
  const [result, setResult] = useState<LoadResult | null>(null);
  const [yearsError, setYearsError] = useState(false);
  const colors = useSeriesColors();

  useEffect(() => {
    budgetDashboardApi
      .fiscalYears()
      .then((items) => {
        setYears(items);
        // Default to the newest fiscal year the accounting DB knows, whatever its voucher count.
        const newest = items.length ? Math.max(...items.map((year) => year.fiscal_year)) : undefined;
        if (newest !== undefined) setFiscalYear((current) => current ?? newest);
      })
      .catch(() => setYearsError(true));
  }, []);

  const requestKey = fiscalYear === null ? null : `${fiscalYear}:${fromMonth}:${toMonth}:${reloadToken}`;

  useEffect(() => {
    if (fiscalYear === null || requestKey === null) return;
    let cancelled = false;
    budgetDashboardApi
      .dashboard(fiscalYear, fromMonth, toMonth)
      .then((data) => { if (!cancelled) setResult({ key: requestKey, data }); })
      .catch(() => { if (!cancelled) setResult({ key: requestKey, error: LOAD_ERROR }); });
    return () => { cancelled = true; };
  }, [fiscalYear, fromMonth, toMonth, requestKey]);

  const data = result?.data ?? null;
  const isLoading = requestKey !== null && result?.key !== requestKey;
  const errorText = yearsError ? "دریافت فهرست سال‌های مالی ناموفق بود." : result?.key === requestKey ? result?.error : undefined;

  const pickMonth = (month: number) => {
    if (anchor === null) {
      setAnchor(month);
      setFromMonth(month);
      setToMonth(month);
    } else {
      setFromMonth(Math.min(anchor, month));
      setToMonth(Math.max(anchor, month));
      setAnchor(null);
    }
  };
  const pickPreset = (from: number, to: number) => {
    setAnchor(null);
    setFromMonth(from);
    setToMonth(to);
  };

  const hasBudget = data !== null && data.budget !== null && data.budget_factor !== null;
  const natures = useMemo(() => (data?.expense_natures ?? []).filter((nature) => nature.key !== "loan_interest"), [data]);
  const loanInterest = useMemo(() => data?.expense_natures.find((nature) => nature.key === "loan_interest"), [data]);

  const compareRows = useMemo(() => {
    if (!data) return [];
    const { current, budget } = data;
    return [
      { title: "درآمد عملیاتی", actual: current.revenue_operating, budget: budget?.revenue_operating ?? null },
      { title: "هزینهٔ عملیاتی", actual: current.expense_operating, budget: budget?.expense_operating ?? null },
      { title: "سود ناخالص", actual: current.gross_profit, budget: budget?.gross_profit ?? null },
      { title: "هزینهٔ اداری", actual: current.expense_admin, budget: budget?.expense_admin ?? null },
      { title: "سود عملیاتی", actual: current.operating_profit, budget: budget?.operating_profit ?? null },
      { title: "سود قبل از مالیات", actual: current.profit_before_tax, budget: budget?.profit_before_tax ?? null },
    ];
  }, [data]);

  const revenueMix = useMemo<DonutItem[]>(() => (data?.sales_mix ?? []).map((slice) => ({ title: slice.title, value: slice.current })), [data]);

  const actual = data?.current;
  const budget = data?.budget;

  return (
    <main className="bd-page" dir="rtl" aria-busy={isLoading}>
      <PageHeader
        eyebrow={fiscalYear !== null ? `سال مالی ${fiscalYearLabel(fiscalYear)}` : undefined}
        title="عملکرد در برابر بودجه"
        description={<>
          {data ? data.period_label.replace(/\d+/g, (digits) => toFa(digits)) : "\u00a0"}
        </>}
        actions={<>
          <select
            aria-label="سال مالی"
            className="bd-select"
            value={fiscalYear ?? ""}
            onChange={(event) => { setFiscalYear(Number(event.target.value)); setAnchor(null); }}
          >
            {years.map((year) => <option key={year.fiscal_year} value={year.fiscal_year}>سال مالی {toFa(year.fiscal_year)}{year.is_current ? " (جاری)" : year.closing_state?.startsWith("بسته") ? " (بسته)" : ""}</option>)}
          </select>
          {canManageBudget && (
            <Button variant="secondary" aria-expanded={manageOpen} aria-controls="bd-manage" icon={<SlidersHorizontal size={15} aria-hidden="true" />} onClick={() => setManageOpen((open) => !open)}>
              مدیریت بودجه
            </Button>
          )}
        </>}
      />

      {canManageBudget && manageOpen && fiscalYear !== null && (
        <div id="bd-manage"><BudgetManagementPanel fiscalYear={fiscalYear} fromMonth={fromMonth} toMonth={toMonth} onChanged={() => setReloadToken((token) => token + 1)} /></div>
      )}

      {fiscalYear !== null && <PeriodPicker fiscalYear={fiscalYear} from={fromMonth} to={toMonth} pickingEnd={anchor !== null} onPick={pickMonth} onPreset={pickPreset} />}

      {errorText && <div role="alert" className="hp-inline-alert">{errorText}</div>}
      {!data && !errorText && <DashboardSkeleton />}

      {data && actual && (
        <div className={isLoading ? "bd-content bd-content--stale" : "bd-content"}>
          <RealizationCard data={data} />

          <section className="bd-section" aria-labelledby="bd-kpi-title">
            <h2 id="bd-kpi-title" className="bd-section-title">نتیجهٔ دوره <span>میلیارد ریال</span></h2>
            {hasBudget && <BulletLegend />}
            <div className="bd-grid bd-grid--kpi5">
              <KpiCard featured label="درآمد عملیاتی" actual={actual.revenue_operating} budget={budget?.revenue_operating} hint="کد ۴۱۱۰؛ بودجه: برنامهٔ ماهانهٔ ماه‌های انتخاب‌شده" />
              <KpiCard featured label="هزینهٔ عملیاتی" actual={actual.expense_operating} budget={budget?.expense_operating} lowerIsBetter hint="جمع کدهای ۱۱۱۷، ۵۱۱۲، ۶۱۱۳ و ۶۱۱۲" />
              <KpiCard featured label="سود عملیاتی ناخالص" actual={actual.gross_profit} budget={budget?.gross_profit} hint="درآمد عملیاتی منهای هزینهٔ عملیاتی" />
              <KpiCard featured label="سود عملیاتی" actual={actual.operating_profit} budget={budget?.operating_profit} hint="سود ناخالص منهای هزینهٔ اداری (۶۲۱۳) به‌علاوهٔ سایر درآمد عملیاتی (۴۱۱۳) منهای سایر هزینهٔ عملیاتی (۵۱۱۰)" />
              <KpiCard featured label="سود قبل از مالیات" actual={actual.profit_before_tax} budget={budget?.profit_before_tax} hint="سود عملیاتی منهای هزینهٔ مالی (۶۲۱۱) به‌علاوهٔ درآمد غیرعملیاتی (۴۱۱۴)" />
            </div>
          </section>

          <PnlChainTable data={data} />

          <div className="bd-grid bd-grid--charts">
            <section className="bd-panel" aria-labelledby="bd-pnl-title">
              <h2 id="bd-pnl-title" className="bd-panel__title">اقلام اصلی</h2>
              <p className="bd-panel__sub">میلیارد ریال</p>
              <PnlCompareChart rows={compareRows} hasBudget={hasBudget} />
            </section>
            <section className="bd-panel" aria-labelledby="bd-rev-title">
              <h2 id="bd-rev-title" className="bd-panel__title">ترکیب درآمد</h2>
              <p className="bd-panel__sub">سهم هر منبع از درآمد دوره</p>
              <DonutChart items={revenueMix} centerLabel="میلیارد ریال" height={210} />
              <ShareList items={revenueMix} colors={colors} />
            </section>
          </div>

          <section className="bd-section" aria-labelledby="bd-key-title">
            <h2 id="bd-key-title" className="bd-section-title">اقلام کلیدی هزینه <span>میلیارد ریال</span></h2>
            <div className="bd-grid bd-grid--kpi">
              <KpiCard compact label="حقوق و دستمزد" actual={actual.expense_payroll} budget={budget?.expense_payroll} lowerIsBetter />
              <KpiCard compact label="پیمانکاران" actual={actual.expense_subcontract} budget={budget?.expense_subcontract} lowerIsBetter />
              <KpiCard compact label="استهلاک" actual={actual.expense_depreciation} budget={budget?.expense_depreciation} lowerIsBetter />
              <KpiCard compact label="هزینه‌های مالی (۶۲۱۱)" actual={actual.expense_financial} budget={budget?.expense_financial} lowerIsBetter />
            </div>
          </section>

          <NatureSection natures={natures} loanInterest={loanInterest} hasBudget={hasBudget} />
          <RatiosSection data={data} />

          <footer className="bd-footer">
            منبع عملکرد: دیتابیس مالی راهکاران (اسناد موقت، بررسی‌شده و قطعی؛ بدون افتتاحیه، اختتامیه و بستن حساب‌ها).
            {data.data_as_of["تاریخ جلالی آخرین سند حسابداری معتبر"] && <> آخرین سند: <b dir="ltr">{toFa(data.data_as_of["تاریخ جلالی آخرین سند حسابداری معتبر"])}</b>.</>}
            {" "}<Link href="/chat">پرسش آزاد از داده مالی</Link>
          </footer>
        </div>
      )}
    </main>
  );
}
