import type { ReactNode } from "react";
import { cn } from "@/shared/lib/utils";

export function StatCard({
  label,
  value,
  detail,
  icon,
  tone = "mint",
}: {
  label: string;
  value: ReactNode;
  detail?: ReactNode;
  icon?: ReactNode;
  tone?: "mint" | "violet" | "neutral";
}) {
  return (
    <article className={cn("hp-stat-card", `hp-stat-card--${tone}`)}>
      <div className="hp-stat-card__heading">
        <p className="hp-stat-card__label">{label}</p>
        {icon && <span className="hp-stat-card__icon" aria-hidden="true">{icon}</span>}
      </div>
      <p className="hp-stat-card__value">{value}</p>
      {detail && <p className="hp-stat-card__detail">{detail}</p>}
    </article>
  );
}
