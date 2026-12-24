/** انواع ماژول «هزینه‌های روزانه» — قرارداد با بک‌اند `/api/v1/daily-expenses` (app/features/daily_expenses/schemas.py). */

export type BatchStatus = "draft" | "analyzing" | "analyzed" | "processing" | "ready" | "failed" | "cancelled";
export type JobKind = "analyze" | "run";
export type JobStateName = "running" | "done" | "failed" | "cancelled";

/** هشدار سطح سند؛ فیلدهای اضافه بسته به `code` متفاوت است (ignored_fragments، voucher_date_not_latest، …). */
export interface BatchWarning {
  code: string;
  fragments?: string[];
  numbers?: string[];
  entries?: number[];
  voucher_date?: string;
  latest?: string;
}

export interface LastRun {
  line_count: number;
  debit_total: string;
  credit_total: string;
  balanced: boolean;
}

export interface Clip {
  seq: number;
  kind: "text" | "voice" | "edit";
  chars: number;
  duration_seconds?: number;
}

export interface Batch {
  id: string;
  status: BatchStatus;
  transcript: string;
  clips: Clip[];
  default_project_name: string | null;
  voucher_date: string | null;
  sub_number: string | null;
  header_description: string | null;
  overrides: string[];
  input_total: string;
  warnings: BatchWarning[];
  entry_count: number;
  line_count: number;
  job_type: JobKind | null;
  job_state: JobStateName | null;
  job_progress: number;
  job_stage: string | null;
  cancel_requested: boolean;
  last_run: LastRun | null;
  created_by: string | null;
  created_at: string;
}

export type PersonSource = "alias" | "exact" | "fuzzy" | "list" | "skeleton" | "evidence" | "agent" | "project" | "llm" | "manual" | "unmatched";

export interface ProjectCandidate {
  code: string;
  title: string;
}

export interface Entry {
  id: string;
  entry_no: number;
  source_text: string | null;
  payee_name: string | null;
  project_name: string | null;
  project_code: string | null;
  category_text: string | null;
  items: string[];
  vendor: string | null;
  /** حساب راهکاران برای فروشگاه/مهر فاکتور؛ سطح ۵ قلم بدهکار (اولویت با «در وجه») */
  vendor_code: string | null;
  vendor_matched_name: string | null;
  invoice_count: number;
  invoice_number: string | null;
  amount: string | null;
  amount_text: string | null;
  entry_date: string | null;
  date_text: string | null;
  doc_number: string | null;
  expense_moein: string | null;
  expense_source: "alias" | "llm" | "history" | "manual" | null;
  level4_code: string | null;
  matched_name: string | null;
  match_source: PersonSource | null;
  suggested_level4_code: string | null;
  suggested_name: string | null;
  suggested_project_code: string | null;
  suggested_project_name: string | null;
  description: string | null;
  flags: string[];
  project_candidates: ProjectCandidate[];
  confirmed: boolean;
}

export interface Line {
  id: string;
  entry_id: string | null;
  line_no: number;
  side: "debit" | "credit";
  moein_code: string;
  level4_code: string | null;
  level5_code: string | null;
  debit: string;
  credit: string;
  description: string;
  flags: string[];
  decision_trace: Record<string, unknown>;
}

export interface BatchDetail extends Batch {
  entries: Entry[];
  lines: Line[];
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
  job_type: JobKind | null;
  job_state: JobStateName | null;
  progress: number;
  stage: string | null;
  cancel_requested: boolean;
  status: BatchStatus;
  last_run: LastRun | null;
  events: JobEvent[];
}

export interface ExpenseMoein {
  sl_code: string;
  title: string;
  short_label: string;
  l5_kind: "person" | "equipment";
  enabled: boolean;
}

/** فقط فیلدهای تغییرکرده فرستاده می‌شود: ارسال `level4_code` یعنی «دستی و تأییدشده»، پس نباید بی‌دلیل برود. */
export interface EntryUpdate {
  payee_name?: string | null;
  project_name?: string | null;
  project_code?: string | null;
  category_text?: string | null;
  items?: string[];
  vendor?: string | null;
  vendor_code?: string | null;
  vendor_matched_name?: string | null;
  confirm_vendor?: boolean;
  remember_vendor?: boolean;
  invoice_count?: number;
  invoice_number?: string | null;
  amount?: string;
  entry_date?: string;
  doc_number?: string | null;
  expense_moein?: string;
  remember_category?: boolean;
  level4_code?: string;
  matched_name?: string | null;
  description?: string | null;
  accept_suggestion?: boolean;
  accept_project_suggestion?: boolean;
  confirm_match?: boolean;
}

export interface BatchUpdate {
  transcript?: string;
  default_project_name?: string | null;
  /** null = برگرداندن فیلد مشتق به محاسبهٔ خودکار */
  voucher_date?: string | null;
  sub_number?: string | null;
  header_description?: string | null;
}

export interface VoiceResult {
  batch: Batch;
  added_text: string;
}

export interface AliasRead {
  id: string;
  alias_norm: string;
  level4_code: string;
  person_name: string;
}

export interface ExportCheck {
  lineCount: number;
  debitTotal: string;
  creditTotal: string;
  balanced: boolean;
}
