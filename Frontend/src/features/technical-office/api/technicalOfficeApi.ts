import { apiRequest, authorizedFetch } from "@/shared/lib/apiClient";

import type {
  Contract,
  ContractDetail,
  ContractInput,
  ContractStatus,
  Income,
  IncomeInput,
  IncomeSummary,
  IncomeWorkflow,
  ImportReport,
  Page,
  Statement,
  StatementGroupPage,
  StatementInput,
  StatementSection,
  StatementType,
} from "../types";

export interface ContractFilters {
  q?: string;
  project_id?: string;
  province?: string;
  employer?: string;
  contractor_company?: string;
  status?: ContractStatus;
  limit?: number;
  offset?: number;
}

export type StatementOrderField = "created_at" | "statement_no" | "amount";
export type OrderDirection = "asc" | "desc";

export interface StatementFilters {
  contract_id?: string;
  type?: StatementType;
  section?: StatementSection;
  is_final?: boolean;
  q?: string;
  statement_no?: string;
  period?: string;
  amount?: string;
  contractor_approved?: boolean;
  consultant_approved?: boolean;
  employer_approved?: boolean;
  project?: string;
  contract_no?: string;
  company?: string;
  statement_count?: number;
  statements_amount?: string;
  order_by?: StatementOrderField;
  order?: OrderDirection;
  limit?: number;
  offset?: number;
}

export interface IncomeFilters {
  statement_id?: string;
  contract_id?: string;
  workflow_status?: IncomeWorkflow;
  q?: string;
  limit?: number;
  offset?: number;
}

function query(params: Record<string, unknown>): string {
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
  listContracts: (filters: ContractFilters = {}) =>
    apiRequest<Page<Contract>>(`/technical-office/contracts${query({ ...filters })}`),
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
  listStatements: (filters: StatementFilters = {}) =>
    apiRequest<Page<Statement>>(`/technical-office/statements${query({ ...filters })}`),
  /** Grouped view: contract rows with nested statements + whole-filtered-set summary. */
  listStatementsGrouped: (filters: StatementFilters = {}) =>
    apiRequest<StatementGroupPage>(`/technical-office/statements/grouped${query({ ...filters })}`),
  listContractStatements: (
    contractId: string,
    filters: Omit<StatementFilters, "contract_id" | "limit" | "offset"> = {},
  ) => apiRequest<Statement[]>(`/technical-office/contracts/${contractId}/statements${query({ ...filters })}`),
  createStatement: (contractId: string, input: StatementInput) =>
    apiRequest<Statement>(`/technical-office/contracts/${contractId}/statements`, { method: "POST", body: input }),
  updateStatement: (id: string, input: Partial<StatementInput>) =>
    apiRequest<Statement>(`/technical-office/statements/${id}`, { method: "PATCH", body: input }),
  deleteStatement: (id: string) =>
    apiRequest<void>(`/technical-office/statements/${id}`, { method: "DELETE" }),

  // --------------------------------------------------------------- incomes
  listIncomes: (filters: IncomeFilters = {}) =>
    apiRequest<Page<Income>>(`/technical-office/incomes${query({ ...filters })}`),
  listStatementIncomes: (statementId: string) =>
    apiRequest<Income[]>(`/technical-office/statements/${statementId}/incomes`),
  createIncome: (statementId: string, input: IncomeInput) =>
    apiRequest<Income>(`/technical-office/statements/${statementId}/incomes`, { method: "POST", body: input }),
  updateIncome: (id: string, input: Partial<IncomeInput>) =>
    apiRequest<Income>(`/technical-office/incomes/${id}`, { method: "PATCH", body: input }),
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
