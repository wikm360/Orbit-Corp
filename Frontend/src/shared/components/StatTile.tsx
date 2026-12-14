import type { ReactNode } from "react";

import { cn } from "@/shared/lib/utils";

export function StatTile({
  label,
  value,
  detail,
  icon,
  className,
}: {
  label: string;
  value: ReactNode;
  detail?: ReactNode;
  icon?: ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("orbit-surface orbit-stat-tile", className)}>
      <div className="flex items-start justify-between gap-3">
        <p className="orbit-eyebrow">{label}</p>
        {icon && <span className="orbit-stat-tile__icon" aria-hidden="true">{icon}</span>}
      </div>
      <p className="orbit-stat-tile__value tabular-nums">{value}</p>
      {detail && <div className="orbit-stat-tile__detail">{detail}</div>}
    </section>
  );
}
