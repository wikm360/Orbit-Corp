/** Mirrors the backend contract of `app/features/volume_report` (see Backend/.agents/flows/volume-report.md). Quantities are decimal STRINGS. */

export type PeriodType = "week" | "month";
export type ReportStatus = "draft" | "processing" | "awaiting_user" | "needs_review" | "ready" | "published" | "failed";
export type SiteKind = "road" | "mining" | "other";

export interface Progress { step?: string; done?: number; total?: number; message?: string; agent_step?: number; max_steps?: number }

export interface ReportSummary {
  id: string;
  project_id: string;
  title: string;
  period_type: PeriodType;
  period_start: string;
  period_end: string;
  period_label: string;
  status: ReportStatus;
  progress: Progress;
  version: number;
  supersedes_id: string | null;
  published_at: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface ReportFileInfo {
  id: string; document_id: string | null; filename: string; company_id: string; status: "pending" | "parsed" | "failed"; error_message: string | null;
  kind?: FileKind; forecast_for?: ForecastFor; plan_start?: string | null; plan_end?: string | null; plan_month?: number | null;
}
export interface GateCause { code: string; count: number }
export interface CompanyNarrative {
  company_name?: string;
  raw_text: string;
  items: string[];
  updated_at?: string;
}
export interface ReportDetail extends Omit<ReportSummary, "created_at" | "updated_at"> {
  files: ReportFileInfo[];
  issues: GateCause[];
  narratives?: Record<string, CompanyNarrative>;
}

export interface ReportCreate { project_id: string; title: string; period_type: PeriodType; period_start: string; period_end: string; period_label: string }
/** Which period a forecast file is for: auto reads it from the titles / file name; this_period = the forecast of the report's own period
 *  (it only supplies PV); next_period = the plan of the period after it (next week's volumes). */
export type ForecastFor = "auto" | "this_period" | "next_period";
export interface FileSelection { document_id: string; company_id: string; kind?: FileKind; plan_month?: number; forecast_for?: ForecastFor }
/** period = a normal report file; monthly_plan = a volume forecast for a whole month, spread over the days of the next period;
 *  monthly_pv = a monthly PV plan per project, its share by days gives the PV of this report's own period. */
export type FileKind = "period" | "monthly_plan" | "monthly_pv";
/** Share of a monthly forecast that belongs to the next period: overlap_days / plan_days of the month. */
export interface PlanInfo {
  plan_start: string; plan_end: string; period_start: string; period_end: string; overlap_days: number; plan_days: number; period_days: number; factor: string;
}
export interface SelectedFile {
  id: string; document_id: string | null; filename: string; company_id: string; status: string; error_message?: string | null; suggested_company: string | null;
  kind?: FileKind; plan_month?: number | null; plan?: PlanInfo | null; suggested_kind?: FileKind; suggested_plan_month?: number | null;
}

export interface ProgressResponse { status: ReportStatus; progress: Progress; error_message: string | null }

export interface SheetLogEntry {
  sheet: string; visibility: string; kind: string; used: boolean; reason: string | null;
  site_name?: string; rows_total?: number; rows_nonzero?: number; rows_nonphysical?: number; evm_rows?: number; header_row?: number | null;
  layout_unknown?: boolean; basis?: "actual" | "planned"; continuation?: boolean;
}
export interface SourceWarning {
  code: string; sheet?: string; row?: number; found?: string[]; expected?: string[]; rows?: number;
  cells?: string[]; sample?: unknown; field?: string; label?: string; declared_total?: string; rows_sum?: string; count?: number;
}
/** What the run managed to read from one file, per basis (actual = this period, planned = forecast for the next). */
export interface SourceReads {
  income: { actual: number; planned: number };
  income_totals: { actual: number; planned: number };
  pv_plan?: number;
  forecast_period?: { start: string; end: string; is_this_period: boolean } | null;
  evm: { actual: { projects: number; has_total: boolean }; planned: { projects: number; has_total: boolean } };
}
/** What the platform decided about a forecast file: this = the forecast of the report's own period (PV only), next = next period's plan. */
export interface ForecastScope {
  scope: "this" | "next"; source: "override" | "title" | "filename" | "title+filename" | "ambiguous" | "mixed" | "unknown";
  title_period: { start: string; end: string } | null; filename_period: { start: string; end: string } | null;
}
export interface SourceInfo { reads?: SourceReads; kind?: FileKind; forecast_for?: ForecastFor; forecast?: ForecastScope | null; plan?: PlanInfo | null; id: string; filename: string; status: string; error_message: string | null; suggested_company: string | null; sheet_log: SheetLogEntry[]; warnings: SourceWarning[] }

export type ResultScope = "holding" | "company" | "site";
export interface ResultRow {
  scope: ResultScope; company_id: string | null; company: string | null; site_id: string | null; site: string | null;
  item_key: string; item: string; decimals: number; sort: number; qty: string; unit: string; n_lines: number; has_unconfirmed: boolean;
}
export type LineEffect =
  | "counted" | "supply_ignored" | "supply_only_not_counted" | "duplicate_ignored" | "excluded" | "unmatched" | "nonphysical"
  | "unit_mismatch" | "no_conversion" | "site_kind_mismatch" | "needs_input";
export interface LineRow {
  line_id: string; document_id: string | null; filename: string; sheet: string; row_no: number; site_id: string; site: string; company: string;
  description: string; unit: string; unit_norm: string; quantity: string; effect: LineEffect; item_key: string | null;
  output_qty: string | null; output_unit: string | null; note: string | null; unconfirmed: boolean; flags: Record<string, unknown>; basis?: "actual" | "planned";
}
export interface ResultsResponse { report_id: string; status: ReportStatus; group_by: ResultScope; rows: ResultRow[]; other?: LineRow[]; problems?: LineRow[]; nonphysical?: LineRow[] }

export interface PreviousReportInfo {
  id: string;
  title: string;
  period_label: string;
  period_start: string;
  period_end: string;
}

export interface PreviousActualsResponse {
  report_id: string;
  previous_report: PreviousReportInfo | null;
  rows: ResultRow[];
}

export interface AnalyticsPeriod { start: string; end: string; label: string }
export interface AnalyticsAchievement {
  company: string; site: string; item: string; unit: string;
  actual: string | null; planned: string | null; ach_pct: number | null;
  stale_plan: boolean; missing_actual: boolean;
}
export interface AnalyticsTrust {
  company_id: string; company: string; lines_total: number; lines_unmatched: number;
  unmatched_pct: number; open_questions: number; warnings: number; unconfirmed_sites: number; score: number;
}
export interface AnalyticsEvmPoint {
  period_end: string; pv: string | null; ev: string | null; ev_net: string | null; ac: string | null;
  cpi: number | null; spi: number | null; ev_is_period_income: boolean | null;
}
export interface AnalyticsEvmSeries { company: string; project: string; points: AnalyticsEvmPoint[] }
export interface AnalyticsExpenseSummary {
  company: string; company_id: string; site: string | null; site_id: string | null; headcount: number | null;
  cost_month: number | null; cost_project_to_date: number | null; cost_year_to_date: number | null;
  machines: number; machines_active: number; machines_broken: number; fleet_hours: number; cost: number; cost_to_value: number | null;
}
export interface AnalyticsResponse {
  period: AnalyticsPeriod; open_questions: number; trust: AnalyticsTrust[]; achievement: AnalyticsAchievement[];
  evm_series: AnalyticsEvmSeries[]; expenses: AnalyticsExpenseSummary[];
}
export interface ExpenseMachine { row_no: number; name: string | null; code: string | null; statuses: Record<string, number> | null; hours: number | null; unit_rate: number | null; cost: number | null; description: string | null }
export interface ExpenseItem { row_no: number; section: string; name: string; quantity: number | null; unit_price: number | null; cost: number | null }
export interface ExpenseLinePrice {
  filename: string; company: string; sheet_name: string; row_no: number; kind: "quantity" | "lump";
  description: string | null; unit: string | null; quantity: string | null;
  unit_price: string | null; base_total: string | null; adjusted_total: string | null;
}
export interface ExpenseSheet {
  filename: string; company: string; sheet_name: string; site: string | null; raw_site_name?: string | null;
  machines: ExpenseMachine[]; items: ExpenseItem[];
  labor: { headcount: number | null; cost: number | null } | null;
  totals: Record<string, number | null>; section_totals?: Record<string, number | null>;
}
export interface ExpensesResponse { period: Pick<AnalyticsPeriod, "start" | "end">; sheets: ExpenseSheet[]; line_prices?: ExpenseLinePrice[] }

export interface PlanVsActualRow {
  company: string | null; site: string | null; item_key: string; item: string; unit: string; decimals: number;
  planned: string | null; actual: string | null; variance: string; achievement_pct: string | null;
}
export interface PlanVsActual {
  /** this = the plan beside the actuals is the forecast of this very period (uploaded in this report); next = the older reading: last report's forecast vs these actuals + a plan for the period after. */
  plan_basis?: "this" | "next";
  report_id: string; group_by: ResultScope; rows: PlanVsActualRow[]; next_plan: ResultRow[]; plan_files?: (PlanInfo & { filename: string; company: string })[];
  previous_report: { id: string; title: string; period_label: string; period_start: string; period_end: string; adjacent: boolean } | null;
}

export interface CatalogItem {
  key: string; title_fa: string; description_fa: string; dimension: string; output_unit: string; decimals: number; is_rollup: boolean; rollup_of: string[]; mining_only: boolean;
}

export type Role = "supply" | "execute" | "combined" | "na";
export interface SourceLocation {
  filename: string;
  company?: string | null;
  site?: string | null;
  sheet?: string | null;
  section?: string | null;
  row_nos?: number[];
  n_lines?: number;
}
export interface ReviewGroup {
  group_key: string; description: string; unit: string; site_kind: SiteKind; n_lines: number; section_headings: string[]; tokens: string[];
  total_quantity: string; planned_quantity?: string; disposition: string | null; item_key: string | null; role: Role | null; exclude_reason: string | null;
  source: string | null; confirmed: boolean; reason: string | null; confidence: number | null; locations?: SourceLocation[];
}
export interface ConfirmItem {
  group_key: string; item_key?: string | null; exclude_reason?: string | null; disposition?: "unmatched" | "nonphysical" | null;
  role: Role; remember_scope: RememberScope;
}

export type RememberScope = "global" | "line";
export type QuestionKind = "choice" | "multi_choice" | "number" | "text" | "confirm_group";
export type QuestionStatus = "open" | "answered" | "skipped" | "superseded";
export interface QuestionOption { key: string; label: string }
export interface QuestionSpec {
  kind: QuestionKind; prompt: string; group_ids: string[]; options: QuestionOption[];
  number?: { param_key: string; unit: string; min: number; max: number } | null;
  remember_scopes?: RememberScope[]; default_remember?: RememberScope;
  system?: "site_kind" | "no_conversion" | "unit_mismatch" | "layout";
  site_id?: string; item_key?: string | null; sheet?: string; layout?: Record<string, unknown>;
  validation?: { rows: number; nonzero_rows: number; lines: number };
}
export interface Question {
  id: string; kind: QuestionKind; spec: QuestionSpec; group_keys: string[]; impact_score: number; status: QuestionStatus;
  answer: AnswerPayload | null; answered_at: string | null; created_at: string; locations?: SourceLocation[];
}
export interface AnswerPayload { choice_keys: string[]; number?: number | null; text?: string | null; remember_scope: RememberScope }

export interface Company { id: string; name: string; aliases: string[]; color?: string | null; logo_url?: string | null; is_active: boolean }
export interface Site { id: string; company_id: string; name: string; kind: SiteKind; kind_confirmed: boolean; project_code?: string | null; aliases: string[]; is_active: boolean }
export interface SiteSuggestion { site_id: string; site_name: string; method: "exact" | "paren" | "canonical" | "prefix"; score: number }
export interface SitePreviewEntry {
  company_id: string; company: string; name: string; name_norm: string; kind: string;
  suggestion: SiteSuggestion | null; override: string | null;
  sheets: { file_id: string; filename: string; sheet_name: string; basis: string; rows: number }[];
}
export interface SitePreview {
  report_id: string;
  companies: { company_id: string; company: string; entries: SitePreviewEntry[] }[];
  files_failed: { file_id: string; filename: string; error: string }[];
}
export interface SiteConfirmItem { company_id: string; name_norm: string; site_id: string | null }
export interface Conversion { id: string; key: string; item_key: string | null; site_id: string | null; value: string; unit: string; note: string | null }
export interface ItemRule {
  id: string; item_key: string | null; site_id: string | null; name: string; phrases: string[]; source_unit: string; factor: string;
  priority: number; note: string | null; is_active: boolean;
}
export interface ItemRuleWrite {
  item_key: string; site_id?: string | null; name: string; phrases: string[]; source_unit: string; factor: number;
  priority?: number; note?: string | null; is_active?: boolean;
}
export interface SettingsItem {
  id: string; key: string; title_fa: string; description_fa: string; dimension: string; output_unit: string; decimals: number; sort_order: number;
  is_rollup: boolean; rollup_of: string[]; mining_only: boolean; is_active: boolean;
}
export type SettingsItemWrite = Omit<SettingsItem, "id">;
export interface LexiconEntry { id: string; token: string; kind: "item_hint" | "role" | "hard_exclusion" | "noise"; phrases: string[]; is_active: boolean }
export interface DecisionRow {
  id: string; description: string; unit: string; site_kind: SiteKind; disposition: string; item_key: string | null; role: Role;
  exclude_reason: string | null; hits: number; source: string; confirmed_at: string | null; revoked_at: string | null; has_embedding: boolean;
}

/** `volume_table` artifact produced by the chat tool `get_volume_report`. */
export interface VolumeTableArtifact {
  type: "volume_table"; version: number; report_id: string; title: string; period: string;
  columns: string[]; rows: string[][]; unit_by_row: string[]; notes: string[];
}

export type ActivityKind = "info" | "step" | "success" | "warn" | "error" | "question";
export interface ActivityItem { id: number; attempt: number; phase: string; kind: ActivityKind; title: string; detail: Record<string, unknown>; created_at: string }
export interface ActivityResponse { status: ReportStatus; progress: Progress; items: ActivityItem[] }

/** EVM summary read from each file (`GET /{id}/evm`). Amounts are rial decimal strings; cpi/spi are null when an operand is missing. */
export interface EvmFigures {
  contract_amount: string | null; bcws: string | null; pv: string | null; ev: string | null; ev_net: string | null; ac: string | null;
  cpi: string | null; spi: string | null;
}
export type PvSource = "file" | "forecast_file" | "previous_report" | "forecast_income" | "previous_income" | "monthly_pv" | "manual";
/** Where the PV (and so the SPI) of a project comes from; everything else is read from the project's own report file. */
/** notes: pv_from_file (no forecast found, the file's own PV is used) · pv_missing · spi_extreme (SPI above 3: usually a placeholder PV). */
export interface EvmProject extends EvmFigures { project: string | null; filename: string; notes?: string[]; pv_source?: PvSource; pv_source_label?: string; pv_match?: "exact" | "fuzzy" | null; pv_share?: string | null; pv_auto?: string | null; pv_manual?: string | null }
export interface EvmTotal extends EvmFigures { projects: number }
/** Sum of the income sheets' totals blocks; a field is null unless every sheet printed it. */
export interface EvmIncome {
  sheets: number; statement_base: string | null; statement_coef: string | null; adjustment: string | null; income_total: string | null; cumulative: string | null;
}
export interface EvmHistoryPoint {
  report_id: string;
  period_label: string;
  period_start: string;
  period_end: string;
  ev: string | null;
  is_current?: boolean;
}

export interface EvmCompany {
  company_id: string; company: string; color?: string | null; logo_url?: string | null; projects: EvmProject[]; total: EvmTotal; income: EvmIncome | null;
  /** The "جمع" row the file itself printed (only when exactly one file of the company has it). */
  reported_total: (EvmFigures & { projects: number; project: string | null }) | null;
  ev_history?: EvmHistoryPoint[];
}
export interface EvmBasis { companies: EvmCompany[]; holding: EvmTotal | null }
export type PvMode = "auto" | "manual";
export interface PvEntry { company_id: string; project: string; pv: string | null }
/** A project the user removed from this report's EVM (it is in no total; it can be put back). */
export interface EvmExcluded { company_id: string; company: string; project: string }
export interface EvmResponse { report_id: string; pv_mode: PvMode; excluded?: EvmExcluded[]; pv_manual_unmatched?: PvEntry[]; actual: EvmBasis }

// ---- پایش سه‌سطحی (فاز ۱: GET /volume-reports/insights) -------------------------------------------------------

export type TrafficLight = "red" | "yellow" | "green" | null;

export interface InsightThresholds {
  spi_red_below: number; spi_yellow_below: number; cpi_red_below: number; cpi_yellow_below: number;
  bias_alert_pct: number; bias_streak_weeks: number; forecast_vs_realization_pct: number;
  machine_broken_share_pct: number; ev_weekly_drop_pct: number;
}

/** EvmTotal/EvmProject + چراغ‌راهنما و حاشیه سود علامت‌دار (EV − AC، ریاِل). */
export interface InsightsLevel extends EvmTotal { margin?: string | null; spi_status: TrafficLight; cpi_status: TrafficLight; margin_state: TrafficLight }
export interface InsightsProject extends EvmProject { margin?: string | null; spi_status: TrafficLight; cpi_status: TrafficLight; margin_state: TrafficLight }

export interface ForecastAccuracyPoint { company_id: string; company: string; project: string; period_end: string; forecast: string; actual: string; error_pct: number | null }
/** بایاس/MAE هفتگی پیش‌بینی شرکت در برابر واقعیت + فلگ «بایاس N هفته پیاپی». */
export interface ForecastAccuracy {
  weeks: number; weeks_measured: number; bias_pct: number | null; mae_pct: number | null;
  alert_streak_weeks: number | null; alert_streak_kind: "optimistic" | "pessimistic" | null; points: ForecastAccuracyPoint[];
}
export interface CauseNote { company?: string; text: string; category: string }
export interface CauseBoard { total: number; categories: Record<string, number>; pareto: { category: string; count: number }[]; notes: CauseNote[] }
export interface InsightsCompany {
  company_id: string; company: string; color?: string | null; logo_url?: string | null; total: InsightsLevel; projects: InsightsProject[];
  forecast_accuracy: ForecastAccuracy; causes: CauseBoard;
}
export interface InsightsTrendPoint { period_end: string; pv: string | null; ev: string | null; ev_net: string | null; ac: string | null; cpi: number | null; spi: number | null; ev_is_period_income: boolean | null }
export interface InsightsTrendSeries { company: string; project: string; points: InsightsTrendPoint[] }
export interface InsightsResponse {
  report: { id: string; title: string; period_label: string; period_start: string; period_end: string; status: string };
  thresholds: InsightThresholds;
  holding: InsightsLevel | null;
  companies: InsightsCompany[];
  trends: { weeks: number; series: InsightsTrendSeries[] };
}

// ---- بسته‌ی گزارش هفتگی خودکار (فاز ۱: PDF + XLSX + شناسنامه فایل‌ها) ----------------------------------------

export interface WeeklyPackFileSnapshot {
  file_id: string; filename: string; company: string; kind: string; kind_label: string; status: string;
  content_hash: string; received_at: string | null; received_at_fa: string; warning_count: number; warning_count_fa: string;
}
export interface WeeklyPackStatus {
  report_id: string;
  status: "not_generated" | "generating" | "ready" | "failed";
  trigger: "auto" | "manual" | null;
  generated_at: string | null;
  generated_at_fa: string | null;
  stale: boolean;
  has_pdf: boolean;
  has_xlsx: boolean;
  files_snapshot: WeeklyPackFileSnapshot[];
  error_message: string | null;
}
