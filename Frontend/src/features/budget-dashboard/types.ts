/** Types mirroring the backend `budget-dashboard` endpoint (app/features/budget_dashboard/schemas.py). */

export interface PnlMetrics {
  revenue_total: number;
  revenue_operating: number;
  revenue_non_operating: number;
  revenue_contract: number;
  revenue_asset_sales: number;
  revenue_other_operating: number;
  revenue_other: number;
  expense_total: number;
  expense_operating: number;
  expense_non_operating: number;
  expense_payroll: number;
  expense_depreciation: number;
  expense_subcontract: number;
  expense_financial: number;
  operating_profit: number;
  profit_before_tax: number;
}

export interface ExpenseNature {
  key: string;
  title: string;
  current: number;
  previous: number;
  budget: number | null;
}

export interface SalesMixSlice {
  key: string;
  title: string;
  current: number;
  previous: number;
  budget: number | null;
}

export interface Balances {
  bank: number;
  receivables_trade: number;
  receivables_other: number;
  receivables_party: number;
  payables: number;
}

export interface Ratios {
  payroll_to_operating_revenue: number | null;
  payroll_to_operating_revenue_with_subcontract: number | null;
  payroll_to_operating_revenue_without_subcontract: number | null;
  profit_margin: number | null;
  operating_margin: number | null;
  non_operating_revenue_share: number | null;
  non_operating_expense_share: number | null;
  receivables_to_payables_total: number | null;
  receivables_to_payables_trade: number | null;
}

export interface FiscalYearOption {
  fiscal_year: number;
  start_jalali: string | null;
  end_jalali: string | null;
  closing_state: string | null;
  voucher_count: number | null;
  is_current: boolean;
}

export interface BudgetDashboardResponse {
  fiscal_year: number;
  from_month: number;
  to_month: number;
  period_label: string;
  comparison_label: string;
  unit: string;
  data_as_of: Record<string, string>;
  current: PnlMetrics;
  previous: PnlMetrics;
  ratios_current: Ratios;
  ratios_previous: Ratios;
  balances_current: Balances;
  balances_previous: Balances;
  expense_natures: ExpenseNature[];
  sales_mix: SalesMixSlice[];
  average_headcount_current: number | null;
  average_headcount_previous: number | null;
  budget_factor: number | null;
  budget_version: BudgetVersionSummary | null;
  budget: PnlMetrics | null;
  budget_ratios: Ratios | null;
  budget_note: string;
}

export interface BudgetVersionSummary {
  id: string;
  fiscal_year: number;
  version_number: number;
  status: "draft" | "approved" | "revised" | "superseded";
  approval_date: string | null;
  source_filename: string;
  unit: string;
  annual_operating_revenue: number;
  uploaded_at: string;
  approved_at: string | null;
  validation: {
    checks?: Record<string, number>;
    source_rows?: Record<string, { sheet: string; row: number | null }>;
  };
}

export interface BudgetLine {
  category_key: string;
  title: string;
  annual_amount: number;
  source_sheet: string;
  source_row: number | null;
}

export interface BudgetVersion extends BudgetVersionSummary {
  lines: BudgetLine[];
}
