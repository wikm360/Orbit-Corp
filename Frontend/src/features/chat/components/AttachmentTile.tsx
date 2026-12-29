import type { Document } from "@/features/documents/types";

const KINDS: Record<string, "sheet" | "image" | "slides" | "text" | "pdf"> = {
  pdf: "pdf",
  xlsx: "sheet", xls: "sheet", csv: "sheet",
  png: "image", jpg: "image", jpeg: "image", webp: "image", bmp: "image", gif: "image", tif: "image", tiff: "image",
  pptx: "slides", ppt: "slides",
};

export function attachmentExtension(filename: string): string {
  const dot = filename.lastIndexOf(".");
  return dot > 0 ? filename.slice(dot + 1).toLowerCase() : "";
}

const STATUS_LABEL: Partial<Record<Document["status"], string>> = {
  processing: "در حال پردازش",
  failed: "ناموفق",
  cancelled: "لغو شده",
  unsupported: "پشتیبانی نمی‌شود",
};

/** The face of one file — glyph, name, kind/status — shared by the composer, sent messages and the files list. */
export function AttachmentTile({ filename, status }: { filename: string; status: Document["status"] }) {
  const extension = attachmentExtension(filename);
  const label = STATUS_LABEL[status];
  return (
    <>
      <span aria-hidden="true" className="hp-attachment__glyph" data-kind={KINDS[extension] ?? "text"}>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
          <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
          <path d="M14 3v5h5M8.5 13h7M8.5 16.5h4.5" />
        </svg>
      </span>
      <span className="hp-attachment__text">
        <bdi className="hp-attachment__name">{filename}</bdi>
        <span className="hp-attachment__meta">
          {extension && <bdi dir="ltr">{extension.toUpperCase()}</bdi>}
          {extension && label && <span aria-hidden="true">·</span>}
          {label && <span>{label}</span>}
        </span>
      </span>
      {status === "processing" && <span aria-hidden="true" className="hp-attachment__progress" />}
    </>
  );
}
