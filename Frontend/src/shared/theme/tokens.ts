export type OceanThemeMode = "dark" | "light";

/** Fixed Hostpay palettes; tenant-provided colors do not override the UI system. Mirrors tokens.css. */
const DARK_COLORS = {
  base: "#0F0F10",
  frame: "#131415",
  panel: "#1A1B1D",
  panelRaised: "#222427",
  input: "#17181A",
  accent: "#2EACAA",
  accentHover: "#4CC3C1",
  accentPress: "#248A88",
  accentBorder: "rgba(46, 172, 170, 0.35)",
  accentSoft: "rgba(46, 172, 170, 0.16)",
  violet: "#8B7CF6",
  violetSoft: "rgba(139, 124, 246, 0.16)",
  violetText: "#9A94FF",
  invoice: "#5AD0CE",
  danger: "#FF5C5C",
  borderSoft: "rgba(255, 255, 255, 0.1)",
  borderSubtle: "rgba(255, 255, 255, 0.06)",
  borderFrame: "rgba(255, 255, 255, 0.1)",
  divider: "rgba(255, 255, 255, 0.07)",
  text: "#F4F5F4",
  secondary: "#B0B5B2",
  muted: "#8A918D",
  fillAlter: "rgba(255, 255, 255, 0.06)",
  /** Extra series hues for multi-series charts (after accent / violet). */
  seriesExtra: ["#4CC3C1", "#9A94FF", "#8A918D", "#248A88", "#8B7CF6"],
} as const;

const LIGHT_COLORS = {
  base: "#F4F4F1",
  frame: "#EEEEEA",
  panel: "#FFFFFF",
  panelRaised: "#EBEBE6",
  input: "#F7F7F4",
  accent: "#127776",
  accentHover: "#0F6B69",
  accentPress: "#0B5755",
  accentBorder: "rgba(20, 128, 126, 0.38)",
  accentSoft: "rgba(20, 128, 126, 0.1)",
  violet: "#6556DD",
  violetSoft: "rgba(101, 86, 221, 0.1)",
  violetText: "#5547C9",
  invoice: "#0E6866",
  danger: "#CF3535",
  borderSoft: "rgba(20, 24, 22, 0.12)",
  borderSubtle: "rgba(20, 24, 22, 0.09)",
  borderFrame: "rgba(20, 24, 22, 0.12)",
  divider: "rgba(20, 24, 22, 0.08)",
  text: "#17181A",
  secondary: "#3D4240",
  muted: "#565C58",
  fillAlter: "rgba(20, 24, 22, 0.04)",
  seriesExtra: ["#2EACAA", "#9A8DF0", "#8A908C", "#0B5755", "#4A3CB0"],
} as const;

type Palette = { readonly [K in keyof typeof DARK_COLORS]: (typeof DARK_COLORS)[K] extends readonly string[] ? readonly string[] : string };

/** Dark palette — kept as the default export for code that is not theme-aware yet. */
export const HOSTPAY_COLORS: Palette = DARK_COLORS;

export function getHostpayColors(mode: OceanThemeMode): Palette {
  return mode === "light" ? LIGHT_COLORS : DARK_COLORS;
}

/** Series colours for charts: emerald and violet lead, then quieter companions. */
export function getChartSeriesColors(mode: OceanThemeMode): string[] {
  const c = getHostpayColors(mode);
  return [c.accent, c.violet, ...c.seriesExtra];
}

export function getOrbitThemeTokens(mode: OceanThemeMode = "dark") {
  const c = getHostpayColors(mode);
  return {
    colorPrimary: c.accent,
    colorInfo: c.accent,
    colorSuccess: c.invoice,
    colorWarning: c.violet,
    colorError: c.danger,
    colorBgBase: c.base,
    colorBgContainer: c.panel,
    colorBgElevated: mode === "light" ? c.panel : c.panelRaised,
    colorTextBase: c.text,
    colorTextSecondary: c.secondary,
    colorTextTertiary: c.muted,
    colorBorder: c.borderSoft,
    colorBorderSecondary: c.borderSubtle,
    colorFillAlter: c.fillAlter,
    borderRadius: 10,
    fontFamily: "var(--font-latin), var(--font-fa), var(--font-vazirmatn), system-ui, sans-serif",
    fontSize: 14,
    controlHeight: 38,
    lineWidth: 1,
  } as const;
}

export function getOrbitColors(mode: OceanThemeMode = "dark") {
  const c = getHostpayColors(mode);
  return {
    canvasStart: c.base,
    canvasEnd: c.frame,
    primary: c.accent,
    teal: c.accent,
    gold: c.violet,
    text: c.text,
    muted: c.secondary,
    success: c.invoice,
    warning: c.violet,
    error: c.danger,
    border: c.borderSoft,
  } as const;
}

export const ORBIT_COLORS = getOrbitColors("dark");
