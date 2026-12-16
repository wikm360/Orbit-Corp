"use client";

import { useTheme } from "next-themes";

import type { OceanThemeMode } from "./tokens";

/**
 * The appearance actually in effect. Before next-themes resolves it (SSR / first paint) this is "light",
 * the product default, so server and first client render agree.
 */
export function useThemeMode(): OceanThemeMode {
  const { resolvedTheme } = useTheme();
  return resolvedTheme === "dark" ? "dark" : "light";
}
