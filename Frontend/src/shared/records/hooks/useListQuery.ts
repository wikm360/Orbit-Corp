"use client";

/**
 * Filter / sort / page state of one server-side table, mirrored into the URL (shareable, survives reload and
 * the back button). Filter keys are the API's own query-parameter names, so `params` goes straight to the API
 * and to the export endpoint — what is on screen is what gets exported.
 */

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import type { ListParams } from "@/shared/records/lib/params";

export interface SortState {
  orderBy: string;
  order: "asc" | "desc";
}

export interface ListQueryOptions {
  /** Order used while the user has not picked any column (matches the server default). */
  defaultSort: SortState;
  defaultPageSize?: number;
  /** Always-applied filters (e.g. `contract_id` on a contract's own tab); never shown as chips, never in the URL. */
  fixed?: Record<string, string>;
  /** Mirror the state into the URL. Off for tables embedded in another page. */
  syncUrl?: boolean;
}

export interface ListQuery {
  filters: Record<string, string>;
  /** Columns the user sorted by, in click order (first = most significant). Empty = server default. */
  sort: SortState[];
  page: number;
  pageSize: number;
  params: ListParams;
  activeFilterCount: number;
  setFilter: (key: string, value: string | undefined) => void;
  setFilters: (patch: Record<string, string | undefined>) => void;
  clearFilters: (keys?: string[]) => void;
  setSort: (sort: SortState[]) => void;
  clearSort: (orderBy?: string) => void;
  setPage: (page: number, pageSize?: number) => void;
}

const RESERVED = new Set(["sort", "page", "size"]);

function readInitial(search: URLSearchParams, options: ListQueryOptions) {
  const filters: Record<string, string> = {};
  search.forEach((value, key) => {
    if (!RESERVED.has(key) && value && !(options.fixed && key in options.fixed)) filters[key] = value;
  });
  const sort: SortState[] = (search.get("sort") ?? "")
    .split(",")
    .map((part) => part.split(":"))
    .filter((pair): pair is [string, "asc" | "desc"] => Boolean(pair[0]) && (pair[1] === "asc" || pair[1] === "desc"))
    .map(([orderBy, order]) => ({ orderBy, order }));
  const page = Math.max(1, Number(search.get("page")) || 1);
  const pageSize = Math.min(200, Math.max(10, Number(search.get("size")) || options.defaultPageSize || 25));
  return { filters, sort, page, pageSize };
}

export function useListQuery(options: ListQueryOptions): ListQuery {
  const searchParams = useSearchParams();
  const [state, setState] = useState(() => readInitial(new URLSearchParams(options.syncUrl === false ? "" : searchParams.toString()), options));
  const { filters, sort, page, pageSize } = state;
  const { defaultSort, defaultPageSize = 25, syncUrl = true } = options;
  const defaultOrderBy = defaultSort.orderBy;
  const defaultOrder = defaultSort.order;

  useEffect(() => {
    if (!syncUrl) return;
    const url = new URL(window.location.href);
    const next = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => value && next.set(key, value));
    if (sort.length > 0) next.set("sort", sort.map((item) => `${item.orderBy}:${item.order}`).join(","));
    if (page > 1) next.set("page", String(page));
    if (pageSize !== defaultPageSize) next.set("size", String(pageSize));
    const target = `${url.pathname}${next.toString() ? `?${next}` : ""}`;
    if (target !== `${url.pathname}${url.search}`) window.history.replaceState(null, "", target);
  }, [filters, sort, page, pageSize, syncUrl, defaultPageSize]);

  const setFilters = useCallback((patch: Record<string, string | undefined>) => {
    setState((current) => {
      const next = { ...current.filters };
      Object.entries(patch).forEach(([key, value]) => {
        if (value === undefined || value === "") delete next[key];
        else next[key] = value;
      });
      return { ...current, filters: next, page: 1 };
    });
  }, []);
  const setFilter = useCallback((key: string, value: string | undefined) => setFilters({ [key]: value }), [setFilters]);
  const clearFilters = useCallback((keys?: string[]) => {
    setState((current) => {
      const next: Record<string, string> = {};
      if (keys) Object.entries(current.filters).forEach(([key, value]) => { if (!keys.includes(key)) next[key] = value; });
      return { ...current, filters: next, page: 1 };
    });
  }, []);
  const setSort = useCallback((value: SortState[]) => setState((current) => ({ ...current, sort: value, page: 1 })), []);
  const clearSort = useCallback(
    (orderBy?: string) => setState((current) => ({ ...current, sort: orderBy ? current.sort.filter((item) => item.orderBy !== orderBy) : [], page: 1 })),
    [],
  );
  const setPage = useCallback(
    (nextPage: number, nextSize?: number) =>
      setState((current) => ({ ...current, page: nextSize && nextSize !== current.pageSize ? 1 : nextPage, pageSize: nextSize ?? current.pageSize })),
    [],
  );

  const fixedKey = JSON.stringify(options.fixed ?? {});
  const params = useMemo<ListParams>(
    () => ({
      ...filters,
      ...(JSON.parse(fixedKey) as Record<string, string>),
      order_by: (sort.length ? sort : [{ orderBy: defaultOrderBy, order: defaultOrder }]).map((item) => item.orderBy).join(","),
      order: (sort.length ? sort : [{ orderBy: defaultOrderBy, order: defaultOrder }]).map((item) => item.order).join(","),
      limit: pageSize,
      offset: (page - 1) * pageSize,
    }),
    [filters, fixedKey, sort, page, pageSize, defaultOrderBy, defaultOrder],
  );

  return useMemo(
    () => ({ filters, sort, page, pageSize, params, activeFilterCount: Object.keys(filters).length, setFilter, setFilters, clearFilters, setSort, clearSort, setPage }),
    [filters, sort, page, pageSize, params, setFilter, setFilters, clearFilters, setSort, clearSort, setPage],
  );
}
