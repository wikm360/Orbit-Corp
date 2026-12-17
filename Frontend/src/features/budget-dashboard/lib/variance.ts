export type VarianceTone = "good" | "bad" | "flat";

export interface Variance {
  /** actual − budget, in Rial. */
  amount: number;
  /** amount / |budget|; null when the budget is zero. */
  pct: number | null;
  tone: VarianceTone;
}

/**
 * Deviation of an actual figure from its (revenue-scaled) budget. `lowerIsBetter` is for costs:
 * spending below budget is favourable. Returns null when there is no budget to compare with.
 */
export function computeVariance(actual: number, budget: number | null | undefined, lowerIsBetter = false): Variance | null {
  if (budget === null || budget === undefined) return null;
  const amount = actual - budget;
  const pct = budget !== 0 ? amount / Math.abs(budget) : null;
  const isFlat = pct === null ? amount === 0 : Math.abs(pct) < 0.005;
  const tone: VarianceTone = isFlat ? "flat" : (amount < 0) === lowerIsBetter ? "good" : "bad";
  return { amount, pct, tone };
}
