import { apiRequest } from "@/shared/lib/apiClient";

import type { ProjectDetail, ProjectOverview } from "../types";

const BASE = "/project-dashboard";

const range = (fiscalYear: number, fromMonth: number, toMonth: number) =>
  `fiscal_year=${fiscalYear}&from_month=${fromMonth}&to_month=${toMonth}`;

export const projectDashboardApi = {
  overview: (fiscalYear: number, fromMonth: number, toMonth: number) =>
    apiRequest<ProjectOverview>(`${BASE}?${range(fiscalYear, fromMonth, toMonth)}`),
  detail: (code: string, fiscalYear: number, fromMonth: number, toMonth: number) =>
    apiRequest<ProjectDetail>(`${BASE}/${encodeURIComponent(code)}?${range(fiscalYear, fromMonth, toMonth)}`),
};
