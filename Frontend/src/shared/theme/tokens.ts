import type { ResolvedBranding } from "@/shared/lib/branding";

const DEFAULT_ORBIT_PRIMARY = "#4D8DFF";
const DEFAULT_ORBIT_GOLD = "#F2C230";

export type OceanThemeMode = "dark" | "light";

function tripletToHex(value: string | undefined, fallback: string): string {
  if (!value || !/^\d{1,3} \d{1,3} \d{1,3}$/.test(value)) return fallback;
  const channels = value.split(" ").map(Number);
  if (channels.some((channel) => channel < 0 || channel > 255)) return fallback;
  return "#" + channels.map((channel) => channel.toString(16).padStart(2, "0")).join("");
}

/**
 * AntD ConfigProvider tokens for the two Ocean themes. "dark" is the abyss at
 * night; "light" is the same sea at noon (see the --ocean-* tokens in
 * globals.css — these values must stay visually aligned with them).
 */
export function getOrbitThemeTokens(branding: ResolvedBranding, mode: OceanThemeMode = "dark") {
  const palette = branding.palette;
  const primary = tripletToHex(palette?.teal?.["500"], DEFAULT_ORBIT_PRIMARY);
  if (mode === "light") {
    return {
      colorPrimary: primary,
      colorInfo: primary,
      colorWarning: tripletToHex(palette?.accent?.["500"], DEFAULT_ORBIT_GOLD),
      colorBgBase: "#E9F2FA",
      colorBgContainer: "#F7FBFE",
      colorBgElevated: "#FFFFFF",
      colorTextBase: "#0B2545",
      colorBorder: "rgba(13, 63, 110, 0.22)",
      colorBorderSecondary: "rgba(13, 63, 110, 0.13)",
      colorFillAlter: "rgba(13, 63, 110, 0.05)",
      borderRadius: 10,
      fontFamily: "var(--font-vazirmatn), Vazirmatn, Tahoma, sans-serif",
      fontSize: 14,
      controlHeight: 36,
      lineWidth: 1,
    } as const;
  }
  return {
    colorPrimary: primary,
    colorInfo: primary,
    colorWarning: tripletToHex(palette?.accent?.["500"], DEFAULT_ORBIT_GOLD),
    colorBgBase: "#061027",
    colorBgContainer: "#0D1936",
    colorBgElevated: "#152247",
    colorTextBase: "#EAF1FF",
    colorBorder: "rgba(116, 158, 226, 0.26)",
    colorBorderSecondary: "rgba(116, 158, 226, 0.13)",
    colorFillAlter: "rgba(116, 158, 226, 0.05)",
    borderRadius: 10,
    fontFamily: "var(--font-vazirmatn), Vazirmatn, Tahoma, sans-serif",
    fontSize: 14,
    controlHeight: 36,
    lineWidth: 1,
  } as const;
}

/** Palette shared with charts and canvas fallbacks. */
export const ORBIT_COLORS = {
  canvasStart: "#0A1030",
  canvasEnd: "#101C46",
  primary: DEFAULT_ORBIT_PRIMARY,
  teal: "#2BB8B4",
  gold: DEFAULT_ORBIT_GOLD,
  text: "#EAF1FF",
  muted: "#A8B6D8",
  success: "#35C69A",
  warning: "#F2C230",
  error: "#FF667A",
  border: "rgba(224,235,255,0.12)",
} as const;
