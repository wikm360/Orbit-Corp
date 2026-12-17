import { cn } from "@/shared/lib/utils";

import { formatMilliard } from "../lib/format";
import { computeVariance } from "../lib/variance";
import { VariancePill } from "./VariancePill";

/**
 * Progress of the actual figure against its adjusted budget on a FIXED scale: the vertical line in the middle is
 * 100% of the budget, the track spans 0%–200%. A bar that stops before the line is below budget, one that passes
 * it is above — identical in every row, so rows can be compared at a glance. When the budget is zero/negative or
 * the actual is negative a percentage makes no sense, so the bar falls back to a relative scale (no hatched zone).
 */
export function BulletBar({ actual, budget, tone }: { actual: number; budget: number | null; tone: "good" | "bad" | "flat" | "none" }) {
  const anchored = budget !== null && budget > 0 && actual >= 0;
  let fill: number;
  let tick: number | null;
  if (anchored) {
    fill = (Math.min(actual / budget, 2) / 2) * 100;
    tick = 50;
  } else {
    const max = Math.max(Math.abs(actual), Math.abs(budget ?? 0), 1);
    fill = (Math.abs(actual) / max) * 100;
    tick = budget === null ? null : Math.min((Math.abs(budget) / max) * 100, 99.5);
  }
  return (
    <div className={cn("bd-bullet", anchored && "bd-bullet--anchored")} aria-hidden="true">
      <span className={cn("bd-bullet__fill", `bd-bullet__fill--${tone}`)} style={{ inlineSize: `${Math.max(fill, 1.5)}%` }} />
      {tick !== null && <span className="bd-bullet__tick" style={{ insetInlineStart: `${tick}%` }} />}
    </div>
  );
}

/** One-line key for the bars and colours; shown once above each group of bars. */
export function BulletLegend() {
  return (
    <p className="bd-legend">
      <span className="bd-legend__item"><i className="bd-legend__fill" />عملکرد</span>
      <span className="bd-legend__item"><i className="bd-legend__tick" />بودجه (نوار تا خط نرسیده = کمتر از بودجه)</span>
      <span className="bd-legend__item"><i className="bd-legend__good" />مطلوب</span>
      <span className="bd-legend__item"><i className="bd-legend__bad" />نامطلوب</span>
    </p>
  );
}

export function KpiCard({
  label,
  actual,
  budget,
  lowerIsBetter = false,
  hint,
  compact = false,
  featured = false,
}: {
  label: string;
  actual: number;
  budget: number | null | undefined;
  lowerIsBetter?: boolean;
  hint?: string;
  compact?: boolean;
  featured?: boolean;
}) {
  const normalizedBudget = budget ?? null;
  const variance = computeVariance(actual, normalizedBudget, lowerIsBetter);
  return (
    <article className={cn("bd-kpi", compact && "bd-kpi--compact", featured && "bd-kpi--featured")} title={hint}>
      <p className="bd-kpi__label">{label}</p>
      <p className="bd-kpi__value tabular-nums">
        {formatMilliard(actual)}
      </p>
      {normalizedBudget === null ? (
        <p className="bd-kpi__budget">بودجه ثبت نشده</p>
      ) : (
        <>
          <BulletBar actual={actual} budget={normalizedBudget} tone={variance?.tone ?? "none"} />
          <div className="bd-kpi__foot">
            <span className="bd-kpi__budget tabular-nums">بودجه <b>{formatMilliard(normalizedBudget)}</b></span>
            <VariancePill variance={variance} />
          </div>
        </>
      )}
    </article>
  );
}
