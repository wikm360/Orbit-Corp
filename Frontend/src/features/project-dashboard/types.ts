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
