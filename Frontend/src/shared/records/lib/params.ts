/** Query parameters of a server-side list — one object feeds the table, its totals and the file exports. */
export type ListParams = Record<string, string | number | boolean | undefined | null>;

export function toQueryString(params: ListParams): string {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  });
  const encoded = search.toString();
  return encoded ? `?${encoded}` : "";
}
