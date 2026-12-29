import { CSSProperties, useState } from "react";

import type { Document } from "@/features/documents/types";
import { toFaDigits } from "@/shared/lib/utils";

import type { MessageAttachment } from "../types";
import { AttachmentTile } from "./AttachmentTile";

const VISIBLE = 6;
/** Matches the leave animation in hostpay.css (`--dur-fast`). */
const LEAVE_MS = 160;

/** Uploads waiting to be sent: a tray inside the composer, above the text box. */
export function ComposerAttachments({ documents, disabled = false, onRemove, onOpen }: {
  documents: Document[];
  disabled?: boolean;
  onRemove?: (document: Document) => void;
  onOpen?: (attachment: MessageAttachment) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const [leaving, setLeaving] = useState<ReadonlySet<string>>(new Set());
  if (!documents.length) return null;
  const hidden = documents.length - VISIBLE;
  const shown = expanded || hidden <= 0 ? documents : documents.slice(0, VISIBLE);

  function remove(document: Document) {
    setLeaving((current) => new Set(current).add(document.id));
    window.setTimeout(() => {
      onRemove?.(document);
      // A failed delete puts the file back: it must not come back invisible.
      setLeaving((current) => { const next = new Set(current); next.delete(document.id); return next; });
    }, window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : LEAVE_MS);
  }

  return (
    <div className="hp-composer-tray">
      <ul className="hp-composer-tray__list" aria-label="فایل‌های آمادهٔ ارسال">
        {shown.map((document, index) => (
          <li
            key={document.id}
            className={`hp-composer-tray__item${leaving.has(document.id) ? " hp-composer-tray__item--leaving" : ""}`}
            style={{ "--i": Math.min(index, VISIBLE) } as CSSProperties}
          >
            <button
              type="button"
              data-tray-attachment={document.id}
              data-status={document.status}
              className="hp-attachment hp-attachment--button hp-attachment--removable"
              title={document.error_message ? `${document.filename}: ${document.error_message}` : document.filename}
              onClick={() => onOpen?.(document)}
            >
              <AttachmentTile filename={document.filename} status={document.status} />
            </button>
            {onRemove && (
              <button type="button" className="hp-attachment__remove" disabled={disabled} aria-label={`حذف فایل ${document.filename}`} onClick={() => remove(document)}>
                <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"><path d="M6 6l12 12M18 6 6 18" /></svg>
              </button>
            )}
          </li>
        ))}
        {hidden > 0 && (
          <li className="hp-composer-tray__item">
            <button type="button" className="hp-attachment-more" aria-expanded={expanded} onClick={() => setExpanded((current) => !current)}>
              {expanded ? "نمایش کمتر" : `${toFaDigits(hidden)} فایل دیگر`}
            </button>
          </li>
        )}
      </ul>
    </div>
  );
}
