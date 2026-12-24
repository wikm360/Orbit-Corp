"use client";

/** مراحل job پس‌زمینه (تحلیل/ساخت سند) با الگوی مراحل ایجنتیک چت — همان رفتار JobTrace پرداختی‌ها: تا وقتی کار در جریان است
 *  تایم‌لاین باز است و با پایان خودش جمع می‌شود. وضعیت job سمت سرور ذخیره می‌شود؛ رفرش صفحه چیزی را از دست نمی‌دهد. */

import { AgentTrace, type AgentTraceStep } from "@/shared/ui";

import type { JobState } from "../types";

export function ExpenseJobTrace({ job, onCancel, disabled }: { job: JobState | null; onCancel: () => void; disabled?: boolean }) {
  if (!job || !job.job_type) return null;
  const running = job.job_state === "running";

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
    steps.push({ id: "failed", label: job.stage ?? "عملیات ناموفق بود", state: "failed", timestamp: liveTs });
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
