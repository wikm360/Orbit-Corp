import { apiRequest, authorizedFetch } from "@/shared/lib/apiClient";

import type { AliasRead, Batch, BatchDetail, JobState, ProjectCode, RowUpdate } from "../types";

/** با فلگ خاموش کل router ثبت نمی‌شود → 404؛ این فقط برای آیتم سایدبار است (دسترسی مالی جدا کنترل می‌شود). */
export async function probeDailyPayments(): Promise<boolean> {
  try {
    const response = await authorizedFetch("/daily-payments/settings/project-codes");
    return response.status !== 404;
  } catch {
    return false;
  }
}

async function uploadFile(path: string, file: File): Promise<BatchDetail> {
  const formData = new FormData();
  formData.append("file", file);
  return apiRequest<BatchDetail>(path, { method: "POST", formData });
}

export async function downloadVoucherFile(batchId: string): Promise<{ lineCount: number; debitTotal: string; totalsMatch: boolean }> {
  const response = await authorizedFetch(`/daily-payments/${batchId}/export?format=xlsx`);
  if (!response.ok) throw new Error(`دانلود ناموفق بود (${response.status})`);
  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const utf8Match = /filename\*=UTF-8''([^;]+)/.exec(disposition);
  const encodedName = utf8Match?.[1];
  const filename = encodedName ? decodeURIComponent(encodedName) : `rahkaran-voucher-dp-${batchId.slice(0, 8)}.xlsx`;
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
  return {
    lineCount: Number(response.headers.get("X-Line-Count") ?? 0),
    debitTotal: response.headers.get("X-Debit-Total") ?? "0",
    totalsMatch: response.headers.get("X-Totals-Match") === "true",
  };
}

export const dailyPaymentsApi = {
  upload: (file: File) => uploadFile("/daily-payments", file),
  list: () => apiRequest<{ items: Batch[]; total: number }>("/daily-payments"),
  get: (id: string) => apiRequest<BatchDetail>(`/daily-payments/${id}`),
  /** شروع job پس‌زمینه — پاسخ فوری است؛ پیشرفت با `job` پول می‌شود (مقاوم به رفرش صفحه). */
  preview: (id: string) => apiRequest<JobState>(`/daily-payments/${id}/preview`, { method: "POST" }),
  run: (id: string) => apiRequest<JobState>(`/daily-payments/${id}/run`, { method: "POST" }),
  job: (id: string, afterSeq = 0) => apiRequest<JobState>(`/daily-payments/${id}/job?after_seq=${afterSeq}`),
  cancel: (id: string) => apiRequest<JobState>(`/daily-payments/${id}/cancel`, { method: "POST" }),
  updateRow: (batchId: string, rowId: string, input: RowUpdate) =>
    apiRequest<never>(`/daily-payments/${batchId}/rows/${rowId}`, { method: "PUT", body: input }),
  saveAlias: (batchId: string, input: { alias: string; level4_code: string; person_name: string }) =>
    apiRequest<AliasRead>(`/daily-payments/${batchId}/aliases`, { method: "POST", body: input }),
  listProjectCodes: () => apiRequest<ProjectCode[]>("/daily-payments/settings/project-codes"),
  createProjectCode: (input: { project_name: string; code: string; enabled?: boolean }) =>
    apiRequest<ProjectCode>("/daily-payments/settings/project-codes", { method: "POST", body: input }),
  updateProjectCode: (id: string, input: { code?: string; enabled?: boolean }) =>
    apiRequest<ProjectCode>(`/daily-payments/settings/project-codes/${id}`, { method: "PUT", body: input }),
};
