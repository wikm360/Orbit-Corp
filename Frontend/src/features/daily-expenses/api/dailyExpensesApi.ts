import { apiRequest, authorizedFetch } from "@/shared/lib/apiClient";

import type { AliasRead, Batch, BatchDetail, BatchUpdate, Entry, EntryUpdate, ExpenseMoein, ExportCheck, JobState, VoiceResult } from "../types";

/** با فلگ خاموش کل router ثبت نمی‌شود → 404؛ این فقط برای آیتم سایدبار است (دسترسی با permission پرداختی‌ها کنترل می‌شود). */
export async function probeDailyExpenses(): Promise<boolean> {
  try {
    const response = await authorizedFetch("/daily-expenses/settings/moeins");
    return response.status !== 404;
  } catch {
    return false;
  }
}

export async function downloadVoucherFile(batchId: string): Promise<ExportCheck> {
  const response = await authorizedFetch(`/daily-expenses/${batchId}/export`);
  if (!response.ok) throw new Error(`دانلود ناموفق بود (${response.status})`);
  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const utf8Match = /filename\*=UTF-8''([^;]+)/.exec(disposition);
  const encodedName = utf8Match?.[1];
  const filename = encodedName ? decodeURIComponent(encodedName) : `rahkaran-voucher-de-${batchId.slice(0, 8)}.xlsx`;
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
    creditTotal: response.headers.get("X-Credit-Total") ?? "0",
    balanced: response.headers.get("X-Balanced") === "true",
  };
}

export const dailyExpensesApi = {
  create: (input: { transcript?: string; default_project_name?: string | null }) =>
    apiRequest<BatchDetail>("/daily-expenses", { method: "POST", body: input }),
  list: () => apiRequest<{ items: Batch[]; total: number }>("/daily-expenses"),
  get: (id: string) => apiRequest<BatchDetail>(`/daily-expenses/${id}`),
  update: (id: string, input: BatchUpdate) => apiRequest<BatchDetail>(`/daily-expenses/${id}`, { method: "PUT", body: input }),
  /** کلیپ ۱۶kHz تک‌کاناله؛ سرور با STT مشترک چت رونویسی و به رونوشت اضافه می‌کند. */
  addVoice: (id: string, wav: Blob, durationSeconds: number) => {
    const formData = new FormData();
    formData.append("file", wav, "voice.wav");
    formData.append("duration_seconds", String(durationSeconds));
    return apiRequest<VoiceResult>(`/daily-expenses/${id}/voice`, { method: "POST", formData });
  },
  /** شروع job پس‌زمینه — پاسخ فوری است؛ پیشرفت با `job` پول می‌شود (مقاوم به رفرش صفحه). */
  analyze: (id: string) => apiRequest<JobState>(`/daily-expenses/${id}/analyze`, { method: "POST" }),
  run: (id: string) => apiRequest<JobState>(`/daily-expenses/${id}/run`, { method: "POST" }),
  job: (id: string, afterSeq = 0) => apiRequest<JobState>(`/daily-expenses/${id}/job?after_seq=${afterSeq}`),
  cancel: (id: string) => apiRequest<JobState>(`/daily-expenses/${id}/cancel`, { method: "POST" }),
  updateEntry: (batchId: string, entryId: string, input: EntryUpdate) =>
    apiRequest<Entry>(`/daily-expenses/${batchId}/entries/${entryId}`, { method: "PUT", body: input }),
  deleteEntry: (batchId: string, entryId: string) => apiRequest<void>(`/daily-expenses/${batchId}/entries/${entryId}`, { method: "DELETE" }),
  saveAlias: (input: { alias: string; level4_code: string; person_name: string }) =>
    apiRequest<AliasRead>("/daily-expenses/aliases", { method: "POST", body: input }),
  moeins: () => apiRequest<ExpenseMoein[]>("/daily-expenses/settings/moeins"),
};
