"use client";

/** مراحل job پس‌زمینه با همان الگوی مراحل ایجنتیک چت (shared AgentTrace): تا وقتی کار در جریان است
 *  تایم‌لاین باز است (ticker مرحلهٔ جاری + شمارنده ثانیه + نوار درصد)، و با تمام‌شدن خودش جمع می‌شود
 *  و فقط یک خط خلاصه می‌ماند. چون وضعیت job سمت سرور ذخیره می‌شود (dp_batches/dp_job_events)،
 *  رفرش صفحه یا رفت‌وبرگشت چیزی از دست نمی‌دهد — polling صفحه جریان را از سر می‌گیرد. */

import { AgentTrace, type AgentTraceStep } from "@/shared/ui";

import type { JobState } from "../types";

export function JobTrace({
  job,
  onCancel,
  disabled,
}: {
  job: JobState | null;
  onCancel: () => void;
  disabled?: boolean;
}) {
  if (!job || !job.job_type) return null;
  const running = job.job_state === "running";

  // هر ایونت لاگ = یک گام تایم‌لاین (خطا → گام ناموفق)؛ گام زنده از stage جاری ساخته می‌شود.
  // timestamp نامعتبر → ۰ (شمارندهٔ ثانیه فقط با timestamp معتبر فعال می‌شود؛ رندر باید pure بماند).
  const steps: AgentTraceStep[] = job.events.map((event) => {
    const timestamp = Date.parse(event.created_at);
    return {
      id: `event-${event.seq}`,
      label: event.message,
      state: event.level === "error" ? "failed" : "completed",
      timestamp: Number.isFinite(timestamp) ? timestamp : 0,
    };
  });
  const liveTs = steps.at(-1)?.timestamp ?? 0;
  if (running && job.stage) {
    steps.push({ id: `stage-${job.stage}`, label: job.stage, state: "running", timestamp: liveTs });
  } else if (running && steps.length === 0) {
    steps.push({ id: "starting", label: "در حال آماده‌سازی…", state: "running", timestamp: 0 });
  }
  if (job.job_state === "failed" && !steps.some((step) => step.state === "failed")) {
    steps.push({ id: "failed", label: "عملیات ناموفق بود", state: "failed", timestamp: liveTs });
  }

  return (
    <AgentTrace
      steps={steps}
      isCompleted={!running}
      defaultExpanded={running}
      collapseOnComplete
      progress={running ? job.progress : undefined}
      ariaLabel="نمایش یا پنهان‌سازی جزئیات مراحل اجرا"
      headerExtra={
        running ? (
          <button type="button" onClick={onCancel} disabled={disabled || job.cancel_requested} className="dp-cancel">
            {job.cancel_requested ? "در حال لغو…" : "لغو"}
          </button>
        ) : undefined
      }
    />
  );
}
