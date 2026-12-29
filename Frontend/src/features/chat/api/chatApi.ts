import {
  API_BASE_URL,
  ApiError,
  apiRequest,
  authorizedFetch,
  parseErrorMessage,
} from "@/shared/lib/apiClient";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";
import { BatchUploadResponse, Document, DocumentPreviewResponse } from "@/features/documents/types";
import { batchFormData } from "@/features/documents/lib/batchUpload";

import { hydrateAgentSteps, normalizeAgentStatus } from "../lib/agentStatus";
import { createEventStreamParser } from "../lib/eventStream";

import { AgentStatus, ChatMessage, Conversation, ConversationDetail, MessageArtifact, SourceCitation, VoiceMessageResponse } from "../types";

export interface TurnSnapshot {
  message_id: string;
  content: string;
  artifacts: MessageArtifact[];
  /** Raw agent steps as stored by the server (see hydrateAgentSteps). */
  steps: unknown;
  status: string;
}

export interface ChatStreamHandlers {
  onStart?: (conversationId: string, messageId?: string) => void;
  /** Re-attach only: what the reply looked like when this client (re)connected. */
  onSnapshot?: (snapshot: TurnSnapshot) => void;
  onStatus?: (status: AgentStatus) => void;
  onDelta: (text: string) => void;
  /** A tool produced evidence (e.g. a database result): shown immediately, even if the model's summary later fails. */
  onArtifact?: (artifact: MessageArtifact) => void;
  onDone?: (sources: SourceCitation[], messageId: string, artifacts: MessageArtifact[], unverifiedNumbers?: string[], status?: string) => void;
  /** Re-attach only: the server has no running reply for this conversation. */
  onIdle?: () => void;
  onError?: (message: string) => void;
}

export const REASONING_EFFORTS = ["none", "minimal", "low", "medium", "high", "xhigh", "max"] as const;
export type ReasoningEffort = (typeof REASONING_EFFORTS)[number];
export interface ChatRuntimeSettings { forced_reasoning_effort: ReasoningEffort | null }

/** Reads one SSE response (new turn or re-attach) and dispatches its events. Ends on `done`/`idle`; a stream that closes before that is an error. */
async function runStream(
  open: () => Promise<Response>,
  handlers: ChatStreamHandlers,
  signal: AbortSignal | undefined,
  fallbackError: string,
): Promise<void> {
  try {
    const response = await open();
    if (!response.ok) throw new ApiError(response.status, await parseErrorMessage(response), response.headers);
    if (!response.body) throw new Error("پاسخی از سرور دریافت نشد.");

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let completed = false;
    const parser = createEventStreamParser((eventName, payload) => {
      if (signal?.aborted || completed) return;
      const data = payload as Record<string, unknown>;
      if (eventName === "start" && typeof data.conversation_id === "string") handlers.onStart?.(data.conversation_id, typeof data.message_id === "string" ? data.message_id : undefined);
      else if (eventName === "snapshot" && typeof data.message_id === "string") handlers.onSnapshot?.(data as unknown as TurnSnapshot);
      else if (eventName === "status") {
        const status = normalizeAgentStatus(data);
        if (status) handlers.onStatus?.(status);
      } else if (eventName === "delta" && typeof data.content === "string") handlers.onDelta(data.content);
      else if (eventName === "artifact" && data.artifact && typeof data.artifact === "object") handlers.onArtifact?.(data.artifact as MessageArtifact);
      else if (eventName === "done" && typeof data.message_id === "string") {
        completed = true;
        handlers.onDone?.((data.sources ?? []) as SourceCitation[], data.message_id, (Array.isArray(data.artifacts) ? data.artifacts : []) as MessageArtifact[], (Array.isArray(data.unverified_numbers) ? data.unverified_numbers : []) as string[], ...(typeof data.status === "string" ? [data.status] : []));
      } else if (eventName === "idle") {
        completed = true;
        handlers.onIdle?.();
      } else if (eventName === "error") {
        throw new Error(typeof data.message === "string" ? data.message : "پاسخ‌گویی با خطا متوقف شد.");
      }
    });
    try {
      while (!completed) {
        const { done, value } = await reader.read();
        if (done) {
          parser.push(decoder.decode());
          parser.finish();
          break;
        }
        parser.push(decoder.decode(value, { stream: true }));
      }
    } finally {
      await reader.cancel().catch(() => {});
      reader.releaseLock();
    }
    if (!completed) throw new Error("ارتباط با سرور پیش از تکمیل پاسخ قطع شد.");
  } catch (error) {
    if (signal?.aborted || (error instanceof DOMException && error.name === "AbortError")) return;
    handlers.onError?.(friendlyErrorMessage(error, fallbackError));
  }
}

/** Starts a turn. The server keeps running it (and saves the reply) even if this connection is closed. */
export async function streamChat(
  message: string,
  conversationId: string | null,
  handlers: ChatStreamHandlers,
  signal?: AbortSignal,
  reasoningEffort?: ReasoningEffort,
  attachmentIds: string[] = [],
): Promise<void> {
  await runStream(
    () => authorizedFetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, conversation_id: conversationId, reasoning_effort: reasoningEffort, ...(attachmentIds.length ? { attachment_ids: attachmentIds } : {}) }),
      signal,
    }),
    handlers,
    signal,
    "ارسال پیام ناموفق بود.",
  );
}

/** Re-attaches to a reply that is still being generated: a snapshot first, then the live events. */
export async function attachToTurn(
  conversationId: string,
  messageId: string,
  handlers: ChatStreamHandlers,
  signal?: AbortSignal
): Promise<void> {
  await runStream(
    () => authorizedFetch(`/chat/conversations/${conversationId}/stream?message_id=${encodeURIComponent(messageId)}`, { signal }),
    handlers,
    signal,
    "اتصال به پاسخ در حال تولید ناموفق بود.",
  );
}

export const chatApi = {
  getRuntimeSettings: () => apiRequest<ChatRuntimeSettings>("/chat/runtime-settings"),
  listConversations: () => apiRequest<Conversation[]>("/chat/conversations"),
  getConversation: async (id: string) => {
    const detail = await apiRequest<ConversationDetail>(`/chat/conversations/${id}`);
    // The server stores raw steps; labels/details are derived here so history shows the same trace as a live turn.
    return { ...detail, messages: detail.messages.map((message) => ({ ...message, steps: hydrateAgentSteps(message.steps) })) };
  },
  /** Stops the assistant's running reply (the partial answer is kept). `stopped:false` = nothing was running here. */
  stopTurn: (id: string) => apiRequest<{ stopped: boolean }>(`/chat/conversations/${id}/stop`, { method: "POST" }),
  createPersonal: (linkedProjectId?: string | null, title?: string) =>
    apiRequest<Conversation>("/chat/conversations", {
      method: "POST",
      body: {
        type: "personal",
        linked_project_id: linkedProjectId || null,
        ...(title ? { title } : {}),
      },
    }),
  createGroup: (projectId: string, title?: string) => apiRequest<Conversation>("/chat/conversations", {
    method: "POST", body: { type: "project_group", project_id: projectId, ...(title?.trim() ? { title: title.trim() } : {}) },
  }),
  linkProject: (id: string, projectId: string | null) => apiRequest<Conversation>(`/chat/conversations/${id}`, {
    method: "PATCH", body: { linked_project_id: projectId },
  }),
  renameConversation: async (conversation: Conversation, title: string) => {
    const updated = await apiRequest<Conversation>(`/chat/conversations/${conversation.id}`, {
      method: "PATCH",
      body: { title: title.trim(), linked_project_id: conversation.type === "personal" ? conversation.linked_project_id : null },
    });
    if (updated.title !== title.trim()) throw new Error("سرور تغییر عنوان را تأیید نکرد. نسخهٔ جدید بک‌اند باید فعال باشد.");
    return updated;
  },
  listMessages: (id: string, after?: string) => apiRequest<ChatMessage[]>(`/chat/conversations/${id}/messages${after ? `?after=${encodeURIComponent(after)}` : ""}`),
  postGroupMessage: (id: string, content: string, reasoningEffort?: ReasoningEffort, attachmentIds: string[] = []) => apiRequest<ChatMessage>(`/chat/conversations/${id}/messages`, {
    method: "POST", body: { content, reasoning_effort: reasoningEffort, ...(attachmentIds.length ? { attachment_ids: attachmentIds } : {}) },
  }),
  /** Takes a not-yet-sent upload back out of the composer. */
  removeDocument: (id: string, documentId: string) => apiRequest<void>(`/chat/conversations/${id}/documents/${documentId}`, { method: "DELETE" }),
  getDocumentBlob: async (id: string, documentId: string) => {
    const response = await authorizedFetch(`/chat/conversations/${id}/documents/${documentId}/file?disposition=inline`);
    if (!response.ok) throw new ApiError(response.status, await parseErrorMessage(response), response.headers);
    const blob = await response.blob();
    return { blob, contentType: response.headers.get("Content-Type") || blob.type };
  },
  downloadGeneratedFile: async (id: string, fileId: string, filename: string) => {
    const response = await authorizedFetch(`/chat/conversations/${id}/generated-files/${fileId}`);
    if (!response.ok) throw new ApiError(response.status, await parseErrorMessage(response), response.headers);
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  },
  getDocumentPreview: (id: string, documentId: string) =>
    apiRequest<DocumentPreviewResponse>(`/chat/conversations/${id}/documents/${documentId}/preview`),
  uploadDocument: (id: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return apiRequest<{ document: Document; message: string }>(`/chat/conversations/${id}/documents`, { method: "POST", formData });
  },
  listDocuments: (id: string) => apiRequest<Document[]>(`/chat/conversations/${id}/documents`),
  uploadBatch: (id: string, files: File[]) => apiRequest<BatchUploadResponse>(`/chat/conversations/${id}/documents/batch`, { method: "POST", formData: batchFormData(files) }),
  /** Uploads a 16 kHz mono WAV voice clip; the server transcribes it and starts the personal AI turn. */
  uploadVoice: (id: string, wav: Blob, durationSeconds: number, peaks: number[], reasoningEffort?: ReasoningEffort, attachmentIds: string[] = []) => {
    const formData = new FormData();
    formData.append("file", wav, "voice.wav");
    formData.append("duration_seconds", String(durationSeconds));
    formData.append("peaks", JSON.stringify(peaks));
    if (reasoningEffort) formData.append("reasoning_effort", reasoningEffort);
    if (attachmentIds.length) formData.append("attachment_ids", JSON.stringify(attachmentIds));
    return apiRequest<VoiceMessageResponse>(`/chat/conversations/${id}/voice`, { method: "POST", formData });
  },
  /** Fetches a voice message's clip as a Blob for playback (caller turns it into an object URL). */
  fetchMessageAudio: async (id: string, messageId: string): Promise<Blob> => {
    const response = await authorizedFetch(`/chat/conversations/${id}/messages/${messageId}/audio`);
    if (!response.ok) throw new ApiError(response.status, await parseErrorMessage(response), response.headers);
    return await response.blob();
  },
  /** Re-runs speech-to-text over a voice message whose first transcription attempt failed. */
  retryTranscription: (id: string, messageId: string) =>
    apiRequest<VoiceMessageResponse>(`/chat/conversations/${id}/messages/${messageId}/transcribe`, { method: "POST" }),
  websocketUrl: (id: string, token: string) => {
    // A relative base ("/api/v1", the same-origin proxy setup) must be resolved against the page origin first.
    const absoluteBase = API_BASE_URL.startsWith("/") && typeof window !== "undefined"
      ? `${window.location.origin}${API_BASE_URL}`
      : API_BASE_URL;
    const wsBase = absoluteBase.startsWith("https://")
      ? absoluteBase.replace("https://", "wss://")
      : absoluteBase.replace("http://", "ws://");
    return `${wsBase}/chat/conversations/${id}/ws?token=${encodeURIComponent(token)}`;
  },
};
