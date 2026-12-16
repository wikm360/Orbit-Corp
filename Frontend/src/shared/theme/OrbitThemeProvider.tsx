"use client";

import { App as AntApp, ConfigProvider, theme } from "antd";
import faIR from "antd/locale/fa_IR";
import type { ReactNode } from "react";

import { getOrbitThemeTokens } from "./tokens";
import { useThemeMode } from "./useThemeMode";

/** AntD compatibility theme following the active Hostpay appearance (dark or light). */
export function OrbitThemeProvider({ children }: { children: ReactNode }) {
  const mode = useThemeMode();
  return (
    <ConfigProvider
      direction="rtl"
      locale={faIR}
      theme={{
        algorithm: mode === "light" ? theme.defaultAlgorithm : theme.darkAlgorithm,
        cssVar: { key: "orbit" },
        token: getOrbitThemeTokens(mode),
      }}
    >
      <AntApp>{children}</AntApp>
    </ConfigProvider>
  );
}
