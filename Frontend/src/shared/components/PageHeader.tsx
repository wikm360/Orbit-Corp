import type { ReactNode } from "react";

export function PageHeader({
  eyebrow,
  title,
  description,
  breadcrumb,
  actions,
}: {
  eyebrow?: ReactNode;
  title: ReactNode;
  description?: ReactNode;
  breadcrumb?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="orbit-page-header">
      <div className="min-w-0">
        {breadcrumb && <div className="orbit-page-header__breadcrumb">{breadcrumb}</div>}
        {eyebrow && <p className="orbit-eyebrow">{eyebrow}</p>}
        <h1 className="orbit-page-header__title">{title}</h1>
        {description && <p className="orbit-page-header__description">{description}</p>}
      </div>
      {actions && <div className="orbit-page-header__actions">{actions}</div>}
    </header>
  );
}
