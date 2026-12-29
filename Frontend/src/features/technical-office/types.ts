/** Types of the technical-office module (contracts → statements → income registrations). */

export type ContractStatus = "active" | "closed" | "cancelled";
export type StatementType = "وضعیت" | "تعدیل" | "مابه‌التفاوت";
export type StatementSection = "پسماند" | "AR2" | "خرید(کالا)" | "اجرا" | "مهندسی" | "مین روبی";
export type IncomeWorkflow = "draft" | "final";

export interface Contract {
  id: string;
  contract_no: string;
  contractor_company: string;
  display_name: string;
  project_id?: string | null;
  project_name?: string | null;
  name?: string | null;
  province?: string | null;
  discipline?: string | null;
  executive_field?: string | null;
  contract_date?: string | null;
  amount?: string | null;
  employer?: string | null;
  duration_months?: number | null;
  supervisor?: string | null;
  plan_code?: string | null;
  status: ContractStatus;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface ContractDetail extends Contract {
  statement_count: number;
  final_gross_total: string;
  final_net_total: string;
}

export interface Statement {
  id: string;
  contract_id: string;
  type: StatementType;
  section: StatementSection | null;
  statement_no: string;
  period_from?: string | null;
  period_to?: string | null;
  amount: string;
  is_final: boolean;
  contractor_approved: boolean;
  contractor_approved_at?: string | null;
  consultant_approved: boolean;
  consultant_approved_at?: string | null;
  employer_approved: boolean;
  employer_approved_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  contract_no?: string | null;
  contract_display_name?: string | null;
  contractor_company?: string | null;
  project_name?: string | null;
}

export interface StatementTypeTotal {
  type: StatementType;
  count: number;
  amount: string;
  final_count: number;
  final_amount: string;
}

/** Aggregates over the ENTIRE filtered set — independent of pagination (page-end totals). */
export interface StatementsSummary {
  total_count: number;
  total_amount: string;
  final_count: number;
  final_amount: string;
  non_final_count: number;
  non_final_amount: string;
  by_type: StatementTypeTotal[];
}

/** One contract row of the grouped statements view, with its matching statements nested. */
export interface StatementGroup {
  contract: Contract;
  statement_count: number;
  statements_amount: string;
  statements: Statement[];
}

export interface StatementGroupPage {
  items: StatementGroup[];
  total: number; // contract rows, not statements
  summary: StatementsSummary;
}

export interface Income {
  id: string;
  statement_id: string;
  letter_no?: string | null;
  letter_date?: string | null;
  gross_amount: string;
  insurance_rate: string;
  insurance_amount: string;
  goodwork_rate: string;
  goodwork_amount: string;
  commitment_rate: string;
  commitment_amount: string;
  advance_amount: string;
  net_paid_amount: string;
  vat_rate: string;
  vat_amount: string;
  net_receivable_amount: string;
  cumulative_gross_before: string;
  workflow_status: IncomeWorkflow;
  attachment_name?: string | null;
  attachment_content_type?: string | null;
  attachment_size?: number | null;
  created_at?: string | null;
  updated_at?: string | null;
  statement_type?: StatementType | null;
  statement_no?: string | null;
  statement_period_from?: string | null;
  statement_period_to?: string | null;
  contract_id?: string | null;
  contract_no?: string | null;
  contract_display_name?: string | null;
  contractor_company?: string | null;
  project_name?: string | null;
}

export interface Page<T> {
  items: T[];
  total: number;
}

/** Totals over the ENTIRE filtered set of a list (not just the visible page). */
export interface ContractsSummary {
  total_count: number;
  active_count: number;
  closed_count: number;
  cancelled_count: number;
  amount_total: string;
}

export interface ContractPage extends Page<Contract> {
  summary?: ContractsSummary | null;
}

export interface StatementPage extends Page<Statement> {
  summary?: StatementsSummary | null;
}

export interface IncomePage extends Page<Income> {
  summary?: IncomeSummary | null;
}

export interface ContractFacets {
  provinces: string[];
  employers: string[];
  contractor_companies: string[];
  disciplines: string[];
  executive_fields: string[];
  supervisors: string[];
}

export type ApprovalStage = "contractor" | "consultant" | "employer";

export interface BulkWorkflowResult {
  updated: number;
  missing: string[];
}

/** The same income totals for one statement type (وضعیت / تعدیل / مابه‌التفاوت). */
export interface IncomeTypeSummary {
  type: StatementType;
  total_count: number;
  draft_count: number;
  final_count: number;
  gross_total: string;
  final_gross_total?: string;
  net_receivable_total: string;
  final_net_receivable_total: string;
}

export interface IncomeSummary {
  total_count: number;
  draft_count: number;
  final_count: number;
  gross_total: string;
  final_gross_total?: string;
  net_receivable_total: string;
  final_net_receivable_total: string;
  /** Present on the global income list only. */
  by_type?: IncomeTypeSummary[];
}

export interface ProjectMatch {
  row: number;
  project_name: string;
  matched_project_id?: string | null;
  matched_project_name?: string | null;
  similarity: number;
  confidence: "confident" | "suspicious" | "unsure";
}

export interface ImportReport {
  dry_run: boolean;
  new_count: number;
  duplicate_count: number;
  error_count: number;
  errors: { row: number; error: string }[];
  project_matches: ProjectMatch[];
}

export interface ContractInput {
  contract_no: string;
  contractor_company: string;
  project_id?: string | null;
  project_name?: string | null;
  name?: string | null;
  province?: string | null;
  discipline?: string | null;
  executive_field?: string | null;
  contract_date?: string | null;
  amount?: string | null;
  employer?: string | null;
  duration_months?: number | null;
  supervisor?: string | null;
  plan_code?: string | null;
  status?: ContractStatus;
}

export interface StatementInput {
  type: StatementType;
  section: StatementSection | null;
  statement_no: string;
  amount: string;
  period_from?: string | null;
  period_to?: string | null;
  is_final?: boolean;
  contractor_approved?: boolean;
  contractor_approved_at?: string | null;
  consultant_approved?: boolean;
  consultant_approved_at?: string | null;
  employer_approved?: boolean;
  employer_approved_at?: string | null;
}

export interface IncomeInput {
  gross_amount: string;
  letter_no?: string | null;
  letter_date?: string | null;
  insurance_rate?: string;
  insurance_amount?: string | null;
  goodwork_rate?: string;
  goodwork_amount?: string | null;
  commitment_rate?: string;
  commitment_amount?: string | null;
  advance_amount?: string;
  vat_rate?: string;
  vat_amount?: string | null;
}
