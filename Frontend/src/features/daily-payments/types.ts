/** انواع ماژول «پرداختی‌های روزانه» — قرارداد با بک‌اند `/api/v1/daily-payments` (schemas.py). */

export type BatchStatus = "draft" | "processing" | "ready" | "failed";

export type MatchSource = "alias" | "exact" | "fuzzy" | "llm" | "manual" | "unmatched";

export interface Batch {
  id: string;
  status: BatchStatus;
  filename: string;
  input_total: string;
  file_total: string | null;
  warnings: { code: string; batch_id?: string; input_total?: string; file_total?: string }[];
  row_count: number;
  line_count: number;
  job_type: "preview" | "run" | null;
  job_state: "running" | "done" | "failed" | "cancelled" | null;
  job_progress: number;
  job_stage: string | null;
  cancel_requested: boolean;
  last_run: { line_count: number; debit_total: string; totals_match: boolean } | null;
  created_by: string | null;
  created_at: string;
}

export interface JobEvent {
  seq: number;
  level: "info" | "warn" | "error";
  message: string;
  detail: Record<string, unknown>;
  created_at: string;
}

export interface JobState {
  batch_id: string;
  job_type: "preview" | "run" | null;
  job_state: "running" | "done" | "failed" | "cancelled" | null;
  progress: number;
  stage: string | null;
  cancel_requested: boolean;
  status: BatchStatus;
  last_run: { line_count: number; debit_total: string; totals_match: boolean } | null;
  events: JobEvent[];
}

export interface DpRow {
  id: string;
  row_no: number;
  sheet_name: string;
  raw_name: string;
  project_name: string;
  voucher_date: string;
  amount: string;
  deposited: string | null;
  level4_code: string | null;
  matched_name: string | null;
  match_source: MatchSource | null;
  suggested_level4_code: string | null;
  suggested_name: string | null;
  sheba: string | null;
  description: string | null;
  flags: string[];
  confirmed: boolean;
  project_code: string | null;
  /** نامزدهای کد پروژه وقتی نام پروژه مبهم/فقط پیشنهادی است (بک‌اند: dp_rows.project_candidates). */
  project_candidates: ProjectCandidate[];
}

export interface ProjectCandidate {
  code: string;
  title: string;
  tier?: number;
  score?: number;
  activity?: number;
}

export interface DpLine {
  id: string;
  row_id: string;
  line_no: number;
  moein_code: string;
  level4_code: string | null;
  level5_code: string | null;
  debit: string;
  description: string;
  sheba: string | null;
  flags: string[];
  decision_trace: Record<string, unknown>;
}

export interface BatchDetail extends Batch {
  rows: DpRow[];
  lines: DpLine[];
}

export interface PreviewResponse {
  batch_id: string;
  status: string;
  rows: DpRow[];
}

export interface RowUpdate {
  level4_code?: string | null;
  matched_name?: string | null;
  sheba?: string | null;
  description?: string | null;
  accept_suggestion?: boolean;
  confirm_match?: boolean;
}

export interface RunResult {
  batch_id: string;
  status: string;
  line_count: number;
  debit_total: string;
  totals_match: boolean;
}

export interface ProjectCode {
  id: string;
  project_name_norm: string;
  code: string;
  enabled: boolean;
  /** manual = ثبت کاربر · seed = داده‌ی اولیه · auto = پیداشده توسط تطبیق خودکار (قابل مرور) */
  source: "manual" | "seed" | "auto";
  matched_title: string | null;
}

export interface AliasRead {
  id: string;
  alias_norm: string;
  level4_code: string;
  person_name: string;
  hit_count: number;
}
