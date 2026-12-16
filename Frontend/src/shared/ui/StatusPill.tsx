import type { ReactNode } from "react";
import { cn } from "@/shared/lib/utils";

export function StatusPill({
  children,
  tone = "neutral",
  className,
}: {
  children: ReactNode;
  tone?: "neutral" | "mint" | "violet" | "danger";
  className?: string;
}) {
  return <span className={cn("hp-status-pill", `hp-status-pill--${tone}`, className)}>{children}</span>;
}
