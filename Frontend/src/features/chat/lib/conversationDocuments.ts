import type { Document } from "@/features/documents/types";

type TerminalStatus = "ready" | "failed";

export function pendingDocuments(documents: Document[], userId: string | undefined): Document[] {
  return documents
    .filter((document) => !document.message_id && document.uploaded_by === userId)
    .sort((a, b) => a.created_at.localeCompare(b.created_at) || a.filename.localeCompare(b.filename));
}

/** One tracker per conversation session. HTTP snapshots can lag behind uploads and socket events. */
export class ConversationDocumentTracker {
  private documents = new Map<string, Document>();
  private statuses = new Map<string, TerminalStatus>();
  /** Files this tab saw leave the composer; an older snapshot must not bring them back. */
  private sent = new Map<string, string>();
  private removed = new Set<string>();

  get snapshot(): Document[] {
    return [...this.documents.values()];
  }

  get hasProcessing(): boolean {
    return this.snapshot.some((document) => document.status === "processing");
  }

  /** The user's own files still waiting in the composer, oldest first. */
  pending(userId: string | undefined): Document[] {
    return pendingDocuments(this.snapshot, userId);
  }

  markSent(ids: string[], messageId: string): Document[] {
    for (const id of ids) {
      this.sent.set(id, messageId);
      const document = this.documents.get(id);
      if (document) this.documents.set(id, { ...document, message_id: messageId });
    }
    return this.snapshot;
  }

  /** The send failed before the server accepted it: the files go back to the composer. */
  unmarkSent(ids: string[]): Document[] {
    for (const id of ids) {
      this.sent.delete(id);
      const document = this.documents.get(id);
      if (document) this.documents.set(id, { ...document, message_id: null });
    }
    return this.snapshot;
  }

  remove(id: string): Document[] {
    this.removed.add(id);
    this.documents.delete(id);
    return this.snapshot;
  }

  restore(document: Document): Document[] {
    this.removed.delete(document.id);
    return this.merge([document]);
  }

  merge(incoming: Document[]): Document[] {
    for (const document of incoming) {
      if (this.removed.has(document.id)) continue;
      const previous = this.documents.get(document.id);
      // A terminal event can arrive before the POST response. Also retain terminal
      // HTTP results when an older request subsequently returns "processing".
      const status = this.statuses.get(document.id)
        ?? (document.status === "processing" ? previous?.status : undefined)
        ?? document.status;
      this.documents.set(document.id, {
        ...document,
        status,
        message_id: this.sent.get(document.id) ?? document.message_id ?? previous?.message_id ?? null,
        error_message: status === "failed" ? document.error_message ?? previous?.error_message ?? null : null,
      });
    }
    // Keep uploads missing from snapshots taken before they were accepted.
    return this.snapshot;
  }

  receive(payload: unknown): boolean {
    if (!payload || typeof payload !== "object") return false;
    const event = payload as Record<string, unknown>;
    if (event.event !== "document_status" || typeof event.document_id !== "string"
      || (event.status !== "ready" && event.status !== "failed")) return false;
    this.statuses.set(event.document_id, event.status);
    const document = this.documents.get(event.document_id);
    if (document) this.merge([document]);
    return true;
  }
}
