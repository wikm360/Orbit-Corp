"use client";

import { ThemeProvider as NextThemesProvider } from "next-themes";
import type { ReactNode } from "react";

import { OrbitThemeProvider } from "./OrbitThemeProvider";

/**
 * Light is the default appearance; users can switch to dark (ThemeToggle).
 * next-themes writes the `light` / `dark` class on <html> before hydration, so there is no flash.
 */
export function AppThemeProviders({ children }: { children: ReactNode }) {
  return (
    <NextThemesProvider
      attribute="class"
      defaultTheme="light"
      themes={["light", "dark"]}
      enableSystem={false}
      storageKey="orbit-theme"
      disableTransitionOnChange
    >
      <OrbitThemeProvider>{children}</OrbitThemeProvider>
    </NextThemesProvider>
  );
}
