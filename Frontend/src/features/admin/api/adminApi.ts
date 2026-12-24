import { apiRequest, authorizedFetch, parseErrorMessage } from "@/shared/lib/apiClient";
import { Document } from "@/features/documents/types";
import { User } from "@/shared/types";
import { workspaceApi } from "@/shared/lib/workspaceApi";

export const adminApi = {
  listUsers: workspaceApi.users,
  listTeams: workspaceApi.allTeams,
  createTeam: workspaceApi.createTeam,
  teamMembers: workspaceApi.teamMembers,
  assignUserToTeam: workspaceApi.addTeamMember,
  removeUserFromTeam: workspaceApi.removeTeamMember,
  setUserRole: workspaceApi.updateUserRole,
  setAccountingAccess: workspaceApi.setAccountingAccess,
  setTechnicalOfficeAccess: workspaceApi.setTechnicalOfficeAccess,
  setDailyPaymentsAccess: workspaceApi.setDailyPaymentsAccess,
  setBudgetManagementAccess: workspaceApi.setBudgetManagementAccess,
  setWorkspaceAccess: workspaceApi.setWorkspaceAccess,
  capabilities: workspaceApi.capabilities,
  setUserCapability: workspaceApi.setUserCapability,
  projects: workspaceApi.adminProjects,
  setProjectPrivacy: workspaceApi.setProjectPrivacy,
  userGrants: workspaceApi.userGrants,
  addUserGrant: workspaceApi.addUserGrant,
  removeUserGrant: workspaceApi.removeUserGrant,
  presets: workspaceApi.presets,
  savePreset: workspaceApi.savePreset,
  deletePreset: workspaceApi.deletePreset,
  applyPreset: workspaceApi.applyPreset,
  bulkCapability: workspaceApi.bulkCapability,
  setUserManagementAccess: workspaceApi.setUserManagementAccess,
  setTokenLimit: workspaceApi.setTokenLimit,
  extendTokenLimit: workspaceApi.extendTokenLimit,
  resetTokenUsage: workspaceApi.resetTokenUsage,
  tokenUsage: workspaceApi.tokenUsage,
  quotaOverview: workspaceApi.quotaOverview,
  setQuotaEnforced: workspaceApi.setQuotaEnforced,
  setQuotaPlan: workspaceApi.setQuotaPlan,
  setSetupPool: workspaceApi.setSetupPool,
  setOrgCap: workspaceApi.setOrgCap,
  userQuota: workspaceApi.userQuota,
  setUserQuota: workspaceApi.setUserQuota,
  modelPrices: workspaceApi.modelPrices,
  setModelPrice: workspaceApi.setModelPrice,
  costSummary: workspaceApi.costSummary,
  updateBranding: workspaceApi.updateBranding,
  uploadBrandLogo: workspaceApi.uploadBrandLogo,
  deleteBrandLogo: workspaceApi.deleteBrandLogo,
  impersonateUser: workspaceApi.impersonateUser,
  stopImpersonation: workspaceApi.stopImpersonation,
  listAllDocuments: (params: { limit: number; offset: number; q?: string } = { limit: 25, offset: 0 }) => {
    const search = new URLSearchParams({ limit: String(params.limit), offset: String(params.offset) });
    if (params.q) search.set("q", params.q);
    return apiRequest<DocumentPage>(`/admin/documents?${search.toString()}`);
  },
  reprocessDocumentFresh: (documentId: string) =>
    apiRequest<Document>(`/admin/documents/${documentId}/reprocess-fresh`, { method: "POST" }),
  startBackupExport: async (): Promise<{ id: string; status: string }> => {
    const response = await authorizedFetch("/admin/backup/export/jobs", { method: "POST" });
    if (!response.ok) {
      const message = await parseErrorMessage(response);
      throw new Error(message || "خطا در دریافت بکاپ پایگاه داده");
    }
    return response.json();
  },
  backupExportStatus: async (jobId: string): Promise<BackupExportStatus> => {
    const response = await authorizedFetch(`/admin/backup/export/jobs/${jobId}`);
    if (!response.ok) {
      const message = await parseErrorMessage(response);
      throw new Error(message || "خطا در دریافت وضعیت ساخت بکاپ");
    }
    return response.json();
  },
  downloadBackupExport: async (jobId: string, onProgress: (fraction: number | null) => void) => {
    const response = await authorizedFetch(`/admin/backup/export/jobs/${jobId}/download`);
    if (!response.ok) {
      const message = await parseErrorMessage(response);
      throw new Error(message || "خطا در دانلود بکاپ پایگاه داده");
    }
    const total = Number(response.headers.get("Content-Length")) || 0;
    const reader = response.body?.getReader();
    const chunks: BlobPart[] = [];
    let received = 0;
    if (reader) {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        chunks.push(value);
        received += value.byteLength;
        onProgress(total > 0 ? received / total : null);
      }
    } else {
      const blob = await response.blob();
      chunks.push(blob);
      received = blob.size;
      onProgress(1);
    }
    const blob = new Blob(chunks, { type: "application/octet-stream" });
    const disposition = response.headers.get("Content-Disposition");
    let filename = `orbit_backup_${new Date().toISOString().slice(0, 10)}.dump`;
    if (disposition && disposition.includes("filename=")) {
      const match = disposition.match(/filename="?([^";]+)"?/);
      if (match && match[1]) filename = match[1];
    }
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    window.setTimeout(() => window.URL.revokeObjectURL(url), 1000);
    a.remove();
    return received;
  },
  importBackup: async (file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    const response = await authorizedFetch("/admin/backup/import", {
      method: "POST",
      body: formData,
    });
    if (!response.ok) {
      const message = await parseErrorMessage(response);
      throw new Error(message || "خطا در بازیابی بکاپ پایگاه داده");
    }
    return (await response.json()) as { status: string; message: string };
  },
};

export interface BackupExportStatus {
  id: string;
  status: "queued" | "running" | "completed" | "failed";
  phase: string;
  current_activity: string;
  bytes_written: number;
  elapsed_seconds: number;
  current_table?: string;
  table_rows_processed?: number;
  table_rows_estimated?: number | null;
  table_progress_percent?: number | null;
  estimated_table_remaining_seconds?: number | null;
  logs: string[];
  error?: string;
  filename: string;
  server_path?: string;
}

export type AdminUser = User;

export interface DocumentPage {
  items: Document[];
  total: number;
}
