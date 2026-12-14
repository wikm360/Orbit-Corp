"use client";

import { App as AntApp, ConfigProvider, theme } from "antd";
import faIR from "antd/locale/fa_IR";
import type { ReactNode } from "react";

import type { ResolvedBranding } from "@/shared/lib/branding";

import { getOrbitThemeTokens } from "./tokens";

export function OrbitThemeProvider({
  branding,
  children,
}: {
  branding: ResolvedBranding;
  children: ReactNode;
}) {
  return (
    <ConfigProvider
      direction="rtl"
      locale={faIR}
      theme={{
        algorithm: theme.darkAlgorithm,
        cssVar: { key: "orbit" },
        token: getOrbitThemeTokens(branding),
      }}
    >
      <AntApp>{children}</AntApp>
    </ConfigProvider>
  );
}
