"use client";

/** Small shared pieces of the three technical-office pages (cards, badges, dialog shells, inputs). */

import { ReactNode } from "react";
import Link from "next/link";

import { cn } from "@/shared/lib/utils";

import { CONTRACT_STATUS_LABEL, toFa, WORKFLOW_LABEL } from "../lib/format";

export function SummaryCard({ title, value, hint, tone }: { title: string; value: string; hint?: string; tone?: "default" | "green" | "red" | "amber" }) {
  return (
    <div className="rounded-xl border border-slate-100 bg-white px-4 py-3">
      <p className="text-[11px] text-slate-500">{title}</p>
      <p
        className={cn(
          "mt-1 text-lg font-semibold",
          tone === "green" && "text-emerald-700",
          tone === "red" && "text-red-600",
          tone === "amber" && "text-amber-600",
          (!tone || tone === "default") && "text-slate-900"
        )}
      >
        {value}
      </p>
      {hint && <p className="mt-0.5 text-[10px] text-slate-400">{hint}</p>}
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const label = CONTRACT_STATUS_LABEL[status] ?? status;
  const tone =
    status === "active"
      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
      : status === "closed"
        ? "bg-slate-100 text-slate-600 border-slate-200"
        : "bg-red-50 text-red-700 border-red-200";
  return <span className={cn("inline-block rounded-full border px-2 py-0.5 text-[11px] font-medium", tone)}>{label}</span>;
}

export function WorkflowBadge({ status }: { status: string }) {
  const final = status === "final";
  return (
    <span
      className={cn(
        "inline-block rounded-full border px-2 py-0.5 text-[11px] font-medium",
        final ? "border-emerald-200 bg-emerald-50 text-emerald-700" : "border-amber-200 bg-amber-50 text-amber-700"
      )}
    >
      {WORKFLOW_LABEL[status] ?? status}
    </span>
  );
}

export function FinalBadge({ isFinal }: { isFinal: boolean }) {
  return isFinal ? (
    <span className="inline-block rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700">قطعی</span>
  ) : (
    <span className="inline-block rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-500">غیرقطعی</span>
  );
}

/** Three-step approval chain markers: پیمانکار / مشاور / کارفرما. */
export function ApprovalMarks({ statement }: { statement: { contractor_approved: boolean; consultant_approved: boolean; employer_approved: boolean } }) {
  const marks: [string, boolean][] = [
    ["پیمانکار", statement.contractor_approved],
    ["مشاور", statement.consultant_approved],
    ["کارفرما", statement.employer_approved],
  ];
  return (
    <span className="flex flex-wrap gap-1">
      {marks.map(([label, done]) => (
        <span
          key={label}
          title={label}
          className={cn(
            "inline-flex h-5 items-center gap-0.5 rounded-full border px-1.5 text-[10px]",
            done ? "border-emerald-200 bg-emerald-50 text-emerald-700" : "border-slate-200 bg-slate-50 text-slate-400"
          )}
        >
          {done ? "✓" : "—"} {label}
        </span>
      ))}
    </span>
  );
}

export function Button({
  children,
  onClick,
  variant = "primary",
  type = "button",
  disabled,
  className,
  title,
}: {
  children: ReactNode;
  onClick?: () => void;
  variant?: "primary" | "ghost" | "danger" | "soft";
  type?: "button" | "submit";
  disabled?: boolean;
  className?: string;
  title?: string;
}) {
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      title={title}
      className={cn(
        "inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-xs font-medium transition focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-300 disabled:cursor-not-allowed disabled:opacity-50",
        variant === "primary" && "bg-teal-600 text-white hover:bg-teal-700",
        variant === "soft" && "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50",
        variant === "ghost" && "text-slate-600 hover:bg-slate-100",
        variant === "danger" && "bg-red-600 text-white hover:bg-red-700",
        className
      )}
    >
      {children}
    </button>
  );
}

export function Field({ label, children, error, hint }: { label: string; children: ReactNode; error?: string | null; hint?: string }) {
  return (
    <label className="block">
      <span className="mb-1 block text-[11px] font-medium text-slate-600">{label}</span>
      {children}
      {error ? <span className="mt-1 block text-[10px] text-red-600">{error}</span> : hint ? <span className="mt-1 block text-[10px] text-slate-400">{hint}</span> : null}
    </label>
  );
}

export const inputClass =
  "h-9 w-full rounded-lg border border-slate-200 bg-white px-2.5 text-xs text-slate-800 outline-none transition placeholder:text-slate-400 focus:border-teal-400 focus:ring-2 focus:ring-teal-100 ltr:text-left";

export function Modal({ title, onClose, children, wide }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/30 p-4" role="dialog" aria-modal="true">
      <div className={cn("max-h-[90vh] w-full overflow-y-auto rounded-2xl bg-white p-5 shadow-2xl", wide ? "max-w-3xl" : "max-w-xl")}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-sm font-bold text-slate-900">{title}</h2>
          <button type="button" onClick={onClose} className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700" aria-label="بستن">
            ✕
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function Pagination({ offset, limit, total, onPage }: { offset: number; limit: number; total: number; onPage: (offset: number) => void }) {
  if (total <= limit) return null;
  const page = Math.floor(offset / limit) + 1;
  const pages = Math.ceil(total / limit);
  return (
    <div className="flex items-center justify-between px-1 py-2 text-xs text-slate-500">
      <span>
        صفحه {toFa(String(page))} از {toFa(String(pages))} — {toFa(total.toLocaleString("en-US"))} رکورد
      </span>
      <span className="flex gap-1">
        <Button variant="soft" disabled={offset === 0} onClick={() => onPage(Math.max(0, offset - limit))}>
          قبلی
        </Button>
        <Button variant="soft" disabled={offset + limit >= total} onClick={() => onPage(offset + limit)}>
          بعدی
        </Button>
      </span>
    </div>
  );
}

export function EmptyState({ message, action }: { message: string; action?: ReactNode }) {
  return (
    <div className="grid place-items-center gap-2 px-4 py-14 text-center">
      <p className="text-sm text-slate-400">{message}</p>
      {action}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="grid place-items-center gap-2 px-4 py-10 text-center">
      <p className="text-sm text-red-600">{message}</p>
      {onRetry && (
        <Button variant="soft" onClick={onRetry}>
          تلاش دوباره
        </Button>
      )}
    </div>
  );
}

/** Breadcrumb of the drill-down pages; every level is clickable. */
export function Breadcrumb({ items }: { items: { label: string; href?: string }[] }) {
  return (
    <nav aria-label="مسیر راهنما" className="mb-3 flex flex-wrap items-center gap-1 text-[11px] text-slate-400">
      {items.map((item, index) => (
        <span key={`${item.label}-${index}`} className="flex items-center gap-1">
          {index > 0 && <span aria-hidden="true">/</span>}
          {item.href ? (
            <Link href={item.href} className="transition hover:text-teal-700">
              {item.label}
            </Link>
          ) : (
            <span className="text-slate-600">{item.label}</span>
          )}
        </span>
      ))}
    </nav>
  );
}
