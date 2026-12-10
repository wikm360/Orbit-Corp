import { apiRequest } from "@/shared/lib/apiClient";
import type { SuiteOverviewResponse } from "../types";

const BASE = "/volume-reports/suite";

export const analyticsSuiteApi = {
  overview: (projectId: string, reportId?: string) => {
    const params = new URLSearchParams({ project_id: projectId });
    if (reportId) params.set("report_id", reportId);
    return apiRequest<SuiteOverviewResponse>(`${BASE}/overview?${params.toString()}`);
  },
};
