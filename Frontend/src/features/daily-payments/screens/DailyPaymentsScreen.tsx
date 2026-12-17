"use client";

/** صفحه‌ی پرداختی‌های روزانه: آپلود فایل روز → اجرا (job پس‌زمینه با مراحل به سبک چت) → اصلاح دستی
 *  → دانلود سند راهکاران. قواعد کسب‌وکار (R1–R12) سمت بک‌اند است؛ این صفحه فقط گردش کاربر را ران می‌کند.
 *  وضعیت job در سرور ذخیره می‌شود و این صفحه با poll دنبالش می‌کند — رفرش/رفت‌وبرگشت چیزی را از دست نمی‌دهد. */

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { cn } from "@/shared/lib/utils";
import { PageHeader, StatCard } from "@/shared/ui";

import { dailyPaymentsApi, downloadVoucherFile } from "../api/dailyPaymentsApi";
import { runSoon } from "../lib/defer";
import { formatDateTime, formatNumber, formatRial } from "../lib/format";
import type { Batch, BatchDetail, JobState } from "../types";
import "../daily-payments.css";
import { JobTrace } from "../components/JobTrace";
import { ProjectCodesDialog } from "../components/ProjectCodesDialog";
import { RowEditDialog } from "../components/RowEditDialog";
import { FlagChips, MatchChip, StatusChip } from "../components/ui";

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
  const unresolved = (row: BatchDetail["rows"][number]) => !row.level4_code || row.flags.includes("sheba_missing") || row.flags.includes("project_no_code");
  const visibleRows = filterUnresolved ? rows.filter(unresolved) : rows;
  const unresolvedCount = rows.filter(unresolved).length;
  const jobRunning = job?.job_state === "running";
  const status = statusOf(exportInfo, detail?.last_run ?? null, Boolean(jobRunning));
  const hasBatches = batches.length > 0;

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
      {detail?.warnings?.length ? (
        <div className="dp-warn" role="status">
          {detail.warnings.map((warning, index) => (
            <span key={index}>⚠ {WARNING_TEXT[warning.code] ?? warning.code}</span>
          ))}
        </div>
      ) : null}

      {loading && !hasBatches ? (
        <div className="hp-skeleton dp-skeleton" aria-hidden="true" />
      ) : !hasBatches ? (
        <section className="hp-empty-state">
          <p>هنوز فایلی آپلود نشده است.</p>
          <p>فایل اکسل پرداختی‌های روز را آپلود کنید تا تطبیق و ساخت سند شروع شود.</p>
        </section>
      ) : (
        <section className="hp-panel" aria-label="فایل‌های آپلودشده">
          <div className="dp-batch-list">
            {batches.map((batch) => (
              <button
                key={batch.id}
                type="button"
                onClick={() => {
                  prevJobState.current = null;
                  setSelectedId(batch.id);
                }}
                aria-pressed={batch.id === selectedId}
                className={cn("dp-batch", batch.id === selectedId && "dp-batch--selected")}
              >
                <span className="dp-batch__name">
                  <span className="dp-batch__file">{batch.filename}</span>
                  <span className="dp-batch__meta">{formatDateTime(batch.created_at)}</span>
                </span>
                <StatusChip status={batch.status} />
                <span className="dp-batch__nums">
                  <span>{formatNumber(batch.row_count)} ردیف</span>
                  <span>{formatRial(batch.input_total)}</span>
                </span>
              </button>
            ))}
          </div>
        </section>
      )}

      {detail && (
        <>
          <div className="hp-stat-grid" aria-label="خلاصهٔ فایل انتخاب‌شده">
            <StatCard label="ردیف‌ها" value={formatNumber(detail.row_count)} />
            <StatCard label="اقلام سند" value={formatNumber(detail.line_count)} tone="violet" />
            <StatCard label="جمع هزینهٔ فایل" value={formatRial(detail.input_total)} />
          </div>

          <section className="hp-panel dp-run">
            <div className="dp-actions">
              <Button
                onClick={() => startJob("run")}
                isLoading={busy === "run"}
                disabled={busy !== null || jobRunning}
                title="تطبیق اشخاص و پروژه‌ها + مانده و شبا از راهکاران + تعیین کد معین + ساخت اقلام سند — همه در یک اجرا"
              >
                {jobRunning && job?.job_type === "run" ? "در حال اجرا…" : "اجرای کامل و ساخت سند"}
              </Button>
              <Button variant="secondary" onClick={exportVoucher} isLoading={busy === "export"} disabled={busy !== null || !detail.line_count}>
                دانلود فایل سند
              </Button>
              <button
                type="button"
                className="dp-toggle"
                aria-pressed={filterUnresolved}
                onClick={() => setFilterUnresolved((current) => !current)}
                style={{ marginInlineStart: "auto" }}
              >
                فقط نیازمند توجه ({formatNumber(unresolvedCount)})
              </button>
            </div>

            <JobTrace key={runEpoch} job={job} onCancel={cancelJob} disabled={busy !== null} />

            {status && <p className={cn("dp-statusline", `dp-statusline--${status.tone}`)}>{status.text}</p>}
          </section>

          <section className="hp-panel">
            <div className="hp-panel__heading">
              <h2 className="hp-panel__title">ردیف‌های فایل</h2>
              {filterUnresolved && (
                <p className="hp-panel__description" style={{ margin: 0 }}>
                  فقط ردیف‌های نیازمند توجه
                </p>
              )}
            </div>
            <div className="dp-scroll">
              <table className="dp-table">
                <thead>
                  <tr>
                    <th>شخص / شرح پرداختی</th>
                    <th>پروژه</th>
                    <th>تاریخ</th>
                    <th>مبلغ</th>
                    <th>تطبیق</th>
                    <th>سطح ۴</th>
                    <th>نکات</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {visibleRows.map((row) => (
                    <tr key={row.id}>
                      <td>
                        <span className="dp-cellmain">{row.raw_name}</span>
                        {row.matched_name && row.matched_name !== row.raw_name && <span className="dp-cellsub">→ {row.matched_name}</span>}
                      </td>
                      <td>
                        {row.project_name ? (
                          <>
                            <span>{row.project_name}</span>
                            {row.project_code && (
                              <span className="dp-cellsub dp-code" dir="ltr">
                                {row.project_code}
                              </span>
                            )}
                          </>
                        ) : (
                          <span className="dp-empty-cell">—</span>
                        )}
                        {!row.project_code && row.project_name ? <span className="dp-cellsub dp-cellsub--warn">بدون کد سطح ۵</span> : null}
                      </td>
                      <td dir="ltr">{row.voucher_date}</td>
                      <td className="dp-num">{formatRial(row.amount)}</td>
                      <td>
                        <MatchChip source={row.match_source} confirmed={row.confirmed} />
                      </td>
                      <td className="dp-code" dir="ltr">
                        {row.level4_code ?? "—"}
                      </td>
                      <td>
                        <FlagChips flags={row.flags} />
                      </td>
                      <td>
                        <button type="button" onClick={() => setEditRow(row)} disabled={jobRunning} className="dp-rowbtn">
                          ویرایش
                        </button>
                      </td>
                    </tr>
                  ))}
                  {!visibleRows.length && (
                    <tr>
                      <td colSpan={8} className="dp-empty-cell" style={{ textAlign: "center", padding: "var(--sp-4)" }}>
                        ردیفی برای نمایش نیست — اول «اجرای کامل و ساخت سند» را بزنید.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>

          {detail.lines.length > 0 && (
            <section className="hp-panel">
              <div className="hp-panel__heading">
                <h2 className="hp-panel__title">اقلام سند</h2>
                <p className="hp-panel__description" style={{ margin: 0 }}>
                  {formatNumber(detail.line_count)} قلم — یک سند واحد
                </p>
              </div>
              <div className="dp-scroll">
                <table className="dp-table">
                  <thead>
                    <tr>
                      <th>کد معین</th>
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
                        <td className="dp-code" dir="ltr">
                          {line.moein_code}
                        </td>
                        <td className="dp-code" dir="ltr">
                          {line.level4_code ?? "—"}
                        </td>
                        <td className="dp-code" dir="ltr">
                          {line.level5_code ?? "—"}
                        </td>
                        <td className="dp-num">{formatRial(line.debit)}</td>
                        <td
                          className="dp-cellsub"
                          style={{ maxWidth: 280, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}
                          title={line.description}
                        >
                          {line.description}
                        </td>
                        <td>
                          <FlagChips flags={line.flags} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}

      {editRow && detail && (
        <RowEditDialog key={editRow.id} batchId={detail.id} row={editRow} onClose={() => setEditRow(null)} onSaved={() => detail && loadDetail(detail.id)} />
      )}
      {codesOpen && <ProjectCodesDialog onClose={() => setCodesOpen(false)} />}
    </>
  );
}
