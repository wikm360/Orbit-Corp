/** Form previews only — the server recomputes every figure. */

export const num = (value: string | null | undefined): number => Number(value || 0);

export const lineAmount = (quantity: number, price: number): number => Math.round(quantity * price);

export const vatOf = (amount: number, rate: number): number => Math.round((amount * rate) / 100);

/** Quantities have at most 3 decimals; this hides float noise after adding them. */
export const round3 = (value: number): number => Math.round(value * 1000) / 1000;

/** `"1000.000"` → `"1000"`, for putting an API value back into an input. */
export const plain = (value: string): string => String(Number(value));
