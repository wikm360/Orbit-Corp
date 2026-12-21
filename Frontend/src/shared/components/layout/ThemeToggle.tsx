"use client";

import { Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { useSyncExternalStore } from "react";

import { cn } from "@/shared/lib/utils";

const ORDER = ["light", "dark"] as const;
type Choice = (typeof ORDER)[number];

const META: Record<Choice, { label: string; Icon: typeof Sun }> = {
  dark: { label: "تم تاریک", Icon: Moon },
  light: { label: "تم روشن", Icon: Sun },
};

/** Toggles dark ↔ light. Rendered as an icon-rail item (default) or a labelled drawer row; the label shows the mode in effect. */
export function ThemeToggle({ className, variant = "rail" }: { className?: string; variant?: "rail" | "row" }) {
  const { theme, setTheme } = useTheme();
  // false on the server and during hydration, true afterwards — avoids a stored-theme mismatch.
  const mounted = useSyncExternalStore(() => () => {}, () => true, () => false);

  // Until mounted the stored choice is unknown; render the default so server and client agree.
  const current: Choice = mounted ? (theme === "dark" ? "dark" : "light") : "light";
  const next = ORDER[(ORDER.indexOf(current) + 1) % ORDER.length]!;
  const { label, Icon } = META[current];

  return (
    <button
      type="button"
      onClick={() => setTheme(next)}
      aria-label={`${label} — تغییر به ${META[next].label}`}
      title={`${label} (کلیک: ${META[next].label})`}
      className={cn(variant === "row" ? "mobile-nav__row" : "orbit-icon-rail__item", className)}
    >
      <Icon className="h-[19px] w-[19px]" />
      <span className={variant === "row" ? "mobile-nav__row-label" : undefined}>{label}</span>
    </button>
  );
}
