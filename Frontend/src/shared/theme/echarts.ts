import { ORBIT_COLORS } from "./tokens";

const VazirFont = "var(--font-vazirmatn), Vazirmatn, Tahoma, sans-serif";

/** The abyss at night — cyan-on-navy, matching the dark --ocean-* tokens. */
export const ORBIT_DARK_ECHARTS_THEME = {
  backgroundColor: "transparent",
  color: ["#3D8BFF", "#2BB8B4", "#F2C230", "#9B8CFF", "#FF8C85"],
  textStyle: {
    color: ORBIT_COLORS.text,
    fontFamily: VazirFont,
  },
  title: {
    textStyle: { color: ORBIT_COLORS.text },
    subtextStyle: { color: ORBIT_COLORS.muted },
  },
  legend: { textStyle: { color: ORBIT_COLORS.muted } },
  categoryAxis: {
    axisLine: { lineStyle: { color: "rgba(116, 158, 226, 0.35)" } },
    axisTick: { lineStyle: { color: "rgba(116, 158, 226, 0.35)" } },
    axisLabel: { color: ORBIT_COLORS.muted },
    splitLine: { lineStyle: { color: "rgba(116, 158, 226, 0.1)" } },
  },
  valueAxis: {
    axisLine: { lineStyle: { color: "rgba(116, 158, 226, 0.35)" } },
    axisTick: { lineStyle: { color: "rgba(116, 158, 226, 0.35)" } },
    axisLabel: { color: ORBIT_COLORS.muted },
    splitLine: { lineStyle: { color: "rgba(116, 158, 226, 0.13)" } },
  },
  line: { lineStyle: { width: 2 }, symbolSize: 6 },
  bar: { itemStyle: { borderRadius: [4, 4, 0, 0] } },
  tooltip: {
    backgroundColor: "#0D1936",
    borderColor: "rgba(116, 158, 226, 0.3)",
    textStyle: { color: ORBIT_COLORS.text },
  },
} as const;

/** The same sea at noon — navy-on-ice, matching the light --ocean-* tokens. */
export const ORBIT_LIGHT_ECHARTS_THEME = {
  backgroundColor: "transparent",
  color: ["#1F6FE8", "#0F7F7C", "#C9A70F", "#6A5CFF", "#C4455B"],
  textStyle: {
    color: "#0B2545",
    fontFamily: VazirFont,
  },
  title: {
    textStyle: { color: "#0B2545" },
    subtextStyle: { color: "#527699" },
  },
  legend: { textStyle: { color: "#527699" } },
  categoryAxis: {
    axisLine: { lineStyle: { color: "rgba(13, 63, 110, 0.35)" } },
    axisTick: { lineStyle: { color: "rgba(13, 63, 110, 0.35)" } },
    axisLabel: { color: "#527699" },
    splitLine: { lineStyle: { color: "rgba(13, 63, 110, 0.1)" } },
  },
  valueAxis: {
    axisLine: { lineStyle: { color: "rgba(13, 63, 110, 0.35)" } },
    axisTick: { lineStyle: { color: "rgba(13, 63, 110, 0.35)" } },
    axisLabel: { color: "#527699" },
    splitLine: { lineStyle: { color: "rgba(13, 63, 110, 0.13)" } },
  },
  line: { lineStyle: { width: 2 }, symbolSize: 6 },
  bar: { itemStyle: { borderRadius: [4, 4, 0, 0] } },
  tooltip: {
    backgroundColor: "#F7FBFE",
    borderColor: "rgba(13, 63, 110, 0.25)",
    textStyle: { color: "#0B2545" },
  },
} as const;

/** ECharts theme name for the given ocean mode — registered by the chart wrappers. */
export function oceanEchartsThemeName(mode: "dark" | "light"): "orbit-dark" | "orbit-light" {
  return mode === "light" ? "orbit-light" : "orbit-dark";
}

export function oceanEchartsTheme(mode: "dark" | "light") {
  return mode === "light" ? ORBIT_LIGHT_ECHARTS_THEME : ORBIT_DARK_ECHARTS_THEME;
}
