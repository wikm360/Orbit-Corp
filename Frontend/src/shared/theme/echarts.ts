import { ORBIT_COLORS } from "./tokens";

export const ORBIT_DARK_ECHARTS_THEME = {
  backgroundColor: "transparent",
  color: [ORBIT_COLORS.primary, ORBIT_COLORS.teal, ORBIT_COLORS.gold, "#9B8CFF", "#FF8C85"],
  textStyle: {
    color: ORBIT_COLORS.text,
    fontFamily: "var(--font-vazirmatn), Vazirmatn, Tahoma, sans-serif",
  },
  title: {
    textStyle: { color: ORBIT_COLORS.text },
    subtextStyle: { color: ORBIT_COLORS.muted },
  },
  legend: { textStyle: { color: ORBIT_COLORS.muted } },
  categoryAxis: {
    axisLine: { lineStyle: { color: "rgba(224, 235, 255, 0.18)" } },
    axisTick: { lineStyle: { color: "rgba(224, 235, 255, 0.18)" } },
    axisLabel: { color: ORBIT_COLORS.muted },
    splitLine: { lineStyle: { color: "rgba(224, 235, 255, 0.07)" } },
  },
  valueAxis: {
    axisLine: { lineStyle: { color: "rgba(224, 235, 255, 0.18)" } },
    axisTick: { lineStyle: { color: "rgba(224, 235, 255, 0.18)" } },
    axisLabel: { color: ORBIT_COLORS.muted },
    splitLine: { lineStyle: { color: "rgba(224, 235, 255, 0.09)" } },
  },
  line: { lineStyle: { width: 2 }, symbolSize: 6 },
  bar: { itemStyle: { borderRadius: [4, 4, 0, 0] } },
  tooltip: {
    backgroundColor: "#111B3A",
    borderColor: "rgba(224, 235, 255, 0.16)",
    textStyle: { color: ORBIT_COLORS.text },
  },
};
