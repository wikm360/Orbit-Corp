"use client";

import { useMemo } from "react";

import { getChartSeriesColors, getHostpayColors } from "@/shared/theme/tokens";
import { useThemeMode } from "@/shared/theme/useThemeMode";

import { formatMilliard, formatMilliardShort } from "../lib/format";
import { EChart } from "./EChart";

/** Series colour list shared by the donut and its HTML legend, so both always agree. */
export function useSeriesColors(): string[] {
  const mode = useThemeMode();
  return useMemo(() => getChartSeriesColors(mode), [mode]);
}

interface CompareRow {
  title: string;
  actual: number;
  budget: number | null;
}

type TooltipParam = { axisValueLabel?: string; marker?: string; seriesName?: string; value?: number | null; name?: string };

function tooltipRows(params: TooltipParam | TooltipParam[]): string {
  const list = Array.isArray(params) ? params : [params];
  const title = list[0]?.axisValueLabel ?? list[0]?.name ?? "";
  const rows = list
    .filter((item) => item.value !== null && item.value !== undefined)
    .map((item) => `<div style="display:flex;justify-content:space-between;gap:16px;direction:rtl"><span>${item.marker ?? ""}${item.seriesName ?? ""}</span><b>${formatMilliard(item.value as number)}</b></div>`)
    .join("");
  return `<div style="direction:rtl"><div style="margin-bottom:4px;font-weight:600">${title}</div>${rows}<div style="margin-top:4px;opacity:.7">میلیارد ریال</div></div>`;
}

/** Actual vs. adjusted budget for the headline P&L lines (vertical grouped bars with value labels). */
export function PnlCompareChart({ rows, hasBudget }: { rows: CompareRow[]; hasBudget: boolean }) {
  const mode = useThemeMode();
  const option = useMemo(() => {
    const c = getHostpayColors(mode);
    const label = { show: true, position: "top" as const, fontSize: 11, color: c.secondary, formatter: (p: { value: number }) => formatMilliardShort(p.value) };
    return {
      animationDuration: 500,
      tooltip: { trigger: "axis", axisPointer: { type: "shadow", shadowStyle: { color: c.fillAlter } }, formatter: tooltipRows },
      legend: { show: hasBudget, top: 0, right: 0, icon: "roundRect", itemWidth: 10, itemHeight: 10, textStyle: { color: c.secondary, fontSize: 12 } },
      grid: { left: 8, right: 8, top: hasBudget ? 36 : 20, bottom: 4, containLabel: true },
      xAxis: { type: "category", data: rows.map((row) => row.title), axisTick: { show: false }, axisLabel: { color: c.secondary, fontSize: 12, interval: 0 } },
      yAxis: { type: "value", axisLabel: { color: c.muted, fontSize: 11, formatter: (v: number) => formatMilliardShort(v) } },
      series: [
        { name: "عملکرد", type: "bar", barMaxWidth: 34, barGap: "12%", itemStyle: { color: c.accent, borderRadius: [5, 5, 0, 0] }, label, data: rows.map((row) => row.actual) },
        ...(hasBudget
          ? [{ name: "بودجه", type: "bar", barMaxWidth: 34, itemStyle: { color: c.muted, opacity: 0.5, borderRadius: [5, 5, 0, 0] }, label, data: rows.map((row) => row.budget) }]
          : []),
      ],
    };
  }, [rows, hasBudget, mode]);
  const summary = `مقایسهٔ عملکرد و بودجه: ${rows.map((row) => `${row.title} ${formatMilliard(row.actual)}`).join("، ")} میلیارد ریال`;
  return <EChart option={option} height={320} summary={summary} />;
}

export interface DonutItem {
  title: string;
  value: number;
}

/** Donut with the total in its centre; slice names live in an HTML legend (no overlapping labels). */
export function DonutChart({ items, centerLabel, height = 200 }: { items: DonutItem[]; centerLabel: string; height?: number }) {
  const mode = useThemeMode();
  const colors = useSeriesColors();
  const total = items.reduce((sum, item) => sum + Math.max(item.value, 0), 0);
  const option = useMemo(() => {
    const c = getHostpayColors(mode);
    return {
      animationDuration: 500,
      color: colors,
      tooltip: {
        trigger: "item",
        formatter: (p: { marker: string; name: string; value: number; percent: number }) =>
          `<div style="direction:rtl">${p.marker}${p.name}<br/><b>${formatMilliard(p.value)}</b> میلیارد ریال · ${new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 1 }).format(p.percent)}٪</div>`,
      },
      title: {
        text: formatMilliardShort(total),
        subtext: centerLabel,
        left: "center",
        top: "center",
        itemGap: 2,
        textStyle: { color: c.text, fontSize: 20, fontWeight: 650 },
        subtextStyle: { color: c.muted, fontSize: 11 },
      },
      series: [
        {
          type: "pie",
          radius: ["62%", "86%"],
          avoidLabelOverlap: true,
          label: { show: false },
          labelLine: { show: false },
          itemStyle: { borderColor: c.panel, borderWidth: 3, borderRadius: 4 },
          emphasis: { scale: true, scaleSize: 4 },
          data: items.filter((item) => item.value > 0).map((item) => ({ name: item.title, value: item.value })),
        },
      ],
    };
  }, [items, centerLabel, colors, mode, total]);
  const summary = `${centerLabel}: ${items.map((item) => `${item.title} ${formatMilliard(item.value)}`).join("، ")} میلیارد ریال`;
  return <EChart option={option} height={height} summary={summary} />;
}

export interface VarianceRow {
  title: string;
  /** actual − budget, Rial. */
  amount: number;
  /** true when exceeding the budget is unfavourable (costs). */
  lowerIsBetter: boolean;
}

/** Diverging bars of actual − budget per item: red = unfavourable, green = favourable. */
export function VarianceChart({ rows }: { rows: VarianceRow[] }) {
  const mode = useThemeMode();
  const option = useMemo(() => {
    const c = getHostpayColors(mode);
    const sorted = [...rows].sort((a, b) => b.amount - a.amount);
    return {
      animationDuration: 500,
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow", shadowStyle: { color: c.fillAlter } },
        formatter: (params: TooltipParam[]) => {
          const p = params[0];
          if (!p) return "";
          const value = p.value as number;
          return `<div style="direction:rtl"><b>${p.axisValueLabel}</b><br/>${value > 0 ? "بیشتر از بودجه" : "کمتر از بودجه"}: <b>${formatMilliard(Math.abs(value))}</b> میلیارد ریال</div>`;
        },
      },
      grid: { left: 8, right: 8, top: 8, bottom: 8, containLabel: true },
      xAxis: { type: "value", axisLabel: { color: c.muted, fontSize: 11, formatter: (v: number) => formatMilliardShort(v) } },
      yAxis: {
        type: "category",
        inverse: true,
        position: "right",
        data: sorted.map((row) => row.title),
        axisLine: { onZero: false },
        axisTick: { show: false },
        axisLabel: { color: c.secondary, fontSize: 12 },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 16,
          label: { show: true, position: "outside", fontSize: 11, color: c.secondary, formatter: (p: { value: number }) => formatMilliardShort(p.value) },
          data: sorted.map((row) => ({
            value: row.amount,
            itemStyle: { color: row.amount > 0 === row.lowerIsBetter ? c.danger : c.accent, borderRadius: row.amount >= 0 ? [0, 4, 4, 0] : [4, 0, 0, 4] },
          })),
          markLine: { silent: true, symbol: "none", label: { show: false }, lineStyle: { color: c.borderSoft, type: "solid" }, data: [{ xAxis: 0 }] },
        },
      ],
    };
  }, [rows, mode]);
  const summary = `انحراف از بودجه به تفکیک ماهیت: ${rows.map((row) => `${row.title} ${formatMilliard(row.amount)}`).join("، ")} میلیارد ریال`;
  return <EChart option={option} height={Math.max(260, rows.length * 28 + 24)} summary={summary} />;
}
