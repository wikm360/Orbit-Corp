import { apiRequest, authorizedFetch } from "@/shared/lib/apiClient";

import type {
  BulkWorkflowResult,
  Contract,
  ContractDetail,
  ContractFacets,
  ContractInput,
  ContractPage,
  Income,
  IncomeInput,
  IncomePage,
  IncomeSummary,
  ImportReport,
  Statement,
  StatementGroupPage,
  StatementInput,
  StatementPage,
} from "../types";

/** Query parameters of the three lists — one object feeds the table, its totals and the file exports. */
export type ListParams = Record<string, string | number | boolean | undefined | null>;

function query(params: ListParams): string {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  });
  const encoded = search.toString();
  return encoded ? `?${encoded}` : "";
}

/** A GET contract page plus its statements/incomes in one call (drill-down detail screen). */
export const technicalOfficeApi = {
  // ------------------------------------------------------------- contracts
  listContracts: (params: ListParams = {}) =>
    apiRequest<ContractPage>(`/technical-office/contracts${query(params)}`),
  contractFacets: () => apiRequest<ContractFacets>("/technical-office/contracts/facets"),
  getContract: (id: string) => apiRequest<ContractDetail>(`/technical-office/contracts/${id}`),
  createContract: (input: ContractInput) =>
    apiRequest<Contract>("/technical-office/contracts", { method: "POST", body: input }),
  updateContract: (id: string, input: Partial<ContractInput>) =>
    apiRequest<Contract>(`/technical-office/contracts/${id}`, { method: "PATCH", body: input }),
  deleteContract: (id: string) =>
    apiRequest<void>(`/technical-office/contracts/${id}`, { method: "DELETE" }),
  contractIncomeSummary: (id: string) =>
    apiRequest<IncomeSummary>(`/technical-office/contracts/${id}/income-summary`),

  // ------------------------------------------------------------ statements
  listStatements: (params: ListParams = {}) =>
    apiRequest<StatementPage>(`/technical-office/statements${query(params)}`),
  /** Grouped view: contract rows with nested statements + whole-filtered-set summary. */
  listStatementsGrouped: (params: ListParams = {}) =>
    apiRequest<StatementGroupPage>(`/technical-office/statements/grouped${query(params)}`),
  listContractStatements: (contractId: string, params: ListParams = {}) =>
    apiRequest<Statement[]>(`/technical-office/contracts/${contractId}/statements${query(params)}`),
  createStatement: (contractId: string, input: StatementInput) =>
    apiRequest<Statement>(`/technical-office/contracts/${contractId}/statements`, { method: "POST", body: input }),
  updateStatement: (id: string, input: Partial<StatementInput>) =>
    apiRequest<Statement>(`/technical-office/statements/${id}`, { method: "PATCH", body: input }),
  deleteStatement: (id: string) =>
    apiRequest<void>(`/technical-office/statements/${id}`, { method: "DELETE" }),

  // --------------------------------------------------------------- incomes
  listIncomes: (params: ListParams = {}) =>
    apiRequest<IncomePage>(`/technical-office/incomes${query(params)}`),
  bulkIncomeWorkflow: (incomeIds: string[], action: "finalize" | "unfinalize") =>
    apiRequest<BulkWorkflowResult>("/technical-office/incomes/bulk-workflow", { method: "POST", body: { income_ids: incomeIds, action } }),
  listStatementIncomes: (statementId: string) =>
    apiRequest<Income[]>(`/technical-office/statements/${statementId}/incomes`),
  createIncome: (statementId: string, input: IncomeInput) =>
    apiRequest<Income>(`/technical-office/statements/${statementId}/incomes`, { method: "POST", body: input }),
  updateIncome: (id: string, input: Partial<IncomeInput>) =>
    apiRequest<Income>(`/technical-office/incomes/${id}`, { method: "PATCH", body: input }),
  replaceIncomeAttachment: (id: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return apiRequest<Income>(`/technical-office/incomes/${id}/attachment`, { method: "PUT", formData });
  },
  deleteIncomeAttachment: (id: string) =>
    apiRequest<void>(`/technical-office/incomes/${id}/attachment`, { method: "DELETE" }),
  getIncomeAttachment: async (id: string): Promise<Blob> => {
    const response = await authorizedFetch(`/technical-office/incomes/${id}/attachment`);
    if (!response.ok) throw new Error(`دریافت پیوست ناموفق بود (${response.status})`);
    return response.blob();
  },
  deleteIncome: (id: string) => apiRequest<void>(`/technical-office/incomes/${id}`, { method: "DELETE" }),
  finalizeIncome: (id: string) =>
    apiRequest<Income>(`/technical-office/incomes/${id}/finalize`, { method: "POST" }),
  unfinalizeIncome: (id: string) =>
    apiRequest<Income>(`/technical-office/incomes/${id}/unfinalize`, { method: "POST" }),

  // ---------------------------------------------------------------- import
  importContracts: (file: File, dryRun: boolean) => importFile("/technical-office/import/contracts", file, dryRun),
  importStatements: (file: File, dryRun: boolean) =>
    importFile("/technical-office/import/statements", file, dryRun),
  importIncomes: (file: File, dryRun: boolean) =>
    importFile("/technical-office/import/incomes", file, dryRun),
};

async function importFile(path: string, file: File, dryRun: boolean): Promise<ImportReport> {
  const formData = new FormData();
  formData.append("file", file);
  return apiRequest<ImportReport>(`${path}?dry_run=${dryRun}`, { method: "POST", formData });
}

/** Probe: the module is reachable only when the backend mounts it (TECHNICAL_OFFICE_ENABLED). */
export async function probeTechnicalOffice(): Promise<boolean> {
  try {
    const response = await authorizedFetch("/technical-office/contracts?limit=1");
    return response.status !== 404;
  } catch {
    return false;
  }
}

/** Download an export of a list with exactly the filters/sort currently applied to its table. */
export function downloadListExport(kind: "contracts" | "statements" | "incomes", format: "csv" | "xlsx" | "pdf", params: ListParams, filename: string) {
  const { limit: _limit, offset: _offset, ...filters } = params;
  void _limit;
  void _offset;
  return downloadTechnicalOfficeFile(`/technical-office/${kind}/export${query({ ...filters, format })}`, filename);
}

/** Fetch a binary export (csv/xlsx) or the letter PDF and hand it to the browser as a download. */
export async function downloadTechnicalOfficeFile(path: string, filename: string): Promise<void> {
  const response = await authorizedFetch(path);
  if (!response.ok) throw new Error(`دانلود ناموفق بود (${response.status})`);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}
