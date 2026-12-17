"use client";

import { useMemo, useState } from "react";

import { cn } from "@/shared/lib/utils";

import { formatMilliard } from "../lib/format";
import { computeVariance } from "../lib/variance";
import type { ExpenseNature } from "../types";
import { DonutChart, VarianceChart, useSeriesColors, type DonutItem } from "./DashboardCharts";
import { BulletBar, BulletLegend } from "./KpiCard";
import { ShareList } from "./ShareList";
import { VariancePill } from "./VariancePill";

type Tab = "table" | "variance";
type Sort = "actual" | "deviation";

const TOP_SLICES = 6;

export function NatureSection({ natures, loanInterest, hasBudget }: { natures: ExpenseNature[]; loanInterest: ExpenseNature | undefined; hasBudget: boolean }) {
  const [tab, setTab] = useState<Tab>("table");
  const [sort, setSort] = useState<Sort>("actual");
  const colors = useSeriesColors();

  const rows = useMemo(() => {
    const enriched = natures.map((nature) => ({ nature, variance: computeVariance(nature.current, nature.budget, true) }));
    return [...enriched].sort((a, b) =>
      sort === "deviation" && hasBudget ? Math.abs(b.variance?.amount ?? 0) - Math.abs(a.variance?.amount ?? 0) : b.nature.current - a.nature.current,
    );
  }, [natures, sort, hasBudget]);

  const totals = useMemo(() => {
    const current = natures.reduce((sum, nature) => sum + nature.current, 0);
    const budget = hasBudget ? natures.reduce((sum, nature) => sum + (nature.budget ?? 0), 0) : null;
    return { current, budget, variance: computeVariance(current, budget, true) };
  }, [natures, hasBudget]);

  const composition = useMemo<DonutItem[]>(() => {
    const ranked = [...natures].filter((nature) => nature.current > 0).sort((a, b) => b.current - a.current);
    const top = ranked.slice(0, TOP_SLICES).map((nature) => ({ title: nature.title, value: nature.current }));
    const rest = ranked.slice(TOP_SLICES).reduce((sum, nature) => sum + nature.current, 0);
    return rest > 0 ? [...top, { title: "سایر ماهیت‌ها", value: rest }] : top;
  }, [natures]);

  const varianceRows = useMemo(
    () => natures.filter((nature) => nature.budget !== null).map((nature) => ({ title: nature.title, amount: nature.current - (nature.budget ?? 0), lowerIsBetter: true })),
    [natures],
  );

  return (
    <div className="bd-grid bd-grid--nature">
      <section className="bd-panel" aria-labelledby="bd-nature-title">
        <div className="bd-panel__head">
          <div>
            <h2 id="bd-nature-title" className="bd-panel__title">هزینه‌ها به تفکیک ماهیت</h2>
            <p className="bd-panel__sub">میلیارد ریال</p>
          </div>
          <div className="bd-controls">
            <div className="bd-seg" role="tablist" aria-label="نوع نمایش">
              <button type="button" role="tab" aria-selected={tab === "table"} className={cn("bd-seg__btn", tab === "table" && "is-active")} onClick={() => setTab("table")}>جدول</button>
              <button type="button" role="tab" aria-selected={tab === "variance"} disabled={!hasBudget} className={cn("bd-seg__btn", tab === "variance" && "is-active")} onClick={() => setTab("variance")}>نمودار انحراف</button>
            </div>
            {tab === "table" && hasBudget && (
              <div className="bd-seg" role="group" aria-label="مرتب‌سازی">
                <button type="button" aria-pressed={sort === "actual"} className={cn("bd-seg__btn", sort === "actual" && "is-active")} onClick={() => setSort("actual")}>بیشترین هزینه</button>
                <button type="button" aria-pressed={sort === "deviation"} className={cn("bd-seg__btn", sort === "deviation" && "is-active")} onClick={() => setSort("deviation")}>بیشترین انحراف</button>
              </div>
            )}
          </div>
        </div>

        {!natures.length ? (
          <p className="bd-empty">هزینه‌ای در این دوره ثبت نشده است.</p>
        ) : tab === "variance" && hasBudget ? (
          <>
            <VarianceChart rows={varianceRows} />
            <p className="bd-note">راست صفر: بیشتر از بودجه (قرمز) · چپ صفر: کمتر (سبز)</p>
          </>
        ) : (
          <>
          {hasBudget && <BulletLegend />}
          <div className="bd-table-wrap">
            <table className="bd-table">
              <thead>
                <tr>
                  <th scope="col">ماهیت هزینه</th>
                  <th scope="col" className="bd-num">عملکرد</th>
                  {hasBudget && <>
                    <th scope="col" className="bd-num">بودجه</th>
                    <th scope="col" className="bd-bar-col"><span className="bd-sr">عملکرد نسبت به بودجه</span></th>
                    <th scope="col" className="bd-num">انحراف</th>
                  </>}
                </tr>
              </thead>
              <tbody>
                {rows.map(({ nature, variance }) => (
                  <tr key={nature.key}>
                    <th scope="row">{nature.title}</th>
                    <td className="bd-num tabular-nums">{formatMilliard(nature.current)}</td>
                    {hasBudget && <>
                      <td className="bd-num tabular-nums bd-muted">{nature.budget === null ? "—" : formatMilliard(nature.budget)}</td>
                      <td className="bd-bar-col"><BulletBar actual={nature.current} budget={nature.budget} tone={variance?.tone ?? "none"} /></td>
                      <td className="bd-num"><VariancePill variance={variance} /></td>
                    </>}
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row">جمع</th>
                  <td className="bd-num tabular-nums">{formatMilliard(totals.current)}</td>
                  {hasBudget && <>
                    <td className="bd-num tabular-nums">{totals.budget === null ? "—" : formatMilliard(totals.budget)}</td>
                    <td className="bd-bar-col" />
                    <td className="bd-num"><VariancePill variance={totals.variance} /></td>
                  </>}
                </tr>
              </tfoot>
            </table>
          </div>
          </>
        )}

        {loanInterest && (
          <p className="bd-note">
            سود و کارمزد وام در این جدول نیست ولی در جمع هزینه‌ها هست: عملکرد {formatMilliard(loanInterest.current)}
            {loanInterest.budget !== null && <> · بودجه {formatMilliard(loanInterest.budget)}</>}
          </p>
        )}
      </section>

      <section className="bd-panel bd-sticky" aria-labelledby="bd-cost-mix-title">
        <h2 id="bd-cost-mix-title" className="bd-panel__title">ترکیب هزینه‌ها</h2>
        <p className="bd-panel__sub">سهم هر ماهیت از هزینهٔ دوره</p>
        {composition.length ? <DonutChart items={composition} centerLabel="میلیارد ریال" height={210} /> : null}
        <ShareList items={composition} colors={colors} />
      </section>
    </div>
  );
}
