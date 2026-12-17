import { getChartSeriesColors, getHostpayColors, getOrbitColors, type OceanThemeMode } from "./tokens";

const VazirFont = "var(--font-fa), var(--font-vazirmatn), Vazirmatn, Tahoma, sans-serif";

/** ECharts theme for one appearance, built from the same palette as tokens.css. */
export function buildEchartsTheme(mode: OceanThemeMode) {
  const c = getHostpayColors(mode);
  const ink = getOrbitColors(mode);
  return {
    backgroundColor: "transparent",
    color: getChartSeriesColors(mode),
    textStyle: { color: ink.text, fontFamily: VazirFont },
    title: { textStyle: { color: ink.text }, subtextStyle: { color: ink.muted } },
    legend: { textStyle: { color: ink.muted } },
    categoryAxis: {
      axisLine: { lineStyle: { color: c.borderSoft } },
      axisTick: { lineStyle: { color: c.borderSoft } },
      axisLabel: { color: ink.muted },
      splitLine: { lineStyle: { color: c.borderSubtle } },
    },
    valueAxis: {
      axisLine: { lineStyle: { color: c.borderSoft } },
      axisTick: { lineStyle: { color: c.borderSoft } },
      axisLabel: { color: ink.muted },
      splitLine: { lineStyle: { color: c.divider } },
    },
    line: { lineStyle: { width: 2 }, symbolSize: 6 },
    bar: { itemStyle: { borderRadius: [4, 4, 0, 0] } },
    // Plain muted labels: ECharts' default outlined (text-border) labels smear on dark panels.
    pie: { label: { color: ink.muted, textBorderWidth: 0 }, labelLine: { lineStyle: { color: c.borderSoft } } },
    tooltip: {
      backgroundColor: c.panel,
      borderColor: mode === "light" ? c.borderSoft : c.accentBorder,
      textStyle: { color: ink.text },
    },
  };
}

export const ORBIT_DARK_ECHARTS_THEME = buildEchartsTheme("dark");
export const ORBIT_LIGHT_ECHARTS_THEME = buildEchartsTheme("light");

/** ECharts theme name for the given mode — registered by the chart wrappers. */
export function oceanEchartsThemeName(mode: OceanThemeMode = "dark"): "orbit-dark" | "orbit-light" {
  return mode === "light" ? "orbit-light" : "orbit-dark";
}

export function oceanEchartsTheme(mode: OceanThemeMode = "dark") {
  return mode === "light" ? ORBIT_LIGHT_ECHARTS_THEME : ORBIT_DARK_ECHARTS_THEME;
}
