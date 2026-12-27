"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { EmptyState } from "@/shared/components/EmptyState";
import { StatusPill } from "@/shared/ui/StatusPill";

import { useDataLabStatus } from "../hooks/useDataLabStatus";
import type { Tone } from "../lib/labels";
import type { LabStatus } from "../types";

/** Every lab page renders inside this: it waits for the access probe and hands the result to the page. */
export function LabGate({ children }: { children: (status: LabStatus) => ReactNode }) {
  const status = useDataLabStatus();
  if (status === null) return <p className="lab-loading">در حال بارگذاری…</p>;
  if (status === false) {
    return <EmptyState title="آزمایشگاه آنالیز داده در دسترس نیست" description="این بخش روی سرور فعال نیست یا دسترسی آن به حساب شما داده نشده است." />;
  }
  return <>{children(status)}</>;
}

export function Pill({ value }: { value: { label: string; tone: Tone } | undefined }) {
  if (!value) return <span className="lab-muted">—</span>;
  return <StatusPill tone={value.tone}>{value.label}</StatusPill>;
}

export function Crumbs({ items }: { items: { label: string; href?: string }[] }) {
  return (
    <nav aria-label="مسیر" className="lab-crumbs">
      {items.map((item, index) => (
        <span key={`${item.label}-${index}`}>
          {index > 0 && <span aria-hidden="true"> / </span>}
          {item.href ? <Link href={item.href}>{item.label}</Link> : <span aria-current="page">{item.label}</span>}
        </span>
      ))}
    </nav>
  );
}

export function ErrorNote({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="hp-inline-alert" role="alert">
      {message}
      {onRetry && <button type="button" className="lab-retry" onClick={onRetry}>تلاش دوباره</button>}
    </div>
  );
}

/** Share of a sheet or file the reader accounted for: bar plus the number. */
export function CoverageBar({ value }: { value: number | null }) {
  if (value === null) return <span className="lab-muted">—</span>;
  return (
    <span className="lab-bar" title="سهم خانه‌های خوانده‌شده یا آگاهانه کنارگذاشته‌شده">
      <span className="lab-bar__track"><span className="lab-bar__fill" style={{ width: `${value}%` }} /></span>
      <span className="lab-bar__value">{value.toLocaleString("fa-IR")}٪</span>
    </span>
  );
}
