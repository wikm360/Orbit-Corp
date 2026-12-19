"use client";

import { useEffect, useRef, useState } from "react";
import type { EChartsCoreOption, EChartsType } from "echarts/core";

import { useOceanEchartsTheme } from "@/shared/theme/useOceanEchartsTheme";

let echartsPromise: Promise<typeof import("echarts/core")> | null = null;

/** Loads ECharts once (lazy, client only) and registers only the pieces this dashboard uses. */
function loadEcharts() {
  echartsPromise ??= Promise.all([
    import("echarts/core"),
    import("echarts/charts"),
    import("echarts/components"),
    import("echarts/renderers"),
  ]).then(([core, charts, components, renderers]) => {
    core.use([
      charts.BarChart,
      charts.LineChart,
      charts.PieChart,
      components.GridComponent,
      components.TooltipComponent,
      components.TitleComponent,
      components.LegendComponent,
      components.MarkLineComponent,
      renderers.CanvasRenderer,
    ]);
    return core;
  });
  return echartsPromise;
}

/**
 * Themed, responsive ECharts host. Re-initialises when the appearance changes, follows its container's size
 * and applies `option` whenever it changes (callers should memoise it). `summary` is the accessible text
 * alternative: the exact figures live in the tables next to each chart.
 */
export function EChart({ option, height, summary }: { option: EChartsCoreOption; height: number; summary: string }) {
  const hostRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<EChartsType | null>(null);
  const optionRef = useRef(option);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const { themeName, themeDefinition } = useOceanEchartsTheme();

  useEffect(() => {
    optionRef.current = option;
  }, [option]);

  useEffect(() => {
    let disposed = false;
    let observer: ResizeObserver | null = null;
    loadEcharts()
      .then((core) => {
        const host = hostRef.current;
        if (disposed || !host) return;
        core.registerTheme(themeName, themeDefinition);
        const chart = core.init(host, themeName, { renderer: "canvas" });
        chartRef.current = chart;
        observer = new ResizeObserver(() => chart.resize());
        observer.observe(host);
        setReady(true);
      })
      .catch(() => {
        if (!disposed) setFailed(true);
      });
    return () => {
      disposed = true;
      observer?.disconnect();
      chartRef.current?.dispose();
      chartRef.current = null;
      setReady(false);
    };
  }, [themeName, themeDefinition]);

  useEffect(() => {
    const chart = chartRef.current;
    const host = hostRef.current;
    if (!ready || !chart || !host) return;
    // Canvas cannot resolve CSS variables in `font`, so hand ECharts the computed family of the page.
    chart.setOption({ textStyle: { fontFamily: getComputedStyle(host).fontFamily }, ...option }, true);
  }, [ready, option]);

  if (failed) return <div className="bd-chart-fallback" style={{ height }}>نمودار در دسترس نیست؛ جدول مقادیر را ببینید.</div>;
  return <div ref={hostRef} role="img" aria-label={summary} style={{ height }} className="bd-chart" dir="ltr" />;
}
