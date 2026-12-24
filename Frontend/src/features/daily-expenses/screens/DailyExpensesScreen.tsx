"use client";

/** صفحه‌ی هزینه‌های روزانه: فاکتورهای روز را با صدا یا متن بگویید → تحلیل (مدل متن را تمیز و به فاکتورها تقسیم می‌کند؛ اعداد و
 *  تاریخ‌ها را کد قطعی می‌خواند) → بازبینی/اصلاح → ساخت یک سند راهکاران → دانلود اکسل.
 *  قواعد حسابداری سمت بک‌اند است؛ این صفحه فقط گردش کاربر را اجرا می‌کند. وضعیت job در سرور ذخیره می‌شود و این صفحه با poll
 *  دنبالش می‌کند — رفرش/رفت‌وبرگشت چیزی را از دست نمی‌دهد. */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import type { RecordedVoice } from "@/features/chat/hooks/useVoiceRecorder";
import { runSoon } from "@/features/daily-payments/lib/defer";
import { Button } from "@/shared/components/ui/Button";
import { cn } from "@/shared/lib/utils";
import { PageHeader, StatusPill } from "@/shared/ui";

import { dailyExpensesApi, downloadVoucherFile } from "../api/dailyExpensesApi";
import { EntryEditDialog } from "../components/EntryEditDialog";
import { ExpenseJobTrace } from "../components/ExpenseJobTrace";
import { VoiceCapture } from "../components/VoiceCapture";
import { VoucherEditDialog } from "../components/VoucherEditDialog";
import { ExpenseSourceChip, FlagChips, PersonChip, StatusChip } from "../components/ui";
import "../../daily-payments/daily-payments.css";
import "../daily-expenses.css";
import { ATTENTION_FLAGS, NEEDS_CONFIRMATION, formatDateTime, formatNumber, formatRial, toFa, warningText } from "../lib/format";
import type { BatchDetail, Entry, ExpenseMoein, JobState } from "../types";

const EMPTY_HINT = "مثال: «شماره سند هزار و چهارصد و پنج دو صفر چهل و هفت یازده، پروژه زرند-سیریز، در وجه … یک فقره فاکتور خوراکی به مبلغ … مورخ بیست و یک مهرماه …». چند فاکتور را پشت‌سرهم بگویید.";

/** «نیازمند توجه»: مشکل واقعی در فاکتور، یا تطبیق خودکاری که هنوز تأیید نشده. */
function needsAttention(entry: Entry): boolean {
  if (!entry.level4_code || !entry.expense_moein || entry.amount === null) return true;
  if (entry.flags.some((flag) => ATTENTION_FLAGS.has(flag))) return true;
  return Boolean(entry.match_source && NEEDS_CONFIRMATION.has(entry.match_source) && !entry.confirmed);
}

/** چیزهایی که ساخت سند را قطعاً متوقف می‌کنند (همان شرط‌های بک‌اند). */
function blockers(detail: BatchDetail): string[] {
  const out: string[] = [];
  if (!detail.entries.length) out.push("هنوز فاکتوری تحلیل نشده");
  for (const entry of detail.entries) {
    if (entry.amount === null || Number(entry.amount) <= 0) out.push(`فاکتور ${toFa(String(entry.entry_no))}: مبلغ نامشخص`);
    if (!entry.expense_moein) out.push(`فاکتور ${toFa(String(entry.entry_no))}: نوع هزینه (معین) نامشخص`);
  }
  if (detail.entries.length && !detail.voucher_date) out.push("تاریخ سند نامشخص");
  return out;
}

function batchTitle(batch: { sub_number: string | null; transcript: string; created_at: string }): string {
  if (batch.sub_number) return batch.sub_number;
  const text = batch.transcript.trim();
  return text ? `${text.slice(0, 26)}${text.length > 26 ? "…" : ""}` : "سند خالی";
}

export function DailyExpensesScreen() {
  const [batches, setBatches] = useState<BatchDetailLite[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<BatchDetail | null>(null);
  const [job, setJob] = useState<JobState | null>(null);
  const [moeins, setMoeins] = useState<ExpenseMoein[]>([]);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [exportInfo, setExportInfo] = useState<string | null>(null);
  const [editEntry, setEditEntry] = useState<Entry | null>(null);
  const [voucherOpen, setVoucherOpen] = useState(false);
  const [onlyAttention, setOnlyAttention] = useState(false);
  const [tab, setTab] = useState<"entries" | "lines">("entries");
  const [runEpoch, setRunEpoch] = useState(0);
  const prevJobState = useRef<string | null>(null);

  const loadBatches = useCallback(async () => {
    try {
      const page = await dailyExpensesApi.list();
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
      setDetail(await dailyExpensesApi.get(id));
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "دریافت جزئیات ناموفق بود");
    }
  }, []);

  useEffect(() => runSoon(() => void loadBatches()), [loadBatches]);
  useEffect(
    () =>
      runSoon(() => {
        dailyExpensesApi.moeins().then((list) => setMoeins(list.filter((m) => m.enabled))).catch(() => {});
      }),
    [],
  );

  useEffect(
    () =>
      runSoon(() => {
        setExportInfo(null);
        if (selectedId) void loadDetail(selectedId);
        else setDetail(null);
      }),
    [selectedId, loadDetail],
  );

  // رونوشت سرور (بعد از ضبط صدا/ذخیره) به پیش‌نویس متن می‌رسد؛ ویرایش ذخیره‌نشدهٔ کاربر با refetchهای دیگر (پایان job) دست نمی‌خورد.
  const serverTranscript = detail?.transcript ?? "";
  const detailId = detail?.id ?? null;
  useEffect(() => runSoon(() => setDraft(serverTranscript)), [detailId, serverTranscript]);

  // وضعیت job همیشه از سرور خوانده می‌شود؛ اگر کاری در حال اجرا باشد polling ادامه دارد.
  useEffect(() => {
    if (!selectedId) return;
    let stopped = false;
    let timer: number | undefined;
    const tick = async () => {
      try {
        const state = await dailyExpensesApi.job(selectedId);
        if (stopped) return;
        setJob(state);
        if (prevJobState.current === "running" && state.job_state !== "running") {
          await loadDetail(selectedId);
          await loadBatches();
          if (state.job_type === "analyze" && state.job_state === "done") setTab("entries");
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

  const jobRunning = job?.job_state === "running";
  const dirty = Boolean(detail) && draft.trim() !== (detail?.transcript ?? "").trim();

  /** متن ویرایش‌شده باید قبل از هر عملیات سمت سرور ذخیره شود (ضبط صدا به رونوشت سرور اضافه می‌کند). */
  async function ensureSaved(): Promise<void> {
    if (!detail || !dirty) return;
    setDetail(await dailyExpensesApi.update(detail.id, { transcript: draft }));
  }

  async function createBatch() {
    setBusy("create");
    setError(null);
    try {
      const created = await dailyExpensesApi.create({});
      prevJobState.current = null;
      await loadBatches();
      setSelectedId(created.id);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "ساخت سند ناموفق بود");
    } finally {
      setBusy(null);
    }
  }

  async function saveText() {
    setBusy("save");
    setError(null);
    try {
      await ensureSaved();
      await loadBatches();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "ذخیره ناموفق بود");
    } finally {
      setBusy(null);
    }
  }

  const uploadClip = useCallback(
    async (voice: RecordedVoice) => {
      if (!detail) return;
      setBusy("voice");
      setError(null);
      try {
        if (draft.trim() !== detail.transcript.trim()) await dailyExpensesApi.update(detail.id, { transcript: draft });
        const result = await dailyExpensesApi.addVoice(detail.id, voice.wav, voice.durationSeconds);
        await loadDetail(result.batch.id);
        await loadBatches();
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "تبدیل صدا به متن ناموفق بود");
      } finally {
        setBusy(null);
      }
    },
    [detail, draft, loadBatches, loadDetail],
  );

  async function startJob(kind: "analyze" | "run") {
    if (!detail) return;
    setBusy(kind);
    setError(null);
    setExportInfo(null);
    try {
      await ensureSaved();
      const state = await dailyExpensesApi[kind](detail.id);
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
    if (!detail) return;
    try {
      setJob(await dailyExpensesApi.cancel(detail.id));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "لغو ناموفق بود");
    }
  }

  async function exportVoucher() {
    if (!detail) return;
    setBusy("export");
    setError(null);
    try {
      const check = await downloadVoucherFile(detail.id);
      setExportInfo(
        check.balanced
          ? `سند دانلود شد — ${formatNumber(check.lineCount)} قلم · جمع بدهکار = جمع بستانکار = ${formatRial(check.debitTotal)} ✓`
          : "سند دانلود شد ولی جمع بدهکار و بستانکار یا جمع فاکتورها نمی‌خواند!",
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "دانلود ناموفق بود");
    } finally {
      setBusy(null);
    }
  }

  const entries = detail?.entries ?? [];
  const moeinByCode = useMemo(() => new Map(moeins.map((m) => [m.sl_code, m])), [moeins]);
  const attentionCount = entries.filter(needsAttention).length;
  const visibleEntries = onlyAttention ? entries.filter(needsAttention) : entries;
  const problems = detail ? blockers(detail) : [];
  const lastRun = detail?.last_run ?? null;
  const hasText = Boolean((dirty ? draft : detail?.transcript ?? "").trim());

  return (
    <>
      <PageHeader
        eyebrow="مالی"
        title="هزینه‌های روزانه"
        description="فاکتورهای روز را با صدا یا متن بگویید؛ تشخیص نام‌ها، پروژه‌ها و نوع هزینه‌ها و ساخت یک سند واحد راهکاران خودکار است"
        actions={
          <Button size="sm" onClick={() => void createBatch()} isLoading={busy === "create"} disabled={busy !== null}>
            + سند جدید
          </Button>
        }
      />

      {error && (
        <p className="hp-inline-alert" role="alert">
          {error}
        </p>
      )}

      {loading && !batches.length ? (
        <div className="hp-skeleton dp-skeleton" aria-hidden="true" />
      ) : !batches.length ? (
        <section className="hp-empty-state">
          <p>هنوز سندی ساخته نشده است.</p>
          <p>«سند جدید» را بزنید، فاکتورهای روز را با صدا یا متن بگویید و «تحلیل» را بزنید.</p>
        </section>
      ) : (
        <nav className="dp-files" aria-label="سندهای هزینه">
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
              title={`${batchTitle(batch)} · ${formatDateTime(batch.created_at)}`}
            >
              <span className="dp-file__name">{batchTitle(batch)}</span>
              <span className="dp-file__meta">
                <span className={cn("dp-dot", `dp-dot--${batch.status === "analyzing" || batch.status === "processing" ? "processing" : batch.status}`)} aria-hidden="true" />
                {formatDateTime(batch.created_at)}
              </span>
            </button>
          ))}
        </nav>
      )}

      {detail && (
        <>
          <section className="hp-panel de-composer" aria-label="ورودی صوتی یا متنی">
            <div className="dp-bench__top">
              <div className="dp-bench__title">
                <h2 className="dp-bench__file" style={{ direction: "rtl" }}>گفتار / متن فاکتورها</h2>
                <StatusChip status={detail.status} />
                {detail.clips.some((clip) => clip.kind === "voice") && (
                  <StatusPill tone="neutral">{formatNumber(detail.clips.filter((clip) => clip.kind === "voice").length)} کلیپ صوتی</StatusPill>
                )}
              </div>
              <div className="dp-actions">
                <VoiceCapture onClip={(voice) => void uploadClip(voice)} onError={setError} uploading={busy === "voice"} disabled={busy !== null || jobRunning} />
              </div>
            </div>

            <label className="dp-label" htmlFor="de-transcript">
              متن (خروجی تشخیص گفتار هم اینجا می‌آید؛ غلط‌های آن را مدل در تحلیل اصلاح می‌کند. می‌توانید دستی هم بنویسید یا اصلاح کنید.)
            </label>
            <textarea
              id="de-transcript"
              className="dp-input de-textarea de-transcript"
              dir="rtl"
              rows={6}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder={EMPTY_HINT}
              disabled={jobRunning}
            />

            <div className="dp-actions">
              <Button size="sm" onClick={() => void startJob("analyze")} isLoading={busy === "analyze"} disabled={busy !== null || jobRunning || !hasText}
                title="مدل متن را تمیز و به فاکتورها تقسیم می‌کند؛ مبلغ/تاریخ/شماره را کد قطعی می‌خواند؛ شخص، پروژه و نوع هزینه تطبیق می‌خورند">
                {jobRunning && job?.job_type === "analyze" ? "در حال تحلیل…" : entries.length ? "تحلیل مجدد" : "تحلیل متن"}
              </Button>
              <Button variant="secondary" size="sm" onClick={() => void saveText()} isLoading={busy === "save"} disabled={busy !== null || jobRunning || !dirty}>
                ذخیرهٔ متن
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setVoucherOpen(true)} disabled={jobRunning}>
                مشخصات سند
              </Button>
              {entries.length > 0 && <span className="dp-cellsub">«تحلیل مجدد» فاکتورهای فعلی را با نتیجهٔ تازه جایگزین می‌کند (اصلاحات دستی از بین می‌رود).</span>}
            </div>
          </section>

          <section className="hp-panel dp-bench" aria-label="خلاصه و ساخت سند">
            <div className="dp-bench__top">
              <div className="dp-bench__title">
                <h2 className="dp-bench__file" style={{ direction: "rtl" }}>سند راهکاران</h2>
              </div>
              <div className="dp-actions">
                <Button variant="secondary" size="sm" onClick={() => void exportVoucher()} isLoading={busy === "export"} disabled={busy !== null || !detail.line_count || jobRunning}>
                  دانلود فایل سند
                </Button>
                <Button
                  size="sm"
                  onClick={() => void startJob("run")}
                  isLoading={busy === "run"}
                  disabled={busy !== null || jobRunning || problems.length > 0}
                  title="مانده‌ها از راهکاران خوانده می‌شود، بدهکار (هزینه) و بستانکار (شخص: پیش‌پرداخت ۱۱۱۹۰۴ ← ۲۱۱ یا تنخواه ۱۱۱۰۰۳) ساخته می‌شود"
                >
                  {jobRunning && job?.job_type === "run" ? "در حال ساخت…" : "ساخت سند"}
                </Button>
              </div>
            </div>

            <dl className="dp-metrics de-metrics">
              <div>
                <dt>فاکتورها</dt>
                <dd>{formatNumber(detail.entry_count)}</dd>
              </div>
              <div>
                <dt>جمع مبلغ</dt>
                <dd>{formatRial(detail.input_total)}</dd>
              </div>
              <div>
                <dt>تاریخ سند</dt>
                <dd>{detail.voucher_date ? <bdi dir="ltr">{toFa(detail.voucher_date)}</bdi> : "—"}</dd>
              </div>
              <div>
                <dt>شمارهٔ فرعی</dt>
                <dd>{detail.sub_number ? <bdi dir="ltr">{toFa(detail.sub_number)}</bdi> : "—"}</dd>
              </div>
            </dl>

            {detail.header_description && (
              <p className="de-header" title="شرح سند">
                <span className="dp-cellsub">شرح سند: </span>
                {detail.header_description}
              </p>
            )}

            {detail.warnings.length > 0 && (
              <div className="dp-warn de-warn" role="status">
                {detail.warnings.map((warning, index) => (
                  <span key={index}>⚠ {warningText(warning)}</span>
                ))}
              </div>
            )}

            {entries.length > 0 && problems.length > 0 && (
              <p className="dp-statusline dp-statusline--danger" role="status">
                برای ساخت سند اول اصلاح کنید: {problems.slice(0, 4).join(" · ")}
                {problems.length > 4 ? ` · و ${formatNumber(problems.length - 4)} مورد دیگر` : ""}
              </p>
            )}

            <ExpenseJobTrace key={runEpoch} job={job} onCancel={() => void cancelJob()} disabled={busy !== null} />

            {exportInfo ? (
              <p className={cn("dp-statusline", exportInfo.includes("نمی‌خواند") ? "dp-statusline--danger" : "dp-statusline--mint")}>{exportInfo}</p>
            ) : lastRun && !jobRunning ? (
              <p className={cn("dp-statusline", lastRun.balanced ? "dp-statusline--mint" : "dp-statusline--danger")}>
                آخرین ساخت: {formatNumber(lastRun.line_count)} قلم · جمع بدهکار {formatRial(lastRun.debit_total)} · جمع بستانکار {formatRial(lastRun.credit_total)}
                {lastRun.balanced ? " · ✓ تراز و برابر جمع فاکتورها" : " · تراز نیست!"}
              </p>
            ) : null}
          </section>

          <section className="hp-panel dp-results">
            <div className="dp-toolbar">
              <div className="dp-tabs" role="tablist" aria-label="نمایش نتایج">
                <button type="button" role="tab" aria-selected={tab === "entries"} className="dp-tab" onClick={() => setTab("entries")}>
                  فاکتورها <span className="dp-tab__count">{formatNumber(entries.length)}</span>
                </button>
                <button type="button" role="tab" aria-selected={tab === "lines"} className="dp-tab" onClick={() => setTab("lines")} disabled={!detail.lines.length}>
                  اقلام سند <span className="dp-tab__count">{formatNumber(detail.lines.length)}</span>
                </button>
              </div>
              {tab === "entries" && attentionCount > 0 && (
                <button type="button" className="dp-toggle" aria-pressed={onlyAttention} onClick={() => setOnlyAttention((current) => !current)}>
                  {onlyAttention ? "نمایش همه" : `فقط نیازمند توجه (${formatNumber(attentionCount)})`}
                </button>
              )}
            </div>

            {tab === "entries" ? (
              <div className="dp-scroll">
                <table className="dp-table de-entries">
                  <thead>
                    <tr>
                      <th>در وجه (شخص)</th>
                      <th>شرح و نوع هزینه</th>
                      <th>پروژه</th>
                      <th>مبلغ (ریال)</th>
                      <th>وضعیت</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {visibleEntries.map((entry) => {
                      const moein = entry.expense_moein ? moeinByCode.get(entry.expense_moein) : undefined;
                      return (
                        <tr key={entry.id} className={cn(needsAttention(entry) && "dp-row--attention")}>
                          <td data-label="شخص">
                            <span className="dp-cellmain">
                              <span className="de-no">{toFa(String(entry.entry_no))}</span> {entry.payee_name || <span className="dp-empty-cell">—</span>}
                            </span>
                            {entry.matched_name && entry.matched_name !== entry.payee_name && <span className="dp-cellsub">← {entry.matched_name}</span>}
                            {entry.level4_code && <span className="dp-code" dir="ltr">{entry.level4_code}</span>}
                            {!entry.level4_code && entry.suggested_name && <span className="dp-cellsub">پیشنهاد: {entry.suggested_name}</span>}
                            <PersonChip source={entry.match_source} confirmed={entry.confirmed} />
                          </td>
                          <td data-label="شرح">
                            <span className="dp-cellmain dp-cellmain--soft">
                              {entry.invoice_count > 1 ? `${formatNumber(entry.invoice_count)} فقره · ` : ""}
                              {entry.category_text || <span className="dp-empty-cell">—</span>}
                            </span>
                            {entry.items.length > 0 && <span className="dp-cellsub">{entry.items.join("، ")}</span>}
                            {entry.vendor && <span className="dp-cellsub">فروشنده: {entry.vendor}</span>}
                            {entry.expense_moein ? (
                              <span className="de-moein">
                                <span className="dp-code" dir="ltr">{entry.expense_moein}</span>
                                <span className="dp-cellsub">{moein?.title ?? ""}</span>
                                <ExpenseSourceChip source={entry.expense_source} />
                              </span>
                            ) : (
                              <StatusPill tone="danger">معین نامشخص</StatusPill>
                            )}
                          </td>
                          <td data-label="پروژه">
                            {entry.project_name ? <span className="dp-cellmain dp-cellmain--soft">{entry.project_name}</span> : <span className="dp-empty-cell">—</span>}
                            {entry.project_code ? (
                              <span className="dp-code" dir="ltr">{entry.project_code}</span>
                            ) : entry.suggested_project_code ? (
                              <button type="button" className="dp-linkbtn" onClick={() => setEditEntry(entry)} disabled={jobRunning}>
                                پیشنهاد: {entry.suggested_project_name ?? entry.suggested_project_code}
                              </button>
                            ) : (
                              <button type="button" className="dp-linkbtn" onClick={() => setEditEntry(entry)} disabled={jobRunning}>
                                {entry.project_candidates.length ? `انتخاب از ${formatNumber(entry.project_candidates.length)} نامزد` : "بدون کد پروژه — ثبت"}
                              </button>
                            )}
                          </td>
                          <td data-label="مبلغ" className="dp-amount">
                            {entry.amount !== null ? <span className="dp-num">{formatNumber(entry.amount)}</span> : <StatusPill tone="danger">نامشخص</StatusPill>}
                            {entry.entry_date && <span className="dp-cellsub" dir="ltr">{toFa(entry.entry_date)}</span>}
                            {entry.doc_number && <span className="dp-cellsub" dir="ltr" title="شمارهٔ سند ناسین">{toFa(entry.doc_number)}</span>}
                          </td>
                          <td data-label="وضعیت">
                            <FlagChips flags={entry.flags} />
                          </td>
                          <td className="dp-actioncell">
                            <button type="button" onClick={() => setEditEntry(entry)} disabled={jobRunning} className="dp-rowbtn">
                              ویرایش
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                    {!visibleEntries.length && (
                      <tr className="dp-emptyrow">
                        <td colSpan={6} className="dp-empty-cell">
                          {entries.length ? "همهٔ فاکتورها مرتب‌اند." : "فاکتوری نیست — متن را بنویسید یا ضبط کنید و «تحلیل متن» را بزنید."}
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="dp-scroll">
                <table className="dp-table de-lines">
                  <thead>
                    <tr>
                      <th>ردیف</th>
                      <th>ماهیت</th>
                      <th>معین</th>
                      <th>سطح ۴</th>
                      <th>سطح ۵</th>
                      <th>مبلغ</th>
                      <th>شرح قلم</th>
                      <th>نکات</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.lines.map((line) => (
                      <tr key={line.id}>
                        <td data-label="ردیف" className="dp-num">{toFa(String(line.line_no))}</td>
                        <td data-label="ماهیت">
                          <StatusPill tone={line.side === "debit" ? "mint" : "violet"}>{line.side === "debit" ? "بدهکار" : "بستانکار"}</StatusPill>
                        </td>
                        <td data-label="معین" className="dp-codecell" dir="ltr">{line.moein_code}</td>
                        <td data-label="سطح ۴" className="dp-codecell" dir="ltr">{line.level4_code ?? "—"}</td>
                        <td data-label="سطح ۵" className="dp-codecell" dir="ltr">{line.level5_code ?? "—"}</td>
                        <td data-label="مبلغ" className="dp-num">{formatRial(line.side === "debit" ? line.debit : line.credit)}</td>
                        <td data-label="شرح" className="dp-desc" title={line.description}>{line.description}</td>
                        <td data-label="نکات"><FlagChips flags={line.flags} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      {editEntry && detail && (
        <EntryEditDialog
          key={editEntry.id}
          batchId={detail.id}
          entry={editEntry}
          moeins={moeins}
          onClose={() => setEditEntry(null)}
          onSaved={() => {
            void loadDetail(detail.id);
            void loadBatches();
          }}
        />
      )}
      {voucherOpen && detail && (
        <VoucherEditDialog batch={detail} onClose={() => setVoucherOpen(false)} onSaved={() => void loadDetail(detail.id)} />
      )}
    </>
  );
}

/** فهرست فقط فیلدهای سبک batch را لازم دارد (BatchRead از بک‌اند؛ همان Batch بدون entries/lines). */
type BatchDetailLite = Omit<BatchDetail, "entries" | "lines">;
