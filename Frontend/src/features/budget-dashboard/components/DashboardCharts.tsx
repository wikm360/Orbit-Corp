"use client";

import { useOceanEchartsTheme } from "@/shared/theme/useOceanEchartsTheme";


/** ECharts wrappers (lazy-loaded, like volume-reports ResultsChart) for the dashboard pies and bars. */

import { useEffect, useRef, useState } from "react";

export interface PieItem {
  title: string;
  value: number;
}

export function PieChart({ items, height = 220 }: { items: PieItem[]; height?: number }) {
  const hostRef = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  const { mode, themeName, themeDefinition } = useOceanEchartsTheme();

  useEffect(() => {
    let disposed = false;
    let chart: { dispose: () => void; resize: () => void; setOption: (option: unknown) => void } | null = null;
    (async () => {
      try {
        const [core, charts, components, renderers] = await Promise.all([
          import("echarts/core"),
          import("echarts/charts"),
          import("echarts/components"),
          import("echarts/renderers"),
        ]);
        if (disposed) return;
        core.use([charts.PieChart, components.TooltipComponent, components.LegendComponent, renderers.CanvasRenderer]);
        const host = hostRef.current;
        if (!host) return;
        core.registerTheme(themeName, themeDefinition);
        chart = core.init(host, themeName, { renderer: "canvas" });
        chart.setOption({
          tooltip: { trigger: "item", valueFormatter: (value: number) => `${Math.round(value / 1e9).toLocaleString("fa-IR")} میلیارد ریال` },
          legend: { bottom: 0, textStyle: { fontSize: 11 } },
          series: [
            {
              type: "pie",
              radius: ["0%", "62%"],
              center: ["50%", "44%"],
              label: { formatter: "{b}\n{d}%", fontSize: 11 },
              data: items.map((item, index) => ({
                name: item.title,
                value: item.value,
                itemStyle: { color: ["#4D8DFF", "#2BB8B4", "#F2C230", "#9B8CFF"][index % 4] },
              })),
            },
          ],
        });
      } catch {
        if (!disposed) setFailed(true);
      }
    })();
    return () => {
      disposed = true;
      chart?.dispose();
    };
  }, [items, mode, themeName, themeDefinition]);

  if (failed) return <div className="grid h-[220px] place-items-center text-xs text-slate-400">نمودار در دسترس نیست</div>
  return <div ref={hostRef} style={{ height }} className="w-full" dir="rtl" />;
}

export interface GroupedBarSeries {
  title: string;
  values: number[];
}

export function GroupedBarChart({
  categories,
  series,
  height = 320,
}: {
  categories: string[];
  series: GroupedBarSeries[];
  height?: number;
}) {
  const hostRef = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  const { mode, themeName, themeDefinition } = useOceanEchartsTheme();

  useEffect(() => {
    let disposed = false;
    let chart: { dispose: () => void; resize: () => void; setOption: (option: unknown) => void } | null = null;
    (async () => {
      try {
        const [core, charts, components, renderers] = await Promise.all([
          import("echarts/core"),
          import("echarts/charts"),
          import("echarts/components"),
          import("echarts/renderers"),
        ]);
        if (disposed) return;
        core.use([charts.BarChart, components.GridComponent, components.TooltipComponent, components.LegendComponent, renderers.CanvasRenderer]);
        const host = hostRef.current;
        if (!host) return;
        core.registerTheme(themeName, themeDefinition);
        chart = core.init(host, themeName, { renderer: "canvas" });
        chart.setOption({
          tooltip: {
            trigger: "axis",
            valueFormatter: (value: number) => `${Math.round(value / 1e9).toLocaleString("fa-IR")} میلیارد ریال`,
          },
          legend: { top: 0, textStyle: { fontSize: 11 } },
          grid: { left: 8, right: 8, bottom: 48, top: 32, containLabel: true },
          xAxis: {
            type: "category",
            data: categories,
            axisLabel: { fontSize: 10, interval: 0, rotate: 40, fontFamily: "inherit" },
          },
          yAxis: {
            type: "value",
            axisLabel: { fontSize: 10, formatter: (value: number) => `${Math.round(value / 1e9).toLocaleString("fa-IR")}` },
          },
          series: series.map((item, index) => ({
            name: item.title,
            type: "bar",
            barMaxWidth: 18,
            itemStyle: { color: index === 0 ? "#4D8DFF" : "#2BB8B4" },
            data: item.values,
          })),
        });
      } catch {
        if (!disposed) setFailed(true);
      }
    })();
    return () => {
      disposed = true;
      chart?.dispose();
    };
  }, [categories, series, mode, themeName, themeDefinition]);

  if (failed) return <div className="grid h-[320px] place-items-center text-xs text-slate-400">نمودار در دسترس نیست</div>;
  return <div ref={hostRef} style={{ height }} className="w-full" dir="rtl" />;
}
