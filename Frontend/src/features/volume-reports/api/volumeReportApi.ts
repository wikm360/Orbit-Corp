import { API_BASE_URL, ApiError, apiRequest, authorizedFetch, parseErrorMessage } from "@/shared/lib/apiClient";

import type {
  AnswerPayload, AnalyticsResponse, CatalogItem, InsightsResponse, InsightThresholds, Company, CompanyNarrative, ConfirmItem, Conversion, DecisionRow, ExpensesResponse, FileSelection, ItemRule, ItemRuleWrite, LexiconEntry, LineRow, Question,
  ReportCreate, ReportDetail, ReportStatus, ReportSummary, ResultScope, ResultsResponse, PreviousActualsResponse, ReviewGroup, SelectedFile, SettingsItem,
  SettingsItemWrite, Site, SiteConfirmItem, SiteKind, SitePreview, SourceInfo, ProgressResponse, GateCause, ActivityResponse, PlanVsActual, EvmResponse, PvEntry, PvMode, WeeklyPackStatus,
} from "../types";

const BASE = "/volume-reports";
const qs = (params: Record<string, string | number | boolean | undefined | null>) => {
  const usable = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "");
  return usable.length ? `?${new URLSearchParams(usable.map(([k, v]) => [k, String(v)])).toString()}` : "";
};
const send = <T>(path: string, method: string, body?: unknown) => apiRequest<T>(`${BASE}${path}`, { method, body });

export type ExportFormat = "xlsx" | "csv";

export const volumeReportApi = {
  catalog: () => apiRequest<CatalogItem[]>(`${BASE}/catalog`),
  list: (projectId: string, status?: ReportStatus) => apiRequest<ReportSummary[]>(`${BASE}${qs({ project_id: projectId, status })}`),
  create: (payload: ReportCreate) => send<ReportSummary>("", "POST", payload),
  get: (id: string) => apiRequest<ReportDetail>(`${BASE}/${id}`),
  remove: (id: string) => send<void>(`/${id}`, "DELETE"),
  setFiles: (id: string, files: FileSelection[]) => send<SelectedFile[]>(`/${id}/files`, "PUT", { files }),
  addFiles: (id: string, files: FileSelection[]) => send<SelectedFile[]>(`/${id}/files`, "POST", { files }),
  removeFile: (id: string, fileId: string) => send<void>(`/${id}/files/${fileId}`, "DELETE"),
  run: (id: string) => send<ReportSummary>(`/${id}/run`, "POST"),
  continueRun: (id: string) => send<ReportSummary>(`/${id}/continue`, "POST"),
  recompute: (id: string) => send<{ issues: GateCause[] }>(`/${id}/recompute`, "POST"),
  sitesPreview: (id: string) => send<SitePreview>(`/${id}/sites/preview`, "POST"),
  sitesConfirm: (id: string, items: SiteConfirmItem[]) => send<{ files_updated: number; items: number }>(`/${id}/sites/confirm`, "POST", { items }),
  progress: (id: string) => apiRequest<ProgressResponse>(`${BASE}/${id}/progress`),
  activity: (id: string, afterId = 0) => apiRequest<ActivityResponse>(`${BASE}/${id}/activity${qs({ after_id: afterId || undefined })}`),
  sources: (id: string) => apiRequest<SourceInfo[]>(`${BASE}/${id}/sources`),
  questions: (id: string, status?: string) => apiRequest<Question[]>(`${BASE}/${id}/questions${qs({ status })}`),
  answer: (id: string, questionId: string, payload: AnswerPayload) => send<Question>(`/${id}/questions/${questionId}/answer`, "POST", payload),
  skip: (id: string, questionId: string) => send<Question>(`/${id}/questions/${questionId}/skip`, "POST"),
  groups: (id: string, state: "unconfirmed" | "needs_input" | "all" = "unconfirmed") => apiRequest<ReviewGroup[]>(`${BASE}/${id}/review/groups${qs({ state })}`),
  confirm: (id: string, items: ConfirmItem[]) => send<{ issues: GateCause[] }>(`/${id}/review/confirm`, "POST", { items }),
  results: (id: string, groupBy: ResultScope, include: string[] = [], basis: "actual" | "planned" = "actual") =>
    apiRequest<ResultsResponse>(`${BASE}/${id}/results${qs({ group_by: groupBy, include: include.join(","), basis })}`),
  previousActuals: (id: string, groupBy: ResultScope = "holding") =>
    apiRequest<PreviousActualsResponse>(`${BASE}/${id}/previous-actuals${qs({ group_by: groupBy })}`),
  planVsActual: (id: string, groupBy: ResultScope) => apiRequest<PlanVsActual>(`${BASE}/${id}/plan-vs-actual${qs({ group_by: groupBy })}`),
  evm: (id: string) => apiRequest<EvmResponse>(`${BASE}/${id}/evm`),
  analytics: (id: string) => apiRequest<AnalyticsResponse>(`${BASE}/${id}/analytics`),
  insights: (projectId: string, weeks = 8) => apiRequest<InsightsResponse>(`${BASE}/insights?project_id=${projectId}&weeks=${weeks}`),
  expenses: (id: string) => apiRequest<ExpensesResponse>(`${BASE}/${id}/expenses`),
  reparseEvm: (id: string) => send<EvmResponse>(`/${id}/evm/reparse`, "POST"),
  setEvmExclusions: (id: string, excluded: { company_id: string; project: string }[]) => send<EvmResponse>(`/${id}/evm/exclusions`, "PUT", { excluded }),
  setPv: (id: string, mode: PvMode, values: PvEntry[]) => send<EvmResponse>(`/${id}/evm/pv`, "PUT", { mode, values }),
  lines: (id: string, filter: { site_id?: string; item_key?: string; effect?: string; limit?: number; offset?: number }) =>
    apiRequest<LineRow[]>(`${BASE}/${id}/lines${qs(filter)}`),
  trace: (id: string, itemKey: string, siteId?: string) => apiRequest<LineRow[]>(`${BASE}/${id}/trace${qs({ item_key: itemKey, site_id: siteId })}`),
  narratives: (id: string) => apiRequest<Record<string, CompanyNarrative>>(`${BASE}/${id}/narratives`),
  saveNarratives: (id: string, narratives: Record<string, CompanyNarrative>) =>
    send<Record<string, CompanyNarrative>>(`/${id}/narratives`, "PUT", { narratives }),
  generateNarrative: (id: string, payload: { company_id?: string; company_name: string; raw_text: string }) =>
    send<{ company_name: string; raw_text: string; cleaned_text: string; items: string[] }>(
      `/${id}/narratives/generate`,
      "POST",
      payload
    ),
  publish: (id: string) => send<ReportSummary>(`/${id}/publish`, "POST"),
  reopen: (id: string) => send<ReportSummary>(`/${id}/reopen`, "POST"),

  weeklyPack: (id: string) => apiRequest<WeeklyPackStatus>(`${BASE}/${id}/weekly-pack`),
  generateWeeklyPack: (id: string) => send<WeeklyPackStatus>(`/${id}/weekly-pack/generate`, "POST"),

  async downloadWeeklyPack(id: string, format: "pdf" | "xlsx"): Promise<void> {
    const response = await authorizedFetch(`${BASE}/${id}/weekly-pack/download${qs({ format })}`);
    if (!response.ok) throw new ApiError(response.status, await parseErrorMessage(response));
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = `weekly-report-${id.slice(0, 8)}.${format}`;
    link.click();
    URL.revokeObjectURL(url);
  },

  async downloadExport(id: string, format: ExportFormat): Promise<void> {
    const response = await authorizedFetch(`${BASE}/${id}/export${qs({ format })}`);
    if (!response.ok) throw new ApiError(response.status, await parseErrorMessage(response));
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = `volume-report-${id.slice(0, 8)}.${format}`;
    link.click();
    URL.revokeObjectURL(url);
  },

  settings: {
    companies: () => apiRequest<Company[]>(`${BASE}/settings/companies`),
    createCompany: (name: string, visual?: { color?: string | null; logo_url?: string | null }) =>
      send<Company>("/settings/companies", "POST", { name, aliases: [], is_active: true, ...visual }),
    updateCompany: (id: string, company: Omit<Company, "id">) => send<Company>(`/settings/companies/${id}`, "PUT", company),
    sites: (companyId?: string) => apiRequest<Site[]>(`${BASE}/settings/sites${qs({ company_id: companyId })}`),
    updateSite: (id: string, patch: { kind?: SiteKind; kind_confirmed?: boolean; project_code?: string | null; is_active?: boolean }) =>
      send<Site>(`/settings/sites/${id}`, "PUT", patch),
    thresholds: () => apiRequest<InsightThresholds>(`${BASE}/settings/thresholds`),
    updateThresholds: (patch: Partial<InsightThresholds>) => send<InsightThresholds>("/settings/thresholds", "PUT", patch),
    conversions: () => apiRequest<Conversion[]>(`${BASE}/settings/conversions`),
    saveConversion: (payload: { key: string; item_key?: string | null; site_id?: string | null; value: number; unit: string; note?: string | null }) =>
      send<Conversion>("/settings/conversions", "PUT", payload),
    deleteConversion: (id: string) => send<void>(`/settings/conversions/${id}`, "DELETE"),
    itemRules: () => apiRequest<ItemRule[]>(`${BASE}/settings/item-rules`),
    createItemRule: (rule: ItemRuleWrite) => send<ItemRule>("/settings/item-rules", "POST", rule),
    updateItemRule: (id: string, rule: ItemRuleWrite) => send<ItemRule>(`/settings/item-rules/${id}`, "PUT", rule),
    deleteItemRule: (id: string) => send<void>(`/settings/item-rules/${id}`, "DELETE"),
    items: () => apiRequest<SettingsItem[]>(`${BASE}/settings/items`),
    createItem: (item: SettingsItemWrite) => send<SettingsItem>("/settings/items", "POST", item),
    updateItem: (item: SettingsItemWrite) => send<SettingsItem>(`/settings/items/${item.key}`, "PUT", item),
    lexicon: () => apiRequest<LexiconEntry[]>(`${BASE}/settings/lexicon`),
    createLexicon: (entry: Omit<LexiconEntry, "id">) => send<LexiconEntry>("/settings/lexicon", "POST", entry),
    updateLexicon: (entry: Omit<LexiconEntry, "id">) => send<LexiconEntry>(`/settings/lexicon/${entry.token}`, "PUT", entry),
    decisions: (q?: string, includeRevoked = false) => apiRequest<DecisionRow[]>(`${BASE}/settings/decisions${qs({ q, include_revoked: includeRevoked || undefined })}`),
    revokeDecision: (id: string) => send<{ id: string; revoked_at: string }>(`/settings/decisions/${id}/revoke`, "POST"),
  },
};

/**
 * Probe for "is the module switched on?": the backend mounts the router only when VOLUME_REPORT_ENABLED, so when it is off
 * `/volume-reports/catalog` is a plain 404 (a signed-in user always gets 200 otherwise). There is no explicit flag in `/auth/me`.
 */
export async function probeVolumeReports(): Promise<boolean> {
  try {
    const response = await authorizedFetch(`${BASE}/catalog`);
    return response.ok;
  } catch {
    return false;
  }
}

export { API_BASE_URL };
