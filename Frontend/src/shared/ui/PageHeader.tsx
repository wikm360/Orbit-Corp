import type { ReactNode } from "react";
import { cn } from "@/shared/lib/utils";

export function PageHeader({
  title,
  description,
  eyebrow,
  actions,
  className,
}: {
  title: string;
  description?: ReactNode;
  eyebrow?: string;
  actions?: ReactNode;
  className?: string;
}) {
  return (
    <header className={cn("hp-page-header", className)}>
      <div className="min-w-0">
        {eyebrow && <p className="hp-page-header__eyebrow">{eyebrow}</p>}
        <h1 className="hp-page-header__title">{title}</h1>
        {description && <p className="hp-page-header__description">{description}</p>}
      </div>
      {actions && <div className="hp-page-header__actions">{actions}</div>}
    </header>
  );
}
