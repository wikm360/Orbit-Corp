import Link from "next/link";
import type { ReactNode } from "react";

import { PageHeader } from "@/shared/components/PageHeader";

export function Crumbs({ items }: { items: { label: string; href?: string }[] }) {
  return (
    <nav aria-label="مسیر" className="to-crumbs">
      {items.map((item, index) => (
        <span key={`${item.label}-${index}`}>
          {index > 0 && <span aria-hidden="true"> / </span>}
          {item.href ? <Link href={item.href}>{item.label}</Link> : <span aria-current="page">{item.label}</span>}
        </span>
      ))}
    </nav>
  );
}

/** Heading of a technical-office page — theme-aware tokens only (the old heading used a fixed dark colour). */
export function PageTitle({ title, description, crumbs, actions }: { title: ReactNode; description?: ReactNode; crumbs?: { label: string; href?: string }[]; actions?: ReactNode }) {
  return <PageHeader title={title} description={description} breadcrumb={crumbs ? <Crumbs items={crumbs} /> : undefined} actions={actions} />;
}
