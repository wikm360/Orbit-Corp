import { apiRequest } from "@/shared/lib/apiClient";

import type { BudgetDashboardResponse, FiscalYearOption } from "../types";

const BASE = "/budget-dashboard";

export const budgetDashboardApi = {
  dashboard: (fiscalYear: number, toMonth: number) =>
    apiRequest<BudgetDashboardResponse>(`${BASE}?fiscal_year=${fiscalYear}&to_month=${toMonth}`),
  fiscalYears: () => apiRequest<FiscalYearOption[]>(`${BASE}/fiscal-years`),
};
