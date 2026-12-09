"use client";

/** صفحه‌ی پرداختی‌های روزانه: آپلود فایل روز → پیش‌نمایش تطبیق‌ها (job پس‌زمینه با لاگ زنده) → اصلاح دستی
 *  → اجرا (job) → دانلود سند راهکاران. قواعد کسب‌وکار (R1–R12) سمت بک‌اند است؛ این صفحه گردش کاربر را ران می‌کند.
 *  وضعیت job در سرور ذخیره می‌شود و این صفحه با poll دنبالش می‌کند — رفرش/رفت‌وبرگشت چیزی را از دست نمی‌دهد. */

import { useCallback, useEffect, useRef, useState } from "react";

import { dailyPaymentsApi, downloadVoucherFile } from "../api/dailyPaymentsApi";
import { runSoon } from "../lib/defer";
import { FLAG_LABEL, formatDateTime, formatNumber, formatRial } from "../lib/format";
import type { Batch, BatchDetail, JobState } from "../types";
import { RowEditDialog } from "../components/RowEditDialog";
import { ProjectCodesDialog } from "../components/ProjectCodesDialog";
import { JobPanel } from "../components/JobPanel";
import { MatchChip, StatusChip } from "../components/ui";

const WARNING_TEXT: Record<string, string> = {
  duplicate_upload: "این فایل قبلاً آپلود شده است (هشدار تکراری بودن).",
  total_mismatch: "جمع ستون هزینه با ردیف «جمع» فایل اختلاف دارد.",
};

export function DailyPaymentsScreen() {
  const [batches, setBatches] = useState<Batch[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<BatchDetail | null>(null);
  const [job, setJob] = useState<JobState | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [exportInfo, setExportInfo] = useState<string | null>(null);
  const [editRow, setEditRow] = useState<BatchDetail["rows"][number] | null>(null);
  const [codesOpen, setCodesOpen] = useState(false);
  const [filterUnresolved, setFilterUnresolved] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const prevJobState = useRef<string | null>(null);

  const loadBatches = useCallback(async () => {
    setLoading(true);
    try {
      const page = await dailyPaymentsApi.list();
      setBatches(page.items);
      setSelectedId((current) => current ?? page.items[0]?.id ?? null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "دریافت فهرست ناموفق بود");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadDetail = useCallback(async (id: string) => {
    try {
      setDetail(await dailyPaymentsApi.get(id));
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "دریافت جزئیات ناموفق بود");
    }
  }, []);

  useEffect(() => runSoon(() => void loadBatches()), [loadBatches]);

  // انتخاب batch → جزئیات (ردیف‌ها/اقلام/هشدارها) فوراً لود می‌شود.
  useEffect(() => {
    setExportInfo(null);
    if (selectedId) void loadDetail(selectedId);
    else setDetail(null);
  }, [selectedId, loadDetail]);

  // حالت job همیشه از سرور خوانده می‌شود؛ اگر کاری در حال اجرا باشد، polling ادامه دارد
  // (رفرش صفحه فقط این effect را از نو راه می‌اندازد و جریان از سر گرفته می‌شود).
  useEffect(() => {
    if (!selectedId) return;
    let stopped = false;
    let timer: number | undefined;
    const tick = async () => {
      try {
        const state = await dailyPaymentsApi.job(selectedId);
        if (stopped) return;
        setJob(state);
        if (prevJobState.current === "running" && state.job_state !== "running") {
          // گذار «در حال اجرا → تمام»: داده‌ها را تازه کن
          await loadDetail(selectedId);
          await loadBatches();
        }
        prevJobState.current = state.job_state;
        timer = window.setTimeout(tick, state.job_state === "running" ? 1200 : 5000);
      } catch {
        if (!stopped) timer = window.setTimeout(tick, 3000);
      }
    };
    void tick();
    return () => {
      stopped = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [selectedId, loadDetail, loadBatches]);

  async function upload(file: File) {
    setBusy("upload");
    setError(null);
    try {
      const created = await dailyPaymentsApi.upload(file);
      prevJobState.current = null;
      await loadBatches();
      setSelectedId(created.id);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "آپلود ناموفق بود");
    } finally {
      setBusy(null);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  async function startJob(kind: "preview" | "run") {
    if (!selectedId) return;
    setBusy(kind);
    setError(null);
    setExportInfo(null);
    try {
      const state = await dailyPaymentsApi[kind](selectedId);
      setJob(state);
      prevJobState.current = state.job_state;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "شروع عملیات ناموفق بود");
    } finally {
      setBusy(null);
    }
  }

  async function cancelJob() {
    if (!selectedId) return;
    try {
      const state = await dailyPaymentsApi.cancel(selectedId);
      setJob(state);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "لغو ناموفق بود");
    }
  }

  async function exportVoucher() {
    if (!selectedId) return;
    setBusy("export");
    setError(null);
    try {
      const check = await downloadVoucherFile(selectedId);
      setExportInfo(
        check.totalsMatch
          ? `سند دانلود شد — ${formatNumber(check.lineCount)} قلم، جمع بدهکار ${formatRial(check.debitTotal)} (برابر جمع فایل ورودی ✓)`
          : "سند دانلود شد ولی جمع بدهکار با فایل ورودی نمی‌خواند!"
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "دانلود ناموفق بود");
    } finally {
      setBusy(null);
    }
  }

  const rows = detail?.rows ?? [];
  const unresolved = (row: BatchDetail["rows"][number]) => !row.level4_code || row.flags.includes("sheba_missing") || row.flags.includes("project_no_code");
  const visibleRows = filterUnresolved ? rows.filter(unresolved) : rows;
  const unresolvedCount = rows.filter(unresolved).length;
  const selected = batches.find((batch) => batch.id === selectedId) ?? null;
  const jobRunning = job?.job_state === "running";
  const lastRun = detail?.last_run ?? null;

  return (
    <div className="space-y-4">
      {/* نوار ابزار: آپلود + کدهای پروژه */}
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-100 bg-white p-3">
        <input ref={fileInput} type="file" accept=".xlsx,.xlsm" className="hidden" id="dp-upload" aria-label="فایل اکسل پرداختی‌های روز"
          onChange={(event) => { const file = event.target.files?.[0]; if (file) void upload(file); }} />
        <button type="button" onClick={() => fileInput.current?.click()} disabled={busy !== null || jobRunning}
          className="h-9 rounded-lg bg-teal-600 px-4 text-xs font-medium text-white transition hover:bg-teal-700 disabled:opacity-50">
          {busy === "upload" ? "در حال آپلود…" : "آپلود فایل روز (xlsx)"}
        </button>
        <button type="button" onClick={() => setCodesOpen(true)} className="h-9 rounded-lg border border-slate-200 px-4 text-xs text-slate-600 transition hover:bg-slate-50">
          کدهای پروژه
        </button>
        {selected && (
          <span className="mr-auto text-[11px] text-slate-500">
            فایل انتخابی: <b className="text-slate-700">{selected.filename}</b> · <StatusChip status={selected.status} />
          </span>
        )}
      </div>

      {error && <p className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700">{error}</p>}
      {detail?.warnings?.length ? (
        <ul className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
          {detail.warnings.map((warning, index) => (
            <li key={index}>⚠️ {WARNING_TEXT[warning.code] ?? warning.code}</li>
          ))}
        </ul>
      ) : null}

      {job && <JobPanel job={job} onCancel={cancelJob} />}

      {/* فهرست batchها */}
      <div className="overflow-hidden rounded-xl border border-slate-100 bg-white">
        <table className="w-full text-right text-xs">
          <thead className="bg-slate-50 text-[11px] text-slate-500">
            <tr>
              <th className="p-2">فایل</th>
              <th className="p-2">وضعیت</th>
              <th className="p-2">ردیف‌ها</th>
              <th className="p-2">اقلام سند</th>
              <th className="p-2">جمع هزینه</th>
              <th className="p-2">تاریخ آپلود</th>
              <th className="p-2"></th>
            </tr>
          </thead>
          <tbody>
            {batches.map((batch) => (
              <tr key={batch.id} className={`border-t border-slate-100 transition ${batch.id === selectedId ? "bg-teal-50/60" : "hover:bg-slate-50"}`}>
                <td className="p-2 font-medium text-slate-700">{batch.filename}</td>
                <td className="p-2"><StatusChip status={batch.status} /></td>
                <td className="p-2 text-slate-600">{formatNumber(batch.row_count)}</td>
                <td className="p-2 text-slate-600">{formatNumber(batch.line_count)}</td>
                <td className="p-2 text-slate-600">{formatRial(batch.input_total)}</td>
                <td className="p-2 text-slate-500">{formatDateTime(batch.created_at)}</td>
                <td className="p-2">
                  <button type="button" onClick={() => { prevJobState.current = null; setSelectedId(batch.id); }} className="rounded-lg border border-slate-200 px-2 py-1 text-[11px] text-slate-600 transition hover:bg-slate-50">
                    انتخاب
                  </button>
                </td>
              </tr>
            ))}
            {!loading && !batches.length && (
              <tr><td className="p-4 text-center text-slate-400" colSpan={7}>هنوز فایلی آپلود نشده — فایل اکسل روز را آپلود کنید.</td></tr>
            )}
            {loading && (
              <tr><td className="p-4 text-center text-slate-400" colSpan={7}>در حال بارگذاری…</td></tr>
            )}
          </tbody>
        </table>
      </div>

      {detail && (
        <>
          {/* عملیات روی batch انتخابی */}
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-100 bg-white p-3">
            <button type="button" onClick={() => startJob("preview")} disabled={busy !== null || jobRunning}
              className="h-9 rounded-lg border border-teal-300 bg-teal-50 px-4 text-xs font-medium text-teal-800 transition hover:bg-teal-100 disabled:opacity-50"
              title="تطبیق نام اشخاص (نام مستعار → دقیق → فازی → پیشنهاد هوش) و کد پروژه‌ها">
              {busy === "preview" ? "در حال شروع…" : "۱) پیش‌نمایش و تطبیق"}
            </button>
            <button type="button" onClick={() => startJob("run")} disabled={busy !== null || jobRunning}
              className="h-9 rounded-lg border border-teal-300 bg-teal-50 px-4 text-xs font-medium text-teal-800 transition hover:bg-teal-100 disabled:opacity-50"
              title="مانده و شبا از راهکاران + تعیین کد معین + ساخت اقلام سند">
              {busy === "run" ? "در حال شروع…" : "۲) اجرا و ساخت سند"}
            </button>
            <button type="button" onClick={exportVoucher} disabled={busy !== null || !detail.line_count}
              className="h-9 rounded-lg border border-slate-200 px-4 text-xs text-slate-600 transition hover:bg-slate-50 disabled:opacity-50">
              {busy === "export" ? "در حال دانلود…" : "۳) دانلود فایل سند"}
            </button>
            <label className="mr-auto flex items-center gap-1.5 text-[11px] text-slate-500">
              <input type="checkbox" checked={filterUnresolved} onChange={(event) => setFilterUnresolved(event.target.checked)} className="accent-teal-600" />
              فقط ردیف‌های نیازمند توجه ({formatNumber(unresolvedCount)})
            </label>
          </div>

          {lastRun && !jobRunning && (
            <p className={`rounded-xl border p-3 text-xs ${lastRun.totals_match ? "border-emerald-200 bg-emerald-50 text-emerald-800" : "border-red-200 bg-red-50 text-red-700"}`}>
              آخرین اجرا: {formatNumber(lastRun.line_count)} قلم · جمع بدهکار {formatRial(lastRun.debit_total)}
              {lastRun.totals_match ? " · برابر جمع فایل ورودی ✓" : " · ⚠️ با جمع فایل ورودی نمی‌خواند"}
            </p>
          )}
          {exportInfo && <p className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">{exportInfo}</p>}

          {/* ردیف‌های پارس‌شده + وضعیت تطبیق */}
          <div className="overflow-x-auto rounded-xl border border-slate-100 bg-white">
            <table className="w-full min-w-[820px] text-right text-xs">
              <thead className="bg-slate-50 text-[11px] text-slate-500">
                <tr>
                  <th className="p-2">#</th>
                  <th className="p-2">شخص / شرح پرداختی</th>
                  <th className="p-2">پروژه</th>
                  <th className="p-2">تاریخ</th>
                  <th className="p-2">مبلغ</th>
                  <th className="p-2">تطبیق</th>
                  <th className="p-2">کد سطح ۴</th>
                  <th className="p-2">پرچم‌ها</th>
                  <th className="p-2"></th>
                </tr>
              </thead>
              <tbody>
                {visibleRows.map((row) => (
                  <tr key={row.id} className="border-t border-slate-100 hover:bg-slate-50">
                    <td className="p-2 text-slate-400">{formatNumber(row.row_no)}</td>
                    <td className="p-2">
                      <span className="font-medium text-slate-700">{row.raw_name}</span>
                      {row.matched_name && row.matched_name !== row.raw_name && (
                        <span className="block text-[10px] text-slate-400">→ {row.matched_name}</span>
                      )}
                    </td>
                    <td className="p-2 text-slate-600">
                      {row.project_name}
                      {row.project_code ? <span className="block font-mono text-[10px] text-teal-700" dir="ltr">{row.project_code}</span> : <span className="block text-[10px] text-amber-600">بدون کد سطح ۵</span>}
                    </td>
                    <td className="p-2 text-slate-500" dir="ltr">{row.voucher_date}</td>
                    <td className="p-2 text-slate-600">{formatRial(row.amount)}</td>
                    <td className="p-2"><MatchChip source={row.match_source} confirmed={row.confirmed} /></td>
                    <td className="p-2 font-mono text-slate-600" dir="ltr">{row.level4_code ?? "—"}</td>
                    <td className="p-2">
                      <FlagChipsInline flags={row.flags} />
                    </td>
                    <td className="p-2">
                      <button type="button" onClick={() => setEditRow(row)} disabled={jobRunning} className="rounded-lg border border-slate-200 px-2 py-1 text-[11px] text-slate-600 transition hover:bg-slate-50 disabled:opacity-50">
                        ویرایش
                      </button>
                    </td>
                  </tr>
                ))}
                {!visibleRows.length && (
                  <tr><td className="p-4 text-center text-slate-400" colSpan={9}>ردیفی برای نمایش نیست — اول «پیش‌نمایش و تطبیق» را بزنید.</td></tr>
                )}
              </tbody>
            </table>
          </div>

          {/* اقلام سند ساخته‌شده */}
          {detail.lines.length > 0 && (
            <details className="rounded-xl border border-slate-100 bg-white" open>
              <summary className="cursor-pointer p-3 text-xs font-bold text-slate-700">اقلام سند ({formatNumber(detail.line_count)} قلم — یک سند واحد)</summary>
              <div className="overflow-x-auto border-t border-slate-100">
                <table className="w-full min-w-[820px] text-right text-xs">
                  <thead className="bg-slate-50 text-[11px] text-slate-500">
                    <tr>
                      <th className="p-2">ردیف قلم</th>
                      <th className="p-2">کد معین</th>
                      <th className="p-2">سطح ۴</th>
                      <th className="p-2">سطح ۵</th>
                      <th className="p-2">بدهکار</th>
                      <th className="p-2">شرح قلم</th>
                      <th className="p-2">پرچم‌ها</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.lines.map((line) => (
                      <tr key={line.id} className="border-t border-slate-100">
                        <td className="p-2 text-slate-400">{formatNumber(line.line_no)}</td>
                        <td className="p-2 font-mono text-slate-600" dir="ltr">{line.moein_code}</td>
                        <td className="p-2 font-mono text-slate-600" dir="ltr">{line.level4_code ?? "—"}</td>
                        <td className="p-2 font-mono text-slate-600" dir="ltr">{line.level5_code ?? "—"}</td>
                        <td className="p-2 text-slate-600">{formatRial(line.debit)}</td>
                        <td className="max-w-72 truncate p-2 text-slate-500" title={line.description}>{line.description}</td>
                        <td className="p-2"><FlagChipsInline flags={line.flags} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          )}
        </>
      )}

      {editRow && detail && (
        <RowEditDialog batchId={detail.id} row={editRow} onClose={() => setEditRow(null)} onSaved={() => detail && loadDetail(detail.id)} />
      )}
      {codesOpen && <ProjectCodesDialog onClose={() => setCodesOpen(false)} />}
    </div>
  );
}

function FlagChipsInline({ flags }: { flags: string[] }) {
  if (!flags.length) return <span className="text-slate-300">—</span>;
  return (
    <span className="flex flex-wrap gap-1">
      {flags.map((flag) => (
        <span key={flag} className="inline-block rounded-full border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] text-slate-600">
          {FLAG_LABEL[flag] ?? flag}
        </span>
      ))}
    </span>
  );
}
