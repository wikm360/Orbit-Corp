import { useState } from "react";

import { toFaDigits } from "@/shared/lib/utils";

import type { MessageAttachment } from "../types";
import { AttachmentTile } from "./AttachmentTile";

const VISIBLE = 6;

/** The files sent with a user message, shown above its text. */
export function MessageAttachments({ attachments, onOpen }: { attachments: MessageAttachment[]; onOpen?: (attachment: MessageAttachment) => void }) {
  const [expanded, setExpanded] = useState(false);
  const hidden = attachments.length - VISIBLE;
  const shown = expanded || hidden <= 0 ? attachments : attachments.slice(0, VISIBLE);
  return (
    <ul className="hp-message-attachments" aria-label="فایل‌های این پیام">
      {shown.map((attachment) => (
        <li key={attachment.id}>
          <button
            type="button"
            data-attachment-id={attachment.id}
            data-status={attachment.status}
            className="hp-attachment hp-attachment--button"
            title={attachment.error_message ? `${attachment.filename}: ${attachment.error_message}` : attachment.filename}
            onClick={() => onOpen?.(attachment)}
          >
            <AttachmentTile filename={attachment.filename} status={attachment.status} />
          </button>
        </li>
      ))}
      {hidden > 0 && (
        <li>
          <button type="button" className="hp-attachment-more" aria-expanded={expanded} onClick={() => setExpanded((current) => !current)}>
            {expanded ? "نمایش کمتر" : `${toFaDigits(hidden)} فایل دیگر`}
          </button>
        </li>
      )}
    </ul>
  );
}
