"use client";

import { useMemo } from "react";

import { getHostpayColors } from "@/shared/theme/tokens";
import { useThemeMode } from "@/shared/theme/useThemeMode";

import { EChart } from "@/features/budget-dashboard/components/EChart";
import { FISCAL_MONTHS, formatMilliard, formatMilliardShort } from "@/features/budget-dashboard/lib/format";
import type { ProjectMonth } from "../types";

/** Running gross profit (revenue − cost) month by month, from the first given month. Pure: no outer mutation. */
const cumulativeProfit = (months: ProjectMonth[]): number[] =>
  months.reduce<number[]>((acc, month) => [...acc, (acc[acc.length - 1] ?? 0) + month.revenue - month.cost], []);

type TooltipParam = { axisValueLabel?: string; marker?: string; seriesName?: string; value?: number | { value: number } | null };

const paramValue = (param: TooltipParam): number | null => {
  const { value } = param;
  if (value === null || value === undefined) return null;
  return typeof value === "number" ? value : value.value;
};

function tooltip(params: TooltipParam | TooltipParam[]): string {
  const list = Array.isArray(params) ? params : [params];
  const rows = list
    .filter((item) => paramValue(item) !== null)
    .map((item) => `<div style="display:flex;justify-content:space-between;gap:16px;direction:rtl"><span>${item.marker ?? ""}${item.seriesName ?? ""}</span><b>${formatMilliard(paramValue(item))}</b></div>`)
    .join("");
  return `<div style="direction:rtl"><div style="margin-bottom:4px;font-weight:600">${list[0]?.axisValueLabel ?? ""}</div>${rows}<div style="margin-top:4px;opacity:.7">میلیارد ریال</div></div>`;
}

/**
 * Revenue and cost per fiscal month (bars) with the cumulative gross profit since the start of the fiscal year
 * (line). Months outside the selected range are dimmed. Revenue is booked in lumps (statements), so the
 * cumulative line is the honest trend; single months are not meant to be read as margins.
 */
export function ProjectMonthlyChart({ months, from, to }: { months: ProjectMonth[]; from: number; to: number }) {
  const mode = useThemeMode();
  const option = useMemo(() => {
    const c = getHostpayColors(mode);
    const cumulative = cumulativeProfit(months);
    const dim = (month: ProjectMonth) => (month.fiscal_month >= from && month.fiscal_month <= to ? 1 : 0.28);
    return {
      animationDuration: 500,
      tooltip: { trigger: "axis", axisPointer: { type: "shadow", shadowStyle: { color: c.fillAlter } }, formatter: tooltip },
      legend: { top: 0, right: 0, icon: "roundRect", itemWidth: 10, itemHeight: 10, textStyle: { color: c.secondary, fontSize: 12 } },
      grid: { left: 8, right: 8, top: 36, bottom: 4, containLabel: true },
      xAxis: { type: "category", data: months.map((month) => FISCAL_MONTHS[month.fiscal_month - 1]), axisTick: { show: false }, axisLabel: { color: c.secondary, fontSize: 10, interval: 0, rotate: 40 } },
      yAxis: { type: "value", axisLabel: { color: c.muted, fontSize: 11, formatter: (value: number) => formatMilliardShort(value) } },
      series: [
        { name: "درآمد", type: "bar", barMaxWidth: 16, itemStyle: { color: c.accent, borderRadius: [4, 4, 0, 0] }, data: months.map((month) => ({ value: month.revenue, itemStyle: { opacity: dim(month) } })) },
        { name: "هزینه", type: "bar", barMaxWidth: 16, itemStyle: { color: c.violet, borderRadius: [4, 4, 0, 0] }, data: months.map((month) => ({ value: month.cost, itemStyle: { opacity: dim(month) } })) },
        { name: "سود ناخالص تجمعی", type: "line", symbol: "circle", symbolSize: 6, lineStyle: { width: 2, color: c.text }, itemStyle: { color: c.text }, data: cumulative },
      ],
    };
  }, [months, from, to, mode]);
  const summary = `درآمد و هزینهٔ ماهانه: ${months.map((month) => `${FISCAL_MONTHS[month.fiscal_month - 1]} درآمد ${formatMilliard(month.revenue)} هزینه ${formatMilliard(month.cost)}`).join("، ")} میلیارد ریال`;
  return <EChart option={option} height={300} summary={summary} />;
}

/** Tiny cumulative-gross-profit line for a table row (no axes; sign shown by colour and by the zero line). */
export function Sparkline({ months, label }: { months: ProjectMonth[]; label: string }) {
  if (months.length < 2) return <span className="bd-muted">—</span>;
  const points = cumulativeProfit(months);
  const min = Math.min(0, ...points);
  const max = Math.max(0, ...points);
  const span = max - min || 1;
  const width = 84;
  const height = 26;
  const x = (index: number) => 2 + (index * (width - 4)) / (points.length - 1);
  const y = (value: number) => 2 + ((max - value) * (height - 4)) / span;
  const last = points[points.length - 1] ?? 0;
  return (
    <svg className={last >= 0 ? "pd-spark pd-spark--pos" : "pd-spark pd-spark--neg"} width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
      <line className="pd-spark__zero" x1="0" x2={width} y1={y(0)} y2={y(0)} />
      <polyline fill="none" strokeWidth="1.75" strokeLinejoin="round" strokeLinecap="round" points={points.map((value, index) => `${x(index)},${y(value)}`).join(" ")} />
    </svg>
  );
}
