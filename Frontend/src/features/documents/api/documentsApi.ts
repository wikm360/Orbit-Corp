import { ApiError, apiRequest, authorizedFetch, parseErrorMessage, uploadRequest } from "@/shared/lib/apiClient";
import {
  BatchUploadResponse,
  BulkResult,
  Document,
  DocumentPreviewResponse,
  DocumentSearchHit,
  FileSelection,
  Folder,
  FolderListing,
  OnConflict,
  SearchScope,
} from "../types";
import { batchFormData } from "../lib/batchUpload";

const post = <T>(path: string, body: unknown) => apiRequest<T>(path, { method: "POST", body });

export const documentsApi = {
  list: (projectId: string) => apiRequest<Document[]>(`/projects/${projectId}/documents`),
  /** `onProgress` receives the fraction (0..1) of this request's body already sent. */
  uploadBatch: (projectId: string, files: File[], folderId?: string | null, onProgress?: (fraction: number) => void) =>
    onProgress
      ? uploadRequest<BatchUploadResponse>(`/projects/${projectId}/documents/batch`, batchFormData(files, folderId), onProgress)
      : apiRequest<BatchUploadResponse>(`/projects/${projectId}/documents/batch`, { method: "POST", formData: batchFormData(files, folderId) }),
  retry: (projectId: string, documentId: string) => apiRequest<Document>(`/projects/${projectId}/documents/${documentId}/retry`, { method: "POST" }),
  reprocessFresh: (projectId: string, documentId: string) =>
    apiRequest<Document>(`/projects/${projectId}/documents/${documentId}/reprocess-fresh`, { method: "POST" }),
  upload: (projectId: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return apiRequest<{ document: Document; message: string }>(`/projects/${projectId}/documents`, { method: "POST", formData });
  },
  remove: (projectId: string, documentId: string) => apiRequest<void>(`/projects/${projectId}/documents/${documentId}`, { method: "DELETE" }),

  // File manager (project scope)
  listFolders: (projectId: string) => apiRequest<Folder[]>(`/projects/${projectId}/folders`),
  listFiles: (projectId: string, folderId: string | null) =>
    apiRequest<FolderListing>(`/projects/${projectId}/files${folderId ? `?folder_id=${encodeURIComponent(folderId)}` : ""}`),
  /** `scope` "name" keeps the original URL (no extra parameter); "content" searches inside the files. */
  searchFiles: (projectId: string, query: string, scope: SearchScope = "name", signal?: AbortSignal) =>
    apiRequest<DocumentSearchHit[]>(
      `/projects/${projectId}/files/search?q=${encodeURIComponent(query)}${scope === "content" ? "&scope=content" : ""}`,
      signal ? { signal } : {},
    ),
  createFolder: (projectId: string, name: string, parentId: string | null) =>
    post<Folder>(`/projects/${projectId}/folders`, { name, parent_id: parentId }),
  renameFolder: (projectId: string, folderId: string, name: string) =>
    apiRequest<Folder>(`/projects/${projectId}/folders/${folderId}`, { method: "PATCH", body: { name } }),
  renameDocument: (projectId: string, documentId: string, filename: string) =>
    apiRequest<Document>(`/projects/${projectId}/documents/${documentId}`, { method: "PATCH", body: { filename } }),
  move: (projectId: string, selection: FileSelection, targetFolderId: string | null, onConflict: OnConflict) =>
    post<BulkResult>(`/projects/${projectId}/files/move`, { ...selection, target_folder_id: targetFolderId, on_conflict: onConflict }),
  copy: (projectId: string, selection: FileSelection, targetFolderId: string | null, onConflict: OnConflict) =>
    post<BulkResult>(`/projects/${projectId}/files/copy`, { ...selection, target_folder_id: targetFolderId, on_conflict: onConflict }),
  deleteItems: (projectId: string, selection: FileSelection) => post<BulkResult>(`/projects/${projectId}/files/delete`, selection),
  retryItems: (projectId: string, selection: FileSelection) => post<BulkResult>(`/projects/${projectId}/files/retry`, selection),
  reprocessItemsFresh: (projectId: string, selection: FileSelection) => post<BulkResult>(`/projects/${projectId}/files/reprocess-fresh`, selection),
  cancelItems: (projectId: string, selection: FileSelection) => post<BulkResult>(`/projects/${projectId}/files/cancel`, selection),
  dismissArchive: (projectId: string, archiveId: string) => apiRequest<void>(`/projects/${projectId}/archives/${archiveId}`, { method: "DELETE" }),
  downloadFile: async (projectId: string, documentId: string, filename: string) => {
    const response = await authorizedFetch(`/projects/${projectId}/documents/${documentId}/file?disposition=attachment`);
    if (!response.ok) {
      throw new ApiError(response.status, await parseErrorMessage(response));
    }
    const blob = await response.blob();
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => window.URL.revokeObjectURL(url), 2000);
  },
  getFileBlob: async (projectId: string, documentId: string) => {
    const response = await authorizedFetch(`/projects/${projectId}/documents/${documentId}/file?disposition=inline`);
    if (!response.ok) {
      throw new ApiError(response.status, await parseErrorMessage(response));
    }
    const blob = await response.blob();
    const contentType = response.headers.get("Content-Type") || blob.type;
    return { blob, contentType };
  },
  getPreview: (projectId: string, documentId: string) =>
    apiRequest<DocumentPreviewResponse>(`/projects/${projectId}/documents/${documentId}/preview`),
};
