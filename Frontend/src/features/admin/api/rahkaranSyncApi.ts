import { apiRequest } from "@/shared/lib/apiClient";

/** Mirrors backend `app/features/rahkaran_backup_sync/schemas.py` (admin-only endpoints). */
export interface SyncRun {
  id: string;
  status: "running" | "restored" | "up_to_date" | "no_backups" | "failed" | string;
  started_at: string;
  finished_at: string | null;
  duration_ms: number | null;
  discovered_full: string | null;
  discovered_diff: string | null;
  selected_full: string | null;
  selected_diff: string | null;
  backup_timestamp: string | null; // YYYYMMDDHHMMSS, source local time
  downloaded_files: unknown[];
  error_message: string | null;
  restored_at: string | null;
}

export interface SyncConfig {
  enabled: boolean;
  server: string;
  share: string;
  root: string;
  full_interval_seconds: number;
  diff_interval_seconds: number;
  retry_interval_seconds: number;
}

export interface SyncStatus {
  latest_run: SyncRun | null;
  latest_successful_restore: SyncRun | null;
  latest_successful_check: SyncRun | null;
  config: SyncConfig;
  next_check_at: string | null;
  overdue: boolean;
  data_as_of: Record<string, string>;
}

export const rahkaranSyncApi = {
  status: () => apiRequest<SyncStatus>("/admin/rahkaran-backups/sync-status"),
  runs: (limit = 8) => apiRequest<SyncRun[]>(`/admin/rahkaran-backups/sync-runs?limit=${limit}`),
};
