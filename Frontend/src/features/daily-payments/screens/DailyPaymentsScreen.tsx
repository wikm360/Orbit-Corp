"use client";

/** صفحه‌ی پرداختی‌های روزانه: آپلود فایل روز → اجرا (job پس‌زمینه با مراحل به سبک چت) → اصلاح دستی
 *  → دانلود سند راهکاران. قواعد کسب‌وکار (R1–R12) سمت بک‌اند است؛ این صفحه فقط گردش کاربر را ران می‌کند.
 *  وضعیت job در سرور ذخیره می‌شود و این صفحه با poll دنبالش می‌کند — رفرش/رفت‌وبرگشت چیزی را از دست نمی‌دهد. */

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { cn } from "@/shared/lib/utils";
import { PageHeader } from "@/shared/ui";

import { dailyPaymentsApi, downloadVoucherFile } from "../api/dailyPaymentsApi";
import { runSoon } from "../lib/defer";
import { formatDateTime, formatNumber, formatRial, toFa } from "../lib/format";
import type { Batch, BatchDetail, JobState } from "../types";
import "../daily-payments.css";
import { JobTrace } from "../components/JobTrace";
import { ProjectCodesDialog } from "../components/ProjectCodesDialog";
import { RowEditDialog } from "../components/RowEditDialog";
import { FlagChips, MatchChip, StatusChip } from "../components/ui";
import { ATTENTION_FLAGS } from "../lib/format";

const WARNING_TEXT: Record<string, string> = {
  duplicate_upload: "این فایل قبلاً آپلود شده است.",
  total_mismatch: "جمع ستون هزینه با ردیف «جمع» فایل اختلاف دارد.",
};

/** یک خط وضعیت واحد به‌جای بنرهای جدا برای «اجرای قبلی» و «نتیجهٔ دانلود». */
function statusOf(
  exportInfo: string | null,
  lastRun: BatchDetail["last_run"],
  jobRunning: boolean
): { text: string; tone: "mint" | "danger" } | null {
  if (exportInfo) return { text: exportInfo, tone: exportInfo.includes("نمی‌خواند") ? "danger" : "mint" };
  if (lastRun && !jobRunning) {
    const text = `اجرای قبلی: ${formatNumber(lastRun.line_count)} قلم · جمع بدهکار ${formatRial(lastRun.debit_total)}${
      lastRun.totals_match ? " · ✓ برابر جمع فایل ورودی" : " · با جمع فایل ورودی نمی‌خواند"
    }`;
    return { text, tone: lastRun.totals_match ? "mint" : "danger" };
  }
  return null;
}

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
  const [tab, setTab] = useState<"rows" | "lines">("rows");
  const [runEpoch, setRunEpoch] = useState(0); // هر اجرای تازه، مراحل را از نو (باز) mount می‌کند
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
    return runSoon(() => {
      setExportInfo(null);
      if (selectedId) void loadDetail(selectedId);
      else setDetail(null);
    });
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
      setRunEpoch((epoch) => epoch + 1);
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
          ? `سند دانلود شد — ${formatNumber(check.lineCount)} قلم · جمع بدهکار ${formatRial(check.debitTotal)} · ✓`
          : "سند دانلود شد ولی جمع بدهکار با فایل ورودی نمی‌خواند!"
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "دانلود ناموفق بود");
    } finally {
      setBusy(null);
    }
  }

  const rows = detail?.rows ?? [];
  const unresolved = (row: BatchDetail["rows"][number]) => !row.level4_code || row.flags.some((flag) => ATTENTION_FLAGS.has(flag));
  const visibleRows = filterUnresolved ? rows.filter(unresolved) : rows;
  const unresolvedCount = rows.filter(unresolved).length;
  const jobRunning = job?.job_state === "running";
  const status = statusOf(exportInfo, detail?.last_run ?? null, Boolean(jobRunning));
  const hasBatches = batches.length > 0;
  const selectedBatch = batches.find((batch) => batch.id === selectedId) ?? null;

  return (
    <>
      <PageHeader
        eyebrow="مالی"
        title="پرداختی‌های روزانه"
        description="آپلود فایل اکسل روز، تطبیق خودکار اشخاص و پروژه‌ها، ساخت یک سند واحد راهکاران"
        actions={
          <>
            <input
              ref={fileInput}
              type="file"
              accept=".xlsx,.xlsm"
              className="hidden"
              id="dp-upload"
              aria-label="فایل اکسل پرداختی‌های روز"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) void upload(file);
              }}
            />
            <Button variant="secondary" size="sm" onClick={() => setCodesOpen(true)}>
              کدهای پروژه
            </Button>
            <Button size="sm" onClick={() => fileInput.current?.click()} isLoading={busy === "upload"} disabled={busy !== null || jobRunning}>
              آپلود فایل روز
            </Button>
          </>
        }
      />

      {error && (
        <p className="hp-inline-alert" role="alert">
          {error}
        </p>
      )}

      {loading && !hasBatches ? (
        <div className="hp-skeleton dp-skeleton" aria-hidden="true" />
      ) : !hasBatches ? (
        <section className="hp-empty-state">
          <p>هنوز فایلی آپلود نشده است.</p>
          <p>فایل اکسل پرداختی‌های روز را آپلود کنید تا تطبیق و ساخت سند شروع شود.</p>
        </section>
      ) : (
        <nav className="dp-files" aria-label="فایل‌های آپلودشده">
          {batches.map((batch) => (
            <button
              key={batch.id}
              type="button"
              onClick={() => {
                prevJobState.current = null;
                setSelectedId(batch.id);
              }}
              aria-pressed={batch.id === selectedId}
              className={cn("dp-file", batch.id === selectedId && "dp-file--selected")}
              title={`${batch.filename} · ${formatDateTime(batch.created_at)}`}
            >
              <span className="dp-file__name">{batch.filename}</span>
              <span className="dp-file__meta">
                <span className={cn("dp-dot", `dp-dot--${batch.status}`)} aria-hidden="true" />
                {formatDateTime(batch.created_at)}
              </span>
            </button>
          ))}
        </nav>
      )}

      {detail && (
        <>
          <section className="hp-panel dp-bench" aria-label="خلاصه و اجرا">
            <div className="dp-bench__top">
              <div className="dp-bench__title">
                <h2 className="dp-bench__file">{selectedBatch?.filename ?? detail.filename}</h2>
                <StatusChip status={detail.status} />
              </div>
              <div className="dp-actions">
                <Button variant="secondary" size="sm" onClick={exportVoucher} isLoading={busy === "export"} disabled={busy !== null || !detail.line_count}>
                  دانلود فایل سند
                </Button>
                <Button
                  size="sm"
                  onClick={() => startJob("run")}
                  isLoading={busy === "run"}
                  disabled={busy !== null || jobRunning}
                  title="تطبیق اشخاص و پروژه‌ها + مانده و شبا از راهکاران + تعیین کد معین + ساخت اقلام سند — همه در یک اجرا"
                >
                  {jobRunning && job?.job_type === "run" ? "در حال اجرا…" : "اجرای کامل و ساخت سند"}
                </Button>
              </div>
            </div>

            <dl className="dp-metrics">
              <div>
                <dt>ردیف‌ها</dt>
                <dd>{formatNumber(detail.row_count)}</dd>
              </div>
              <div>
                <dt>اقلام سند</dt>
                <dd>{formatNumber(detail.line_count)}</dd>
              </div>
              <div>
                <dt>جمع هزینهٔ فایل</dt>
                <dd>{formatRial(detail.input_total)}</dd>
              </div>
            </dl>

            {detail.warnings?.length ? (
              <div className="dp-warn" role="status">
                {detail.warnings.map((warning, index) => (
                  <span key={index}>⚠ {WARNING_TEXT[warning.code] ?? warning.code}</span>
                ))}
              </div>
            ) : null}

            <JobTrace key={runEpoch} job={job} onCancel={cancelJob} disabled={busy !== null} />

            {status && <p className={cn("dp-statusline", `dp-statusline--${status.tone}`)}>{status.text}</p>}
          </section>

          <section className="hp-panel dp-results">
            <div className="dp-toolbar">
              <div className="dp-tabs" role="tablist" aria-label="نمایش نتایج">
                <button type="button" role="tab" aria-selected={tab === "rows"} className="dp-tab" onClick={() => setTab("rows")}>
                  ردیف‌های فایل <span className="dp-tab__count">{formatNumber(rows.length)}</span>
                </button>
                <button type="button" role="tab" aria-selected={tab === "lines"} className="dp-tab" onClick={() => setTab("lines")} disabled={!detail.lines.length}>
                  اقلام سند <span className="dp-tab__count">{formatNumber(detail.line_count)}</span>
                </button>
              </div>
              {tab === "rows" && unresolvedCount > 0 && (
                <button type="button" className="dp-toggle" aria-pressed={filterUnresolved} onClick={() => setFilterUnresolved((current) => !current)}>
                  {filterUnresolved ? "نمایش همه" : `فقط نیازمند توجه (${formatNumber(unresolvedCount)})`}
                </button>
              )}
            </div>

            {tab === "rows" ? (
              <div className="dp-scroll">
                <table className="dp-table dp-table--rows">
                  <thead>
                    <tr>
                      <th>شخص / شرح پرداختی</th>
                      <th>پروژه</th>
                      <th>مبلغ (ریال)</th>
                      <th>وضعیت تطبیق</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {visibleRows.map((row) => (
                      <tr key={row.id} className={cn(unresolved(row) && "dp-row--attention")}>
                        <td data-label="شخص">
                          <span className="dp-cellmain">{row.raw_name}</span>
                          {row.matched_name && row.matched_name !== row.raw_name && <span className="dp-cellsub">← {row.matched_name}</span>}
                          {row.level4_code && (
                            <span className="dp-code" dir="ltr">
                              {row.level4_code}
                            </span>
                          )}
                        </td>
                        <td data-label="پروژه">
                          {row.project_name ? <span className="dp-cellmain dp-cellmain--soft">{row.project_name}</span> : <span className="dp-empty-cell">—</span>}
                          {row.project_code ? (
                            <span className="dp-code" dir="ltr">
                              {row.project_code}
                            </span>
                          ) : row.project_name ? (
                            <button type="button" className="dp-linkbtn" onClick={() => setEditRow(row)} disabled={jobRunning}>
                              {row.project_candidates?.length ? `انتخاب از ${formatNumber(row.project_candidates.length)} نامزد` : "بدون کد سطح ۵ — ثبت کد"}
                            </button>
                          ) : null}
                        </td>
                        <td data-label="مبلغ" className="dp-amount">
                          <span className="dp-num">{formatNumber(row.amount)}</span>
                          <span className="dp-cellsub" dir="ltr">
                            {toFa(row.voucher_date)}
                          </span>
                        </td>
                        <td data-label="وضعیت">
                          <MatchChip source={row.match_source} confirmed={row.confirmed} />
                          <FlagChips flags={row.flags} />
                        </td>
                        <td className="dp-actioncell">
                          <button type="button" onClick={() => setEditRow(row)} disabled={jobRunning} className="dp-rowbtn">
                            ویرایش
                          </button>
                        </td>
                      </tr>
                    ))}
                    {!visibleRows.length && (
                      <tr className="dp-emptyrow">
                        <td colSpan={5} className="dp-empty-cell">
                          {rows.length ? "همهٔ ردیف‌ها مرتب‌اند." : "ردیفی برای نمایش نیست — اول «اجرای کامل و ساخت سند» را بزنید."}
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="dp-scroll">
                <table className="dp-table dp-table--lines">
                  <thead>
                    <tr>
                      <th>معین</th>
                      <th>سطح ۴</th>
                      <th>سطح ۵</th>
                      <th>بدهکار</th>
                      <th>شرح قلم</th>
                      <th>نکات</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.lines.map((line) => (
                      <tr key={line.id}>
                        <td data-label="معین" className="dp-codecell" dir="ltr">
                          {line.moein_code}
                        </td>
                        <td data-label="سطح ۴" className="dp-codecell" dir="ltr">
                          {line.level4_code ?? "—"}
                        </td>
                        <td data-label="سطح ۵" className="dp-codecell" dir="ltr">
                          {line.level5_code ?? "—"}
                        </td>
                        <td data-label="بدهکار" className="dp-num">
                          {formatRial(line.debit)}
                        </td>
                        <td data-label="شرح" className="dp-desc" title={line.description}>
                          {line.description}
                        </td>
                        <td data-label="نکات">
                          <FlagChips flags={line.flags} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      {editRow && detail && (
        <RowEditDialog key={editRow.id} batchId={detail.id} row={editRow} onClose={() => setEditRow(null)} onSaved={() => detail && loadDetail(detail.id)} />
      )}
      {codesOpen && <ProjectCodesDialog onClose={() => setCodesOpen(false)} />}
    </>
  );
}
