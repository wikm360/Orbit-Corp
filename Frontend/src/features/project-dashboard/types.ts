/** Types mirroring the backend `project-dashboard` endpoints (app/features/project_dashboard/schemas.py). Amounts are Rial. */

export interface ProjectMonth {
  fiscal_month: number; // 1 = مهر … 12 = شهریور
  revenue: number;
  cost: number;
}

export interface ProjectFigures {
  revenue: number; // 4110
  cost: number; // 1117 + 5111 + 5112 + 6113 + 6112
  gross_profit: number;
  margin: number | null; // gross profit ÷ revenue
}

export interface ProjectSummary extends ProjectFigures {
  code: string;
  name: string;
  revenue_share: number | null;
  months: ProjectMonth[];
}

export interface ReconciliationLine {
  key: string;
  title: string;
  revenue: number;
  cost: number;
}

export interface ProjectTotals extends ProjectFigures {
  project_count: number;
  profitable_count: number;
  loss_count: number;
}

export interface ProjectOverview {
  fiscal_year: number;
  from_month: number;
  to_month: number;
  period_label: string;
  data_as_of: Record<string, string>;
  projects: ProjectSummary[];
  reconciliation: ReconciliationLine[];
  totals: ProjectTotals;
  admin_expense: number;
  note: string;
}

export interface ProjectNature {
  key: string;
  title: string;
  amount: number;
  share: number | null;
}

export interface ProjectYear extends ProjectFigures {
  fiscal_year: number;
}

export interface ProjectDetail {
  code: string;
  name: string;
  fiscal_year: number;
  from_month: number;
  to_month: number;
  period_label: string;
  data_as_of: Record<string, string>;
  period: ProjectFigures;
  revenue_share: number | null;
  months: ProjectMonth[];
  natures: ProjectNature[];
  years: ProjectYear[];
  lifetime: ProjectFigures;
}

export type DocumentKind = "all" | "revenue" | "cost";
export type DocumentSort = "date" | "amount";

/** One ledger line (row of a voucher) of the project's revenue / operating cost — `GET /project-dashboard/{code}/documents`. */
export interface ProjectDocumentLine {
  voucher_id: number | null;
  voucher_number: string;
  date: string; // Jalali, 1405/08/30
  voucher_state: string; // موقت / بررسی‌شده / قطعی
  voucher_type: string;
  created_by: string;
  kind: "revenue" | "cost";
  gl_code: string;
  account_code: string;
  account_title: string;
  category: string;
  counterparty: string;
  equipment: string;
  expense_item: string;
  description: string;
  amount: number; // Rial; revenue = credit − debit, cost = debit − credit (reversal < 0)
}

export interface ProjectDocuments {
  code: string;
  fiscal_year: number;
  from_month: number;
  to_month: number;
  kind: DocumentKind;
  query: string;
  sort: DocumentSort;
  offset: number;
  limit: number;
  total_count: number;
  has_more: boolean;
  total_revenue: number;
  total_cost: number;
  items: ProjectDocumentLine[];
  note: string;
}
