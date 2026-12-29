import { useState } from "react";

import type { Document } from "@/features/documents/types";
import { Modal } from "@/shared/components/ui/Modal";
import { formatDate, toFaDigits } from "@/shared/lib/utils";

import type { MessageAttachment } from "../types";
import { AttachmentTile } from "./AttachmentTile";

/** Every file of the open conversation in one place: what was sent, plus the user's own waiting uploads. */
export function ConversationFiles({ documents, userId, onOpen }: {
  documents: Document[];
  userId?: string;
  onOpen: (attachment: MessageAttachment) => void;
}) {
  const [open, setOpen] = useState(false);
  const files = documents
    .filter((document) => document.message_id || document.uploaded_by === userId)
    .sort((a, b) => b.created_at.localeCompare(a.created_at));
  if (!files.length) return null;

  return (
    <>
      <button type="button" className="hp-chat-files-button" onClick={() => setOpen(true)} aria-haspopup="dialog">
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
          <path d="m20 11.5-8.2 8.2a5 5 0 0 1-7-7l8.5-8.6a3.4 3.4 0 0 1 4.8 4.8l-8.5 8.6a1.8 1.8 0 0 1-2.5-2.5l7.8-7.9" />
        </svg>
        <span>فایل‌های گفتگو</span>
        <span key={files.length} className="hp-chat-files-button__count">{toFaDigits(files.length)}</span>
      </button>
      <Modal isOpen={open} onClose={() => setOpen(false)} title="فایل‌های این گفتگو" maxWidthClassName="max-w-lg">
        <ul className="hp-chat-files">
          {files.map((document) => (
            <li key={document.id}>
              <button
                type="button"
                data-status={document.status}
                className="hp-attachment hp-attachment--button hp-attachment--row"
                title={document.error_message ? `${document.filename}: ${document.error_message}` : document.filename}
                onClick={() => { setOpen(false); onOpen(document); }}
              >
                <AttachmentTile filename={document.filename} status={document.status} />
                <span className="hp-attachment__date">{formatDate(document.created_at)}</span>
              </button>
            </li>
          ))}
        </ul>
      </Modal>
    </>
  );
}
