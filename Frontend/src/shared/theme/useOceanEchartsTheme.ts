"use client";

import { oceanEchartsTheme, oceanEchartsThemeName } from "./echarts";
import { useThemeMode } from "./useThemeMode";

/**
 * Hostpay ECharts theme + registration name for the active appearance. Chart wrappers list `mode` /
 * `themeName` in their effect deps, so charts re-initialise when the user switches theme.
 */
export function useOceanEchartsTheme() {
  const mode = useThemeMode();
  return {
    mode,
    themeName: oceanEchartsThemeName(mode),
    themeDefinition: oceanEchartsTheme(mode),
  };
}
