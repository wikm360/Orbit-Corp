/** Mirrors `Backend/app/features/data_lab/service.py`. Money and quantities are exact decimal strings. */

export type FileStatus = "queued" | "processing" | "ready" | "failed";
export type Basis = "actual" | "planned";
export type CheckStatus = "reconciled" | "explained" | "mismatch" | "no_total";
export type BlockStatus = "extracted" | "ignored" | "unknown" | "failed";

export interface CellCounts {
  cells: number;
  extracted: number;
  ignored: number;
  unknown: number;
}

export interface FileStats {
  sheets?: number;
  cells?: CellCounts;
  expense_checks?: Partial<Record<CheckStatus, number>>;
  records?: Record<string, number>;
  sheet_status?: Record<string, number>;
}

export interface LabFile {
  id: string;
  filename: string;
  source: "upload" | "volume_report";
  company_id: string | null;
  company: string | null;
  period_start: string | null;
  period_end: string | null;
  /** Grouping key: Monday of the reporting week. */
  week: string | null;
  basis: Basis;
  status: FileStatus;
  error: string | null;
  size_bytes: number;
  stats: FileStats;
  created_at: string;
  processed_at: string | null;
}

export interface Reconciliation {
  status: CheckStatus;
  computed: string;
  declared: string | null;
  reason: string | null;
  components?: Record<string, string>;
}

export interface LabSheet {
  id: string;
  index: number;
  name: string;
  visibility: string;
  kind: string;
  status: BlockStatus;
  reason: string | null;
  project: string | null;
  basis: Basis;
  source: string;
  n_rows: number;
  n_cols: number;
  truncated: boolean;
  coverage: Partial<CellCounts>;
  reconciliation: Reconciliation | null;
  meta: { time_scale?: string; max_hours?: string; money_scale?: string };
  warnings: { code: string; detail: string }[];
  block_counts: Record<string, number>;
}

export interface FileDetail extends LabFile {
  sheets: LabSheet[];
}

export interface LabBlock {
  id: string;
  kind: string;
  status: BlockStatus;
  r0: number;
  c0: number;
  r1: number;
  c1: number;
  fingerprint: string | null;
  note: string | null;
  check: CheckStatus | "none";
  declared_total: string | null;
  computed_total: string | null;
}

export type Cell = string | number | boolean | null;

export interface SheetSource extends LabSheet {
  file_id: string;
  filename: string;
  grid: Cell[][];
  hidden_rows: number[];
  blocks: LabBlock[];
}

export interface LabRecord {
  id: string;
  row_no: number;
  col_from: number;
  col_to: number;
  basis: Basis;
  block_id: string | null;
  flags: string[];
  [field: string]: string | number | string[] | null;
}

export interface SheetRecords {
  sheet_id: string;
  datasets: Partial<Record<string, LabRecord[]>>;
}

export interface CoveragePeriod extends CellCounts {
  week: string | null;
  period_start: string | null;
  period_end: string | null;
  company: string | null;
  company_id: string | null;
  files: number;
  failed_files: number;
  sheets: number;
  reconciled: number;
  explained: number;
  mismatch: number;
  no_total: number;
}

export interface CoverageProblem {
  sheet_id: string;
  file_id: string;
  filename: string;
  sheet: string;
  period_start: string | null;
  company: string | null;
  project: string | null;
  kind: string;
  status: BlockStatus;
  check: CheckStatus | null;
  reason: string | null;
}

export interface Coverage {
  periods: CoveragePeriod[];
  problems: CoverageProblem[];
}

export interface UploadItem {
  filename: string;
  status: "accepted" | "duplicate" | "rejected";
  error: string | null;
  id: string | null;
}

export interface LabStatus {
  enabled: boolean;
  can_analyze: boolean;
}
