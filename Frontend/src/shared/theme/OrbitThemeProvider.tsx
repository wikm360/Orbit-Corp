"use client";

import { App as AntApp, ConfigProvider, theme } from "antd";
import { useTheme } from "next-themes";
import faIR from "antd/locale/fa_IR";
import type { ReactNode } from "react";

import type { ResolvedBranding } from "@/shared/lib/branding";

import { getOrbitThemeTokens } from "./tokens";

/**
 * AntD theme for the current Ocean mode. Must render inside the next-themes
 * ThemeProvider (see AppThemeProviders) so resolvedTheme drives the AntD
 * algorithm and token set; values mirror the --ocean-* CSS tokens.
 */
export function OrbitThemeProvider({
  branding,
  children,
}: {
  branding: ResolvedBranding;
  children: ReactNode;
}) {
  const { resolvedTheme } = useTheme();
  const isLight = resolvedTheme === "light";

  return (
    <ConfigProvider
      direction="rtl"
      locale={faIR}
      theme={{
        algorithm: isLight ? theme.defaultAlgorithm : theme.darkAlgorithm,
        cssVar: { key: "orbit" },
        token: getOrbitThemeTokens(branding, isLight ? "light" : "dark"),
      }}
    >
      <AntApp>{children}</AntApp>
    </ConfigProvider>
  );
}
