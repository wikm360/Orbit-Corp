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
  setWorkspaceAccess: workspaceApi.setWorkspaceAccess,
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
  listAllDocuments: () => apiRequest<Document[]>("/admin/documents"),
  reprocessDocumentFresh: (documentId: string) =>
    apiRequest<Document>(`/admin/documents/${documentId}/reprocess-fresh`, { method: "POST" }),
  exportBackup: async () => {
    const response = await authorizedFetch("/admin/backup/export");
    if (!response.ok) {
      const message = await parseErrorMessage(response);
      throw new Error(message || "خطا در دریافت بکاپ پایگاه داده");
    }
    const blob = await response.blob();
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
    window.URL.revokeObjectURL(url);
    a.remove();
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

export type AdminUser = User;
