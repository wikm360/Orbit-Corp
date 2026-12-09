"use client";

/** پوسته‌ی دیالوگ و چند تکه‌ی مشترک صفحه‌ی پرداختی‌های روزانه (الگوی components/ui دفتر فنی). */

import { ReactNode } from "react";

import { cn } from "@/shared/lib/utils";

import { BATCH_STATUS_LABEL, FLAG_LABEL, MATCH_SOURCE_LABEL } from "../lib/format";

export function Dialog({ title, onClose, children, wide }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 p-4" role="dialog" aria-modal="true" aria-label={title}>
      <div className={cn("max-h-[90vh] w-full overflow-y-auto rounded-2xl bg-white p-5 shadow-2xl", wide ? "max-w-3xl" : "max-w-lg")}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-sm font-bold text-slate-900">{title}</h2>
          <button type="button" onClick={onClose} className="rounded-lg px-2 py-1 text-xs text-slate-500 transition hover:bg-slate-100" aria-label="بستن">
            بستن ✕
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function StatusChip({ status }: { status: string }) {
  const tone =
    status === "ready"
      ? "border-emerald-200 bg-emerald-50 text-emerald-700"
      : status === "failed"
        ? "border-red-200 bg-red-50 text-red-700"
        : status === "processing"
          ? "border-amber-200 bg-amber-50 text-amber-700"
          : "border-slate-200 bg-slate-100 text-slate-600";
  return <span className={cn("inline-block rounded-full border px-2 py-0.5 text-[11px] font-medium", tone)}>{BATCH_STATUS_LABEL[status] ?? status}</span>;
}

export function MatchChip({ source, confirmed }: { source: string | null; confirmed?: boolean }) {
  if (!source) {
    // هنوز پیش‌نمایشی اجرا نشده — نه «ناشناس»، فقط خالی
    return <span className="text-slate-300">—</span>;
  }
  if (source === "unmatched") {
    return <span className="inline-block rounded-full border border-red-200 bg-red-50 px-2 py-0.5 text-[11px] font-medium text-red-700">ناشناس</span>;
  }
  const tone =
    source === "manual" || source === "alias" || source === "exact"
      ? "border-emerald-200 bg-emerald-50 text-emerald-700"
      : "border-amber-200 bg-amber-50 text-amber-700";
  void source;
  return (
    <span className={cn("inline-block rounded-full border px-2 py-0.5 text-[11px] font-medium", tone)}>
      {MATCH_SOURCE_LABEL[source] ?? source}
      {confirmed ? " ✓" : source === "llm" ? " ⏳" : ""}
    </span>
  );
}

export function FlagChips({ flags }: { flags: string[] }) {
  if (!flags.length) return null;
  return (
    <span className="flex flex-wrap gap-1">
      {flags.map((flag) => (
        <span key={flag} className="inline-block rounded-full border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] text-slate-600">
          {FLAG_LABEL[flag] ?? flag}
        </span>
      ))}
    </span>
  );
}

export const inputClass =
  "h-9 w-full rounded-lg border border-slate-200 px-2.5 text-xs outline-none focus:border-teal-400 disabled:bg-slate-50";
export const labelClass = "mb-1 block text-[11px] text-slate-500";
