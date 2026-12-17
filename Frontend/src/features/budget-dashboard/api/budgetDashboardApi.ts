import { apiRequest } from "@/shared/lib/apiClient";

import type { BudgetDashboardResponse, BudgetVersion, FiscalYearOption, PeriodInputRow } from "../types";

const BASE = "/budget-dashboard";

export const budgetDashboardApi = {
  dashboard: (fiscalYear: number, fromMonth: number, toMonth: number) =>
    apiRequest<BudgetDashboardResponse>(`${BASE}?fiscal_year=${fiscalYear}&from_month=${fromMonth}&to_month=${toMonth}`),
  fiscalYears: () => apiRequest<FiscalYearOption[]>(`${BASE}/fiscal-years`),
  budgetVersions: (fiscalYear: number) => apiRequest<BudgetVersion[]>(`${BASE}/budgets?fiscal_year=${fiscalYear}`),
  importBudget: (fiscalYear: number, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    // تاریخ تصویب و سال مالی فایل خودکار از خود فایل خوانده می‌شود (جمله‌ی تصویب شیت جلد و هدر شیت 7).
    return apiRequest<BudgetVersion>(`${BASE}/budgets/import?fiscal_year=${fiscalYear}`, { method: "POST", formData });
  },
  approveBudget: (versionId: string) => apiRequest<BudgetVersion>(`${BASE}/budgets/${versionId}/approve`, { method: "POST" }),
  periodInputs: (fiscalYear: number) => apiRequest<PeriodInputRow[]>(`${BASE}/period-inputs?fiscal_year=${fiscalYear}`),
  savePeriodInputs: (fiscalYear: number, rows: PeriodInputRow[]) =>
    apiRequest<PeriodInputRow[]>(`${BASE}/period-inputs?fiscal_year=${fiscalYear}`, { method: "PUT", body: rows }),
  deleteBudget: (versionId: string) => apiRequest<void>(`${BASE}/budgets/${versionId}`, { method: "DELETE" }),
};
