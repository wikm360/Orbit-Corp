import type { ResolvedBranding } from "@/shared/lib/branding";

const DEFAULT_ORBIT_PRIMARY = "#4D8DFF";
const DEFAULT_ORBIT_GOLD = "#F2C230";

function tripletToHex(value: string | undefined, fallback: string): string {
  if (!value || !/^\d{1,3} \d{1,3} \d{1,3}$/.test(value)) return fallback;
  const channels = value.split(" ").map(Number);
  if (channels.some((channel) => channel < 0 || channel > 255)) return fallback;
  return "#" + channels.map((channel) => channel.toString(16).padStart(2, "0")).join("");
}

export function getOrbitThemeTokens(branding: ResolvedBranding) {
  const palette = branding.palette;
  return {
    colorPrimary: tripletToHex(palette?.teal?.["500"], DEFAULT_ORBIT_PRIMARY),
    colorInfo: tripletToHex(palette?.teal?.["500"], DEFAULT_ORBIT_PRIMARY),
    colorWarning: tripletToHex(palette?.accent?.["500"], DEFAULT_ORBIT_GOLD),
    colorBgBase: "#0A1030",
    colorBgContainer: "#111B3A",
    colorBgElevated: "#152247",
    colorTextBase: "#EAF1FF",
    colorBorder: "rgba(224, 235, 255, 0.12)",
    colorBorderSecondary: "rgba(224, 235, 255, 0.08)",
    colorFillAlter: "rgba(224, 235, 255, 0.045)",
    borderRadius: 9,
    fontFamily: "var(--font-vazirmatn), Vazirmatn, Tahoma, sans-serif",
    fontSize: 14,
    controlHeight: 36,
    lineWidth: 1,
  } as const;
}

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
  border: "rgba(224, 235, 255, 0.12)",
} as const;
