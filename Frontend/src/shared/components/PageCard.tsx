import type { ReactNode } from "react";

import { cn } from "@/shared/lib/utils";

export function PageCard({
  title,
  description,
  actions,
  children,
  className,
  bodyClassName,
}: {
  title?: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
}) {
  return (
    <section className={cn("orbit-surface orbit-page-card", className)}>
      {(title || description || actions) && (
        <header className="orbit-page-card__header">
          <div className="min-w-0">
            {title && <h2 className="orbit-page-card__title">{title}</h2>}
            {description && <p className="orbit-page-card__description">{description}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={cn("orbit-page-card__body", bodyClassName)}>{children}</div>
    </section>
  );
}
