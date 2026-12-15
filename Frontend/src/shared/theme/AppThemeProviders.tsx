"use client";

import { ThemeProvider as NextThemesProvider } from "next-themes";
import type { ReactNode } from "react";

import type { ResolvedBranding } from "@/shared/lib/branding";

import { OrbitThemeProvider } from "./OrbitThemeProvider";

/**
 * Ocean theme stack: next-themes owns the `dark`/`light` class on <html> and
 * persists the choice; OrbitThemeProvider feeds the resolved mode into AntD.
 * Dark (the abyss at night) is the default — light is the same sea at noon.
 */
export function AppThemeProviders({
  branding,
  children,
}: {
  branding: ResolvedBranding;
  children: ReactNode;
}) {
  return (
    <NextThemesProvider
      attribute="class"
      defaultTheme="dark"
      enableSystem={false}
      disableTransitionOnChange
    >
      <OrbitThemeProvider branding={branding}>{children}</OrbitThemeProvider>
    </NextThemesProvider>
  );
}
