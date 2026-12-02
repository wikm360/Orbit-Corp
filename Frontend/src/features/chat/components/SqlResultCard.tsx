"use client";

import { useState } from "react";

import { friendlyErrorMessage } from "@/shared/lib/errorMessages";
import { cn, toFaDigits } from "@/shared/lib/utils";

import { accountingApi, ExportFormat } from "../api/accountingApi";
import { formatCell, freshnessNotes } from "../lib/sqlResultFormat";
import type { SqlResultArtifact } from "../types";

function IconButton({ label, onClick, disabled, active, children }: {
  label: string; onClick: () => void; disabled?: boolean; active?: boolean; children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={label}
      title={label}
      aria-pressed={active}
      className={cn(
        "inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-xs transition-colors disabled:opacity-50",
        active ? "border-teal-300 bg-teal-50 text-teal-700" : "border-slate-200 bg-white text-slate-600 hover:bg-slate-100"
      )}
    >
      {children}
    </button>
  );
}

/**
 * The reference behind a database answer: the exact table the SQL returned, the SQL itself, run metadata,
 * Excel/CSV export of the full result and a thumbs up/down that feeds the quality log.
 *
 * `role = "final"`  → the answer table of the turn: open, teal-highlighted, with the model's title/note.
 * `role = "source"` → a supporting query: collapsed accordion, click to inspect.
 * Legacy artifacts (no role) render open exactly as before.
 */
export function SqlResultCard({ artifact }: { artifact: SqlResultArtifact }) {
  const isFinal = artifact.role === "final";
  const isSource = artifact.role === "source";
  const [sourceOpen, setSourceOpen] = useState(false);
  const [extraRows, setExtraRows] = useState<(string | number | boolean | null)[][]>([]);
  const [paging, setPaging] = useState(false);
  const open = isFinal || !artifact.role || sourceOpen;

  const rows = [...artifact.rows, ...extraRows];
  const canPageMore = artifact.rows_fetched > rows.length; // stored rows exist beyond what the card shows

  async function loadMore() {
    if (paging) return;
    setPaging(true);
    try {
      const page = await accountingApi.fetchRows(artifact.query_id, rows.length, 100);
      setExtraRows((current) => [...current, ...page.rows]);
    } catch {
      /* the export button below remains the fallback; keep the card usable */
    } finally {
      setPaging(false);
    }
  }

  return (
    <SqlResultCardInner artifact={artifact} rows={rows} canPageMore={canPageMore} paging={paging} loadMore={loadMore}
      open={open} isFinal={isFinal} isSource={isSource}
      sourceOpen={sourceOpen} setSourceOpen={setSourceOpen} />
  );
}

function SqlResultCardInner({ artifact, rows, canPageMore, paging, loadMore, open, isFinal, isSource, sourceOpen, setSourceOpen }: {
  artifact: SqlResultArtifact; rows: (string | number | boolean | null)[][]; canPageMore: boolean; paging: boolean;
  loadMore: () => void; open: boolean; isFinal: boolean; isSource: boolean;
  sourceOpen: boolean; setSourceOpen: React.Dispatch<React.SetStateAction<boolean>>;
}) {
  const [sqlOpen, setSqlOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const [feedback, setFeedback] = useState<-1 | 0 | 1>(0);
  const [busy, setBusy] = useState<ExportFormat | "feedback" | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const shown = rows.length;
  const hiddenRows = artifact.row_count > rows.length;
  const notes = freshnessNotes(artifact.data_as_of ?? {});
  const cardTitle = artifact.title ?? artifact.question ?? undefined;

  async function copySql() {
    try {
      await navigator.clipboard.writeText(artifact.sql);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setNotice("کپی انجام نشد؛ متن SQL را دستی انتخاب کنید.");
    }
  }

  async function download(format: ExportFormat) {
    setBusy(format);
    setNotice(null);
    try {
      await accountingApi.downloadExport(artifact.query_id, format);
    } catch (error) {
      setNotice(friendlyErrorMessage(error, "دریافت فایل ناموفق بود."));
    } finally {
      setBusy(null);
    }
  }

  async function rate(value: 1 | -1) {
    const next = feedback === value ? 0 : value;
    setBusy("feedback");
    setNotice(null);
    try {
      await accountingApi.sendFeedback(artifact.query_id, next);
      setFeedback(next);
    } catch (error) {
      setNotice(friendlyErrorMessage(error, "ثبت بازخورد ناموفق بود."));
    } finally {
      setBusy(null);
    }
  }

  // -------- collapsed source card --------
  if (isSource && !open) {
    return (
      <button
        type="button"
        dir="rtl"
        aria-expanded={false}
        onClick={() => setSourceOpen(true)}
        className="mt-2 flex w-full items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-start text-xs text-slate-600 transition-colors hover:bg-slate-100"
        aria-label="نمایش کوئری پشتیبان"
      >
        <span className="flex min-w-0 items-center gap-2">
          <span aria-hidden="true">🗄️</span>
          <span className="truncate font-medium">{cardTitle || "کوئری پشتیبان"}</span>
          <span className="shrink-0 rounded-full bg-slate-200 px-2 py-0.5 text-[11px] text-slate-600">
            {toFaDigits(artifact.row_count)} ردیف
          </span>
        </span>
        <span className="shrink-0 text-slate-400">کوئری پشتیبان ▸</span>
      </button>
    );
  }

  // -------- open card (final / expanded source / legacy) --------
  return (
    <section
      dir="rtl"
      aria-label={isFinal ? "جدول پاسخ نهایی: نتیجه‌ی پایگاه داده" : "مرجع پاسخ: نتیجه‌ی پایگاه داده"}
      className={cn(
        "mt-4 overflow-hidden rounded-2xl border bg-slate-50/70",
        isFinal ? "border-teal-300 shadow-[0_0_0_3px_rgba(13,148,136,0.08)]" : "border-slate-200"
      )}
    >
      <header className={cn("flex flex-wrap items-center justify-between gap-2 border-b px-3 py-2", isFinal ? "border-teal-200 bg-teal-50/70" : "border-slate-200 bg-white")}>
        <div className="flex min-w-0 flex-wrap items-center gap-2 text-sm font-semibold text-slate-700">
          <span aria-hidden="true">{isFinal ? "✅" : "🗄️"}</span>
          <span className="truncate">
            {isFinal ? (cardTitle || "پاسخ نهایی: پایگاه داده‌ی مالی راهکاران") : "مرجع پاسخ: پایگاه داده‌ی مالی راهکاران"}
          </span>
          <span className={cn("rounded-full px-2 py-0.5 text-xs font-medium", isFinal ? "bg-teal-100 text-teal-800" : "bg-teal-50 text-teal-700")}>
            {toFaDigits(artifact.row_count)}{artifact.total_exact === false ? "+" : ""} ردیف
          </span>
          {isSource && (
            <button type="button" onClick={() => setSourceOpen(false)} className="text-xs font-normal text-slate-400 hover:text-slate-600">
              (بستن)
            </button>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <IconButton label="دریافت فایل اکسل کامل" onClick={() => download("xlsx")} disabled={busy !== null}>
            {busy === "xlsx" ? "…" : "⬇"} اکسل
          </IconButton>
          <IconButton label="دریافت فایل CSV کامل" onClick={() => download("csv")} disabled={busy !== null}>
            {busy === "csv" ? "…" : "⬇"} CSV
          </IconButton>
        </div>
      </header>

      {isFinal && artifact.note && (
        <p className="border-b border-teal-100 bg-teal-50/50 px-3 py-1.5 text-xs leading-5 text-teal-900">ℹ️ {artifact.note}</p>
      )}

      {rows.length === 0 ? (
        <p className="px-4 py-6 text-center text-sm text-slate-500">هیچ ردیفی با شرط این پرسش پیدا نشد.</p>
      ) : (
        <div className="max-h-[420px] overflow-auto">
          <table className="min-w-full border-separate border-spacing-0 text-[13px] leading-6">
            <thead className="sticky top-0 z-10">
              <tr>
                {artifact.columns.map((column) => (
                  <th
                    key={column.name}
                    scope="col"
                    className={cn(
                      "whitespace-nowrap border-b border-slate-200 bg-slate-100 px-3 py-2 font-semibold text-slate-600",
                      column.kind === "money" || column.kind === "number" || column.kind === "ratio" ? "text-end" : "text-start"
                    )}
                  >
                    {column.name}
                    {column.kind === "money" && <span className="mr-1 text-[11px] font-normal text-slate-400">(ریال)</span>}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, rowIndex) => (
                <tr key={rowIndex} className={rowIndex % 2 ? "bg-slate-50" : "bg-white"}>
                  {artifact.columns.map((column, columnIndex) => {
                    const cell = formatCell(column.kind, row[columnIndex]);
                    return (
                      <td
                        key={column.name + columnIndex}
                        title={typeof row[columnIndex] === "string" ? (row[columnIndex] as string) : undefined}
                        className={cn(
                          "border-b border-slate-100 px-3 py-1.5 align-top",
                          cell.align === "end" ? "text-end" : "text-start",
                          cell.numeric && "tabular-nums",
                          !cell.numeric && "max-w-[260px] truncate"
                        )}
                      >
                        <span>{cell.text}</span>
                        {cell.hint && <span className="block text-[11px] leading-4 text-slate-400">{cell.hint}</span>}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {canPageMore && (
        <div className="border-t border-slate-200 bg-white px-3 py-2 text-center">
          <button
            type="button"
            onClick={loadMore}
            disabled={paging}
            className="rounded-lg border border-slate-200 px-3 py-1 text-xs text-slate-600 transition-colors hover:bg-slate-100 disabled:opacity-50"
          >
            {paging ? "…" : `نمایش ${toFaDigits(Math.min(100, artifact.rows_fetched - rows.length))} ردیف بعدی`}
          </button>
          <span className="mr-2 text-[11px] text-slate-400">
            {toFaDigits(rows.length)} از {toFaDigits(artifact.rows_fetched)} ردیف واکشی‌شده
          </span>
        </div>
      )}

      {(hiddenRows || artifact.truncated) && (
        <p className="border-t border-slate-200 bg-amber-50 px-3 py-1.5 text-xs text-amber-800">
          {hiddenRows
            ? `${toFaDigits(shown)} ردیف از ${toFaDigits(artifact.row_count)}${artifact.total_exact === false ? "+" : ""} ردیف نمایش داده شد.`
            : "نتیجه به سقف ردیف‌های مجاز رسیده است."}{" "}
          برای دریافت همه‌ی ردیف‌ها از دکمه‌ی اکسل استفاده کنید.
        </p>
      )}

      <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-white px-3 py-2 text-xs text-slate-500">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span>⏱ {toFaDigits(artifact.duration_ms)} میلی‌ثانیه</span>
          {notes.map((note) => <span key={note}>📅 {note}</span>)}
        </div>
        <div className="flex items-center gap-1.5">
          <span className="text-slate-400">این پاسخ مفید بود؟</span>
          <IconButton label="مفید بود" onClick={() => rate(1)} disabled={busy !== null} active={feedback === 1}>👍</IconButton>
          <IconButton label="نادرست یا ناکافی بود" onClick={() => rate(-1)} disabled={busy !== null} active={feedback === -1}>👎</IconButton>
          <IconButton label="نمایش و کپی کوئری SQL" onClick={() => setSqlOpen((state) => !state)} active={sqlOpen}>
            {"</>"} SQL
          </IconButton>
        </div>
      </footer>

      {sqlOpen && (
        <div className="border-t border-slate-200 bg-slate-900 px-3 py-2">
          <div className="mb-1 flex items-center justify-between text-xs text-slate-300">
            <span>کوئری اجراشده (فقط‌خواندنی، روی view های لایه‌ی معنایی)</span>
            <button type="button" onClick={copySql} className="rounded-md border border-slate-600 px-2 py-0.5 hover:bg-slate-800">
              {copied ? "کپی شد ✓" : "کپی"}
            </button>
          </div>
          <pre dir="ltr" className="max-h-64 overflow-auto whitespace-pre-wrap break-words text-left text-[12px] leading-5 text-emerald-200">{artifact.sql}</pre>
        </div>
      )}
      {notice && <p role="alert" className="border-t border-red-100 bg-red-50 px-3 py-1.5 text-xs text-red-700">{notice}</p>}
    </section>
  );
}
