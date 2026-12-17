"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

import { OrbitIcon } from "@/shared/components/ui/OrbitIcon";
import { toFaDigits } from "@/shared/lib/utils";

/** Structural step shape — the chat feature's `AgentStep` (and any other feature's step) satisfies it as-is. */
export interface AgentTraceStep {
  id: string;
  label: string;
  detail?: string;
  state: "running" | "completed" | "failed";
  /** Raw server status code; `"generating"` folds the live line into the summary and is not counted. */
  status?: string;
  /** ms epoch — drives the elapsed ticker and the summary's total time. */
  timestamp: number;
}

export interface AgentTraceProps {
  steps: AgentTraceStep[];
  isCompleted?: boolean;
  defaultExpanded?: boolean;
  /** True when rendered inside a container that already draws the start-side rule; otherwise the trace draws its own. */
  inline?: boolean;
  /** Collapse automatically when the work transitions running → done (daily-payments; chat keeps it open). */
  collapseOnComplete?: boolean;
  /** Trailing header slot rendered outside the toggle button (e.g. a cancel action). */
  headerExtra?: ReactNode;
  /** 0..100 — when given, the hairline under the head becomes a determinate fill instead of the sweep. */
  progress?: number;
  ariaLabel?: string;
}

/** Seconds between the first step and the moment the answer started being written (or the last step). */
function traceSeconds(steps: AgentTraceStep[]): number | null {
  const first = steps[0];
  if (!first || first.timestamp <= 0) return null;
  const end = steps.find((step) => step.status === "generating") ?? steps[steps.length - 1];
  if (!end || end.timestamp <= first.timestamp) return null;
  const seconds = (end.timestamp - first.timestamp) / 1000;
  return seconds >= 1 && seconds < 3600 ? seconds : null;
}

/** The chat "agentic steps" pattern, feature-agnostic: a quiet live line (ticker + elapsed + hairline) that
 *  folds into a one-line summary once done, over an expandable timeline of steps. Styling = `.agent-trace*`
 *  classes in globals.css. */
export function AgentTrace({
  steps,
  isCompleted = false,
  defaultExpanded,
  inline = false,
  collapseOnComplete = false,
  headerExtra,
  progress,
  ariaLabel = "نمایش یا پنهان‌سازی مراحل انجام کار توسط دستیار",
}: AgentTraceProps) {
  const [isExpanded, setIsExpanded] = useState(defaultExpanded ?? true);
  // The step list is only in the DOM while open (and while it animates shut): collapsed steps must not be read out or found.
  const [mounted, setMounted] = useState(defaultExpanded ?? true);
  const timers = useRef<number[]>([]);
  const [now, setNow] = useState(0);
  const [ghost, setGhost] = useState<{ key: string; label: string } | null>(null);
  const previous = useRef<{ key: string; label: string } | null>(null);
  const userToggled = useRef(false);
  const wasRunning = useRef(false);

  const current = steps.find((step) => step.state === "running") ?? steps[steps.length - 1];
  const currentKey = current?.id ?? "";
  const currentLabel = current?.label ?? "";
  const currentStart = current?.timestamp ?? 0;
  const running = !isCompleted && steps.some((step) => step.state === "running");

  useEffect(() => () => timers.current.forEach((id) => window.clearTimeout(id)), []);

  function toggle() {
    userToggled.current = true;
    timers.current.forEach((id) => window.clearTimeout(id));
    timers.current = [];
    if (isExpanded) {
      setIsExpanded(false);
      timers.current.push(window.setTimeout(() => setMounted(false), 300));
    } else {
      setMounted(true);
      // Two frames: the list must first render closed (0fr) for the grid-rows transition to have somewhere to start.
      timers.current.push(window.setTimeout(() => setIsExpanded(true), 30));
    }
  }

  // Work finished and the consumer asked for it: fold the list away (unless the user toggled it themselves).
  useEffect(() => {
    const finished = wasRunning.current && !running;
    wasRunning.current = running;
    if (collapseOnComplete && finished && !userToggled.current && isExpanded) {
      setIsExpanded(false);
      timers.current.push(window.setTimeout(() => setMounted(false), 300));
    }
  }, [collapseOnComplete, running, isExpanded]);

  // The previous line lifts away while the new one rises in (ticker). State is set from a timer, not the effect body.
  useEffect(() => {
    const prev = previous.current;
    previous.current = { key: currentKey, label: currentLabel };
    if (!prev || prev.key === currentKey) return;
    const show = window.setTimeout(() => setGhost(prev), 0);
    const hide = window.setTimeout(() => setGhost(null), 260);
    return () => {
      window.clearTimeout(show);
      window.clearTimeout(hide);
    };
  }, [currentKey, currentLabel]);

  // Long steps can stay silent for minutes — show elapsed seconds after a short grace period.
  useEffect(() => {
    if (!running || currentStart <= 0) return;
    const tick = () => setNow(Date.now());
    const first = window.setTimeout(tick, 0);
    const timer = window.setInterval(tick, 1000);
    return () => {
      window.clearTimeout(first);
      window.clearInterval(timer);
    };
  }, [running, currentStart]);

  if (steps.length === 0) return null;

  // Once the answer itself is being written, the text is the progress: the live line folds into the summary.
  const live = running && current?.status !== "generating";
  const failed = steps.some((step) => step.state === "failed");
  const countable = steps.filter((step) => step.status !== "generating");
  const stepCount = countable.length || steps.length;
  const total = traceSeconds(steps);
  const elapsed = running && now > 0 && currentStart > 0 ? Math.floor((now - currentStart) / 1000) : 0;
  const bodyId = `agent-trace-${steps[0]?.id ?? "x"}`;
  const determinate = typeof progress === "number";

  const head = (
    <button
      type="button"
      onClick={toggle}
      className="agent-trace__head"
      aria-expanded={isExpanded}
      aria-controls={mounted ? bodyId : undefined}
      aria-label={ariaLabel}
    >
      {live ? (
        <span className="agent-trace__ticker">
          {ghost && <span key={`out-${ghost.key}`} className="agent-trace__line agent-trace__line--out" aria-hidden="true" data-text={ghost.label} />}
          <span key={`in-${currentKey}`} className="agent-trace__line agent-trace__line--in">
            <span className="agent-trace__label">{currentLabel}</span>
            {elapsed >= 3 && <span className="agent-trace__elapsed">{toFaDigits(elapsed)} ثانیه</span>}
          </span>
        </span>
      ) : (
        <span className="agent-trace__summary">
          <span>{failed ? `${toFaDigits(stepCount)} مرحله — یک مرحله ناموفق بود` : `${toFaDigits(stepCount)} ${stepCount === 1 ? "گام" : "مرحله"}`}</span>
          {total !== null && (
            <>
              <span aria-hidden="true" className="agent-trace__sep">·</span>
              <span>{`${toFaDigits(total < 10 ? total.toFixed(1).replace(".", "٫") : Math.round(total))} ثانیه`}</span>
            </>
          )}
        </span>
      )}
      <OrbitIcon name="chevron" className={`agent-trace__chevron${isExpanded ? " agent-trace__chevron--open" : ""}`} />
    </button>
  );

  return (
    <div
      role="status"
      className={`agent-trace${inline ? "" : " agent-trace--standalone"}${failed ? " agent-trace--failed" : ""}`}
    >
      {headerExtra !== undefined ? (
        <div className="agent-trace__headrow">
          {head}
          <span className="agent-trace__extra">{headerExtra}</span>
        </div>
      ) : (
        head
      )}

      {live && (
        determinate ? (
          <span className="agent-trace__bar agent-trace__bar--determinate" aria-hidden="true">
            <span className="agent-trace__bar-fill" style={{ inlineSize: `${Math.min(100, Math.max(4, progress))}%` }} />
          </span>
        ) : (
          <span className="agent-trace__bar" aria-hidden="true" />
        )
      )}

      {mounted && (
      <div id={bodyId} className="agent-trace__body" data-open={isExpanded}>
        <div>
          <ol className="agent-trace__steps">
            {steps.map((step, index) => (
              <li
                key={step.id || index}
                className={`agent-trace__step agent-trace__step--${step.state}`}
                style={{ "--i": Math.min(index, 8) } as React.CSSProperties}
              >
                <span className="agent-trace__step-label">
                  {step.label}
                  {step.state === "failed" && <span className="agent-trace__step-fail"> · ناموفق</span>}
                </span>
                {step.detail && <bdi className="agent-trace__detail">{step.detail}</bdi>}
              </li>
            ))}
          </ol>
        </div>
      </div>
      )}
    </div>
  );
}
