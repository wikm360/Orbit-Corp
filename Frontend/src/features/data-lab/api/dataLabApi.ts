import { apiRequest, uploadRequest } from "@/shared/lib/apiClient";

import type { Coverage, FileDetail, LabFile, LabStatus, SheetRecords, SheetSource, UploadItem } from "../types";

const BASE = "/data-lab";

export const dataLabApi = {
  status: () => apiRequest<LabStatus>(`${BASE}/status`),
  coverage: () => apiRequest<Coverage>(`${BASE}/coverage`),
  files: () => apiRequest<{ total: number; items: LabFile[] }>(`${BASE}/files?limit=1000`),
  file: (id: string) => apiRequest<FileDetail>(`${BASE}/files/${id}`),
  companies: () => apiRequest<{ id: string; name: string }[]>(`${BASE}/companies`),
  upload: (files: File[], extra: { company?: string; period_start?: string; period_end?: string }, onProgress?: (fraction: number) => void) => {
    const form = new FormData();
    for (const file of files) form.append("files", file);
    for (const [key, value] of Object.entries(extra)) if (value) form.append(key, value);
    return uploadRequest<{ items: UploadItem[] }>(`${BASE}/files`, form, onProgress);
  },
  importVolumeReports: () => apiRequest<{ queued: number; existing: number; skipped: number }>(`${BASE}/files/import-volume-reports`, { method: "POST" }),
  updateFile: (id: string, body: { company?: string; period_start?: string; period_end?: string }) =>
    apiRequest<FileDetail>(`${BASE}/files/${id}`, { method: "PATCH", body }),
  reprocess: (id: string) => apiRequest<{ id: string; status: string }>(`${BASE}/files/${id}/reprocess`, { method: "POST" }),
  remove: (id: string) => apiRequest<void>(`${BASE}/files/${id}`, { method: "DELETE" }),
  source: (sheetId: string) => apiRequest<SheetSource>(`${BASE}/sheets/${sheetId}/source`),
  records: (sheetId: string) => apiRequest<SheetRecords>(`${BASE}/sheets/${sheetId}/records`),
};
