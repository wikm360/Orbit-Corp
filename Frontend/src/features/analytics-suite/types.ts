export type SuiteModuleKey = "audit" | "evm-risk" | "revenue" | "fleet" | "costs" | "forecasting" | "portfolio";

export interface SuiteModuleMeta {
  key: SuiteModuleKey;
  href: string;
  title: string;
  shortTitle: string;
  phase: number;
  status: "active" | "planned";
  subtitle: string;
  methods: string[];
  deliverables: string[];
}

export interface SuiteReportRef {
  id: string;
  title: string;
  period_label: string;
  period_start: string;
  period_end: string;
  status: string;
}

export interface SuiteOverviewResponse {
  project_id: string;
  selected_report: SuiteReportRef | null;
  reports: SuiteReportRef[];
  coverage: {
    reports_processed: number;
    files: number;
    evm_rows: number;
    volume_lines: number;
    expense_rows: number;
    line_prices: number;
    raw_sheets: number;
  };
  modules: { key: SuiteModuleKey; phase: number; status: "active" | "planned"; title: string; subtitle: string }[];
}
