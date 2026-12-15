"use client";

import { useTheme } from "next-themes";

import { oceanEchartsTheme, oceanEchartsThemeName } from "./echarts";

/**
 * The ECharts theme for the current ocean mode + the matching register/init
 * pair. Charts add the returned mode to their effect deps so they re-init
 * (with the right theme) when the user dives between night and day.
 */
export function useOceanEchartsTheme() {
  const { resolvedTheme } = useTheme();
  const mode = resolvedTheme === "light" ? ("light" as const) : ("dark" as const);
  return {
    mode,
    themeName: oceanEchartsThemeName(mode),
    themeDefinition: oceanEchartsTheme(mode),
  };
}
