import { apiRequest } from "@/shared/lib/apiClient";

import type { DocumentKind, DocumentSort, ProjectDetail, ProjectDocuments, ProjectOverview } from "../types";

const BASE = "/project-dashboard";

const range = (fiscalYear: number, fromMonth: number, toMonth: number) =>
  `fiscal_year=${fiscalYear}&from_month=${fromMonth}&to_month=${toMonth}`;

export const projectDashboardApi = {
  overview: (fiscalYear: number, fromMonth: number, toMonth: number) =>
    apiRequest<ProjectOverview>(`${BASE}?${range(fiscalYear, fromMonth, toMonth)}`),
  detail: (code: string, fiscalYear: number, fromMonth: number, toMonth: number) =>
    apiRequest<ProjectDetail>(`${BASE}/${encodeURIComponent(code)}?${range(fiscalYear, fromMonth, toMonth)}`),
  /** The project's revenue/cost documents of the period (newest first), one page at a time. */
  documents: (
    code: string,
    fiscalYear: number,
    fromMonth: number,
    toMonth: number,
    options: { kind: DocumentKind; query: string; sort: DocumentSort; offset: number; limit: number },
  ) => {
    const params = new URLSearchParams({
      fiscal_year: String(fiscalYear),
      from_month: String(fromMonth),
      to_month: String(toMonth),
      kind: options.kind,
      sort: options.sort,
      offset: String(options.offset),
      limit: String(options.limit),
    });
    if (options.query.trim()) params.set("q", options.query.trim());
    return apiRequest<ProjectDocuments>(`${BASE}/${encodeURIComponent(code)}/documents?${params.toString()}`);
  },
};
