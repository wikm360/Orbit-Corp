"use client";

import "@/features/budget-dashboard/budget-dashboard.css";
import "../project-dashboard.css";

import { useEffect, useRef, useState } from "react";

import { budgetDashboardApi } from "@/features/budget-dashboard/api/budgetDashboardApi";
import { PeriodPicker } from "@/features/budget-dashboard/components/PeriodPicker";
import { fiscalYearLabel, formatMilliard, formatCount, toFa } from "@/features/budget-dashboard/lib/format";
import type { FiscalYearOption } from "@/features/budget-dashboard/types";
import { cn } from "@/shared/lib/utils";
import { PageHeader } from "@/shared/ui";

import { projectDashboardApi } from "../api/projectDashboardApi";
import { ProjectDetailPanel } from "../components/ProjectDetail";
import { ProjectDocuments } from "../components/ProjectDocuments";
import { ProjectList, formatMargin, signClass } from "../components/ProjectList";
import type { ProjectDetail, ProjectOverview } from "../types";

interface Loaded<T> {
  key: string;
  data?: T;
  error?: string;
}

const OVERVIEW_ERROR = "دریافت داده‌های پروژه‌ها ناموفق بود (دسترسی مالی یا اتصال به دیتابیس راهکاران را بررسی کنید).";
const DETAIL_ERROR = "دریافت جزئیات این پروژه ناموفق بود.";

function Skeleton() {
  return (
    <div className="bd-skeleton" aria-hidden="true">
      <div className="bd-grid bd-grid--kpi">
        {[0, 1, 2, 3].map((item) => <div key={item} className="hp-skeleton" style={{ minHeight: 112 }} />)}
      </div>
      <div className="hp-skeleton" style={{ minHeight: 420 }} />
    </div>
  );
}

function Kpi({ label, value, sub, tone, hint }: { label: string; value: string; sub?: string; tone?: string; hint?: string }) {
  return (
    <article className="bd-kpi bd-kpi--featured" title={hint}>
      <p className="bd-kpi__label">{label}</p>
      <p className={cn("bd-kpi__value tabular-nums", tone)}>{value}</p>
      {sub && <p className="bd-kpi__budget">{sub}</p>}
    </article>
  );
}

export function ProjectDashboardScreen() {
  const [years, setYears] = useState<FiscalYearOption[]>([]);
  const [fiscalYear, setFiscalYear] = useState<number | null>(null);
  const [fromMonth, setFromMonth] = useState(1);
  const [toMonth, setToMonth] = useState(12);
  const [anchor, setAnchor] = useState<number | null>(null);
  const [yearsError, setYearsError] = useState(false);
  const [overviewResult, setOverviewResult] = useState<Loaded<ProjectOverview> | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [detailResult, setDetailResult] = useState<Loaded<ProjectDetail> | null>(null);
  const layoutRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    budgetDashboardApi
      .fiscalYears()
      .then((items) => {
        setYears(items);
        const newest = items.length ? Math.max(...items.map((year) => year.fiscal_year)) : undefined;
        const current = items.find((year) => year.is_current)?.fiscal_year ?? newest;
        if (current !== undefined) setFiscalYear((value) => value ?? current);
      })
      .catch(() => setYearsError(true));
  }, []);

  const overviewKey = fiscalYear === null ? null : `${fiscalYear}:${fromMonth}:${toMonth}`;
  useEffect(() => {
    if (fiscalYear === null || overviewKey === null) return;
    let cancelled = false;
    projectDashboardApi
      .overview(fiscalYear, fromMonth, toMonth)
      .then((data) => { if (!cancelled) setOverviewResult({ key: overviewKey, data }); })
      .catch(() => { if (!cancelled) setOverviewResult({ key: overviewKey, error: OVERVIEW_ERROR }); });
    return () => { cancelled = true; };
  }, [fiscalYear, fromMonth, toMonth, overviewKey]);

  const detailKey = fiscalYear === null || selected === null ? null : `${selected}:${fiscalYear}:${fromMonth}:${toMonth}`;
  useEffect(() => {
    if (fiscalYear === null || selected === null || detailKey === null) return;
    let cancelled = false;
    projectDashboardApi
      .detail(selected, fiscalYear, fromMonth, toMonth)
      .then((data) => { if (!cancelled) setDetailResult({ key: detailKey, data }); })
      .catch(() => { if (!cancelled) setDetailResult({ key: detailKey, error: DETAIL_ERROR }); });
    return () => { cancelled = true; };
  }, [fiscalYear, fromMonth, toMonth, selected, detailKey]);

  const overview = overviewResult?.data ?? null;
  const isLoading = overviewKey !== null && overviewResult?.key !== overviewKey;
  const errorText = yearsError ? "دریافت فهرست سال‌های مالی ناموفق بود." : overviewResult?.key === overviewKey ? overviewResult?.error : undefined;

  // Keep showing the last loaded detail of the SAME project while a new period loads; never show another project's.
  const detail = detailResult?.data && detailResult.data.code === selected ? detailResult.data : null;
  const detailLoading = selected !== null && detailResult?.key !== detailKey;
  const detailError = detailResult?.key === detailKey ? detailResult?.error : undefined;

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
  const selectProject = (code: string) => {
    setSelected(code);
    // The documents table takes the list's place; on narrow screens make sure the top of it is in view.
    if (typeof window !== "undefined" && window.matchMedia("(max-width: 1100px)").matches) {
      window.setTimeout(() => layoutRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
    }
  };

  const totals = overview?.totals;

  return (
    <main className="bd-page" dir="rtl" aria-busy={isLoading}>
      <PageHeader
        eyebrow={fiscalYear !== null ? `سال مالی ${fiscalYearLabel(fiscalYear)}` : undefined}
        title="درآمد و هزینهٔ پروژه‌ها"
        description={overview ? overview.period_label.replace(/\d+/g, (digits) => toFa(digits)) : "\u00a0"}
        actions={
          <select aria-label="سال مالی" className="bd-select" value={fiscalYear ?? ""} onChange={(event) => { setFiscalYear(Number(event.target.value)); setAnchor(null); }}>
            {years.map((year) => <option key={year.fiscal_year} value={year.fiscal_year}>سال مالی {toFa(year.fiscal_year)}{year.is_current ? " (جاری)" : year.closing_state?.startsWith("بسته") ? " (بسته)" : ""}</option>)}
          </select>
        }
      />

      {fiscalYear !== null && <PeriodPicker fiscalYear={fiscalYear} from={fromMonth} to={toMonth} pickingEnd={anchor !== null} onPick={pickMonth} onPreset={pickPreset} />}

      {errorText && <div role="alert" className="hp-inline-alert">{errorText}</div>}
      {!overview && !errorText && <Skeleton />}

      {overview && totals && (
        <div className={isLoading ? "bd-content bd-content--stale" : "bd-content"}>
          <section aria-labelledby="pd-kpi-title">
            <h2 id="pd-kpi-title" className="bd-section-title">جمع شرکت در این بازه <span>میلیارد ریال</span></h2>
            <div className="bd-grid bd-grid--kpi">
              <Kpi label="درآمد عملیاتی" value={formatMilliard(totals.revenue)} hint="کد ۴۱۱۰؛ برابر داشبورد بودجه" />
              <Kpi label="هزینهٔ عملیاتی" value={formatMilliard(totals.cost)} hint="جمع کدهای ۱۱۱۷، ۵۱۱۱، ۵۱۱۲، ۶۱۱۳ و ۶۱۱۲؛ برابر داشبورد بودجه" />
              <Kpi label="سود ناخالص" value={formatMilliard(totals.gross_profit)} tone={signClass(totals.gross_profit)} sub={`حاشیه سود ${formatMargin(totals.margin)}`} />
              <Kpi label="پروژه‌های فعال" value={formatCount(totals.project_count)} sub={`${formatCount(totals.profitable_count)} سودده · ${formatCount(totals.loss_count)} زیان‌ده`} hint="پروژه‌ای که در بازه درآمد یا هزینه‌ی عملیاتی دارد" />
            </div>
          </section>

          <div className="pd-layout" ref={layoutRef}>
            {selected === null || fiscalYear === null ? (
              <ProjectList overview={overview} selected={selected} onSelect={selectProject} />
            ) : (
              <ProjectDocuments
                key={selected}
                code={selected}
                name={detail?.name ?? overview.projects.find((project) => project.code === selected)?.name ?? `پروژه ${selected}`}
                fiscalYear={fiscalYear}
                from={fromMonth}
                to={toMonth}
                reference={detail?.period ?? null}
                onBack={() => { setSelected(null); setDetailResult(null); }}
              />
            )}
            <div className="pd-aside">
              {selected === null && (
                <section className="bd-panel pd-placeholder" aria-label="جزئیات پروژه">
                  <h2 className="bd-panel__title">جزئیات پروژه</h2>
                  <p className="bd-empty">یک پروژه را از فهرست انتخاب کنید تا روند ماهانه، ترکیب هزینه و سابقهٔ چندسالهٔ آن در این کادر، و جدول اسناد درآمد و هزینهٔ آن (جدیدترین بالاتر) به‌جای فهرست پروژه‌ها نمایش داده شود.</p>
                </section>
              )}
              {selected !== null && detailError && <div role="alert" className="hp-inline-alert">{detailError}</div>}
              {selected !== null && !detail && !detailError && <div className="hp-skeleton" style={{ minHeight: 480 }} aria-hidden="true" />}
              {selected !== null && detail && <ProjectDetailPanel detail={detail} stale={detailLoading} />}
            </div>
          </div>

          <footer className="bd-footer">
            {Object.entries(overview.data_as_of).map(([label, value]) => <span key={label}>{label}: <b>{value}</b>{" · "}</span>)}
            منبع: دیتابیس حسابداری راهکاران (فقط‌خواندنی).
          </footer>
        </div>
      )}
    </main>
  );
}
