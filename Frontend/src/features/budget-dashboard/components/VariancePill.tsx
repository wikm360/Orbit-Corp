import { cn } from "@/shared/lib/utils";

import { formatMilliard, formatSharePct } from "../lib/format";
import type { Variance } from "../lib/variance";

/**
 * Deviation badge. Direction is spelled out in words («کمتر / بیشتر از بودجه») and colour only says whether
 * it is favourable (green) or not (red) — an arrow would have to carry a second, conflicting meaning.
 */
export function VariancePill({ variance, className }: { variance: Variance | null; className?: string }) {
  if (!variance) return <span className={cn("bd-var bd-var--none", className)}>بدون بودجه</span>;
  if (variance.tone === "flat") return <span className={cn("bd-var bd-var--flat", className)}>برابر بودجه</span>;
  const direction = variance.amount > 0 ? "بیشتر" : "کمتر";
  const size = variance.pct !== null ? formatSharePct(Math.abs(variance.pct)) : `${formatMilliard(Math.abs(variance.amount))} م.ر`;
  const meaning = variance.tone === "good" ? "به نفع شرکت" : "برخلاف بودجه";
  return (
    <span
      className={cn("bd-var", `bd-var--${variance.tone}`, className)}
      title={`${direction} از بودجه: ${formatMilliard(Math.abs(variance.amount))} میلیارد ریال (${meaning})`}
    >
      <span className="bd-var__dot" aria-hidden="true" />
      <span className="tabular-nums">{size} {direction}</span>
      <span className="bd-sr"> ({meaning})</span>
    </span>
  );
}
