"use client";

/** پنل پیشرفت job پس‌زمینه: نوار درصد، مرحلهٔ جاری، دکمهٔ لغو و لاگ گام‌به‌گام (تاشو).
 *  چون وضعیت job سمت سرور (dp_batches/dp_job_events) ذخیره می‌شود، رفرش صفحه یا رفت‌وبرگشت چیزی را از دست نمی‌دهد. */

import { useState } from "react";

import { cn } from "@/shared/lib/utils";

import { formatDateTime } from "../lib/format";
import type { JobState } from "../types";

const LEVEL_STYLE: Record<string, string> = {
  info: "text-slate-600",
  warn: "text-amber-700 bg-amber-50 border-amber-200",
  error: "text-red-700 bg-red-50 border-red-200",
};

export function JobPanel({
  job,
  onCancel,
  disabled,
}: {
  job: JobState | null;
  onCancel: () => void;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(true);
  if (!job || !job.job_type) return null;
  const running = job.job_state === "running";

  return (
    <div className={cn("rounded-xl border bg-white p-3", running ? "border-teal-200" : "border-slate-100")}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[11px] font-bold text-slate-700">
          {job.job_type === "preview" ? "پیش‌نمایش و تطبیق" : "ساخت سند"}
        </span>
        <span
          className={cn(
            "rounded-full border px-2 py-0.5 text-[10px] font-medium",
            job.job_state === "running" && "border-teal-200 bg-teal-50 text-teal-700",
            job.job_state === "done" && "border-emerald-200 bg-emerald-50 text-emerald-700",
            job.job_state === "failed" && "border-red-200 bg-red-50 text-red-700",
            job.job_state === "cancelled" && "border-amber-200 bg-amber-50 text-amber-700"
          )}
        >
          {job.job_state === "running"
            ? "در حال اجرا"
            : job.job_state === "done"
              ? "تمام شد ✓"
              : job.job_state === "failed"
                ? "ناموفق"
                : "لغو شده"}
        </span>
        {running && (
          <button
            type="button"
            onClick={onCancel}
            disabled={disabled || job.cancel_requested}
            className="h-7 rounded-lg border border-red-200 bg-red-50 px-3 text-[11px] font-medium text-red-700 transition hover:bg-red-100 disabled:opacity-50"
          >
            {job.cancel_requested ? "در حال لغو…" : "لغو عملیات"}
          </button>
        )}
        <span className="mr-auto text-[10px] text-slate-400">{formatDateTime(job.events.at(-1)?.created_at)}</span>
      </div>

      <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-100" role="progressbar" aria-valuenow={job.progress} aria-valuemin={0} aria-valuemax={100}>
        <div
          className={cn(
            "h-full rounded-full transition-all duration-500",
            job.job_state === "failed" ? "bg-red-400" : job.job_state === "cancelled" ? "bg-amber-400" : "bg-teal-500"
          )}
          style={{ width: `${Math.max(job.progress, running ? 4 : 0)}%` }}
        />
      </div>
      <p className="mt-1 text-[11px] text-slate-500">
        {job.stage ?? "—"} · {job.progress.toLocaleString("fa-IR")}٪
      </p>

      {job.events.length > 0 && (
        <div className="mt-2">
          <button type="button" onClick={() => setOpen((current) => !current)} className="text-[11px] text-teal-700 hover:underline">
            {open ? "بستن جزئیات مراحل" : `نمایش جزئیات مراحل (${job.events.length.toLocaleString("fa-IR")} خط)`}
          </button>
          {open && (
            <div className="mt-2 max-h-64 space-y-1 overflow-y-auto rounded-lg border border-slate-100 bg-slate-50 p-2" dir="rtl">
              {job.events.map((event) => (
                <p
                  key={event.seq}
                  className={cn(
                    "rounded border px-2 py-1 text-[11px] leading-5",
                    LEVEL_STYLE[event.level] ?? "text-slate-600 border-slate-100"
                  )}
                >
                  <span className="ml-1 font-mono text-[10px] text-slate-400">{formatDateTime(event.created_at)}</span>
                  {event.message}
                </p>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
