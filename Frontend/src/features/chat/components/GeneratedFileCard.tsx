import { useEffect, useRef, useState } from "react";

import { toFaDigits } from "@/shared/lib/utils";

import type { GeneratedFileArtifact } from "../types";

type State = "idle" | "busy" | "done" | "forbidden" | "failed";

function formatSize(bytes: number) {
  return bytes < 1024 * 1024
    ? `${toFaDigits(Math.max(1, Math.round(bytes / 1024)))} کیلوبایت`
    : `${toFaDigits((bytes / (1024 * 1024)).toFixed(1))} مگابایت`;
}

/** A file the assistant built (Excel): the whole card is the download button. */
export function GeneratedFileCard({ artifact, onDownload }: { artifact: GeneratedFileArtifact; onDownload: (artifact: GeneratedFileArtifact) => Promise<void> }) {
  const [state, setState] = useState<State>("idle");
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);

  async function download() {
    if (state === "busy") return;
    clearTimeout(timer.current);
    setState("busy");
    try {
      await onDownload(artifact);
      setState("done");
      timer.current = setTimeout(() => setState("idle"), 2200);
    } catch (error) {
      setState((error as { status?: number }).status === 403 ? "forbidden" : "failed");
    }
  }

  const rows = artifact.sheets.reduce((total, sheet) => total + sheet.rows, 0);
  const error = state === "forbidden" ? "برای دریافت این فایل مجوز دسترسی مالی لازم است." : state === "failed" ? "دریافت ناموفق بود؛ دوباره تلاش کنید." : "";

  return (
    <div className="mt-3">
      <button type="button" className="hp-generated-file" data-state={state} aria-busy={state === "busy"} aria-label={`دانلود فایل ${artifact.filename}`} onClick={() => void download()}>
        <span aria-hidden="true" className="hp-attachment__glyph hp-generated-file__glyph">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
            <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
            <path d="M14 3v5h5M8.5 12.5h7v5h-7zM8.5 15h7M12 12.5v5" />
          </svg>
        </span>
        <span className="hp-attachment__text hp-generated-file__text">
          <bdi className="hp-generated-file__name">{artifact.filename}</bdi>
          <span className="hp-attachment__meta">
            <bdi dir="ltr">XLSX</bdi>
            {artifact.sheets.length > 1 && <span>{toFaDigits(artifact.sheets.length)} شیت</span>}
            <span>{toFaDigits(rows)} ردیف</span>
            <span>{formatSize(artifact.size_bytes)}</span>
          </span>
        </span>
        <span aria-hidden="true" className="hp-generated-file__action">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            {state === "done" ? (
              <path className="hp-generated-file__check" d="m5 12.5 4.5 4.5L19 7.5" />
            ) : (
              <>
                <path className="hp-generated-file__arrow" d="M12 4v11m0 0 4-4m-4 4-4-4" />
                <path d="M5 19h14" />
              </>
            )}
          </svg>
        </span>
      </button>
      {error && <p role="alert" className="hp-generated-file__error">{error}</p>}
    </div>
  );
}
