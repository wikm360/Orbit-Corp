import type { ReactNode } from "react";

export function EmptyState({
  title,
  description,
  action,
  icon,
}: {
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  icon?: ReactNode;
}) {
  return (
    <div className="orbit-empty-state">
      {icon && <div className="orbit-empty-state__icon" aria-hidden="true">{icon}</div>}
      <h2 className="orbit-empty-state__title">{title}</h2>
      {description && <p className="orbit-empty-state__description">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
