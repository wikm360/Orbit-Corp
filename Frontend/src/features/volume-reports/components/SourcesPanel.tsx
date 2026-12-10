"use client";

import { useEffect, useState } from "react";

import { Button } from "@/shared/components/ui/Button";

import { volumeReportApi } from "../api/volumeReportApi";
import { runSoon } from "../lib/defer";
import { formatJalaliDate, toFa } from "../lib/jalali";
import { SHEET_REASON_LABELS, WARNING_LABELS } from "../lib/status";
import type { ForecastScope, PlanInfo, SourceInfo, SourceReads, SourceWarning } from "../types";
import { Card, EmptyState, ErrorBox, LoadingBlock } from "./common";

export const describeWarning = (w: SourceWarning): string => {
  const base = WARNING_LABELS[w.code] ?? w.code;
  if (w.code === "period_label_mismatch") return `${base} (شیت: ${(w.found ?? []).join("، ")} — واردشده: ${(w.expected ?? []).join("، ")})`;
  if (w.code === "unit_missing") return `${base} (ردیف ${toFa(w.row ?? 0)})`;
  if (w.code === "excel_formula_error") {
    const sample = typeof w.sample === "string" ? w.sample : "";
    const cells = (w.cells ?? []).join("، ");
    return `${base}${sample ? ` (${sample}${cells ? ` در ${cells}` : ""})` : ""}`;
  }
  if (w.code === "evm_total_mismatch") {
    return `${base}: ${w.label ?? w.field ?? ""}${w.declared_total && w.rows_sum ? ` (اعلامی: ${toFa(w.declared_total)} · جمع ردیف‌ها: ${toFa(w.rows_sum)})` : ""}`;
  }
  if (w.code === "evm_negative_value") {
    return `${base}: ${w.label ?? w.field ?? ""}${w.count ? ` (${toFa(w.count)} ردیف)` : ""}`;
  }
  if (w.code === "expense_machine_rows_unreadable" && w.count) {
    return `${base} (${toFa(w.count)} ردیف)`;
  }
  return base;
};

type ReadState = "ok" | "partial" | "none";
interface ReadRow { label: string; state: ReadState; detail: string }

/** The parameters a file was expected to give, one line each: ✓ read, ⚠ read only for part of the sheets, — not found. */
function readRows(reads: SourceReads, plan?: PlanInfo | null): ReadRow[] {
  const rows: ReadRow[] = [];
  if (plan) {
    const pct = toFa(((plan.overlap_days / plan.plan_days) * 100).toFixed(1).replace(".", "٫"));
    rows.push({
      label: `برنامه‌ی ماهانه (${formatJalaliDate(plan.plan_start)} تا ${formatJalaliDate(plan.plan_end)})`,
      state: plan.overlap_days === 0 ? "none" : plan.overlap_days < plan.period_days ? "partial" : "ok",
      detail: plan.overlap_days === 0
        ? "دوره‌ی بعد در این ماه نیست؛ استفاده نمی‌شود"
        : `${toFa(plan.overlap_days)} از ${toFa(plan.plan_days)} روز ماه = ${pct}٪` + (plan.overlap_days < plan.period_days ? ` · فقط ${toFa(plan.overlap_days)} از ${toFa(plan.period_days)} روز دوره‌ی بعد` : ""),
    });
  }
  const sheets = (n: number) => `${toFa(n)} پروژه`;
  rows.push({ label: "حجم عملیات (درآمد)", state: reads.income.actual > 0 ? "ok" : "none", detail: reads.income.actual > 0 ? sheets(reads.income.actual) : "شیت درآمد خوانده نشد" });
  rows.push({ label: "برنامه / پیش‌بینی حجم‌ها", state: reads.income.planned > 0 ? "ok" : "none", detail: reads.income.planned > 0 ? sheets(reads.income.planned) : "در این فایل نیست" });
  for (const basis of ["actual", "planned"] as const) {
    const evm = reads.evm[basis];
    const name = basis === "actual" ? "EVM واقعی (PV · EV · AC · SPI · CPI)" : "EVM پیش‌بینی (PV · EV · AC · SPI · CPI)";
    if (evm.projects > 0 || evm.has_total) {
      rows.push({ label: name, state: evm.projects > 0 && evm.has_total ? "ok" : "partial", detail: `${toFa(evm.projects)} پروژه${evm.has_total ? " + ردیف جمع" : " · بدون ردیف جمع"}` });
    } else {
      rows.push({ label: name, state: "none", detail: "جدول EVM پیدا نشد" });
    }
  }
  for (const basis of ["actual", "planned"] as const) {
    const incomeSheets = reads.income[basis];
    const found = reads.income_totals[basis];
    if (incomeSheets === 0 && found === 0) continue;
    rows.push({
      label: `جمع‌های درآمد ${basis === "actual" ? "واقعی" : "پیش‌بینی"} (صورت‌وضعیت · تعدیل · درآمد کل)`,
      state: found === 0 ? "none" : found < incomeSheets ? "partial" : "ok",
      detail: found === 0 ? "بلوک جمع پیدا نشد" : `${toFa(found)} از ${toFa(Math.max(incomeSheets, found))} پروژه`,
    });
  }
  return rows;
}

const STATE_STYLE: Record<ReadState, { mark: string; tone: string }> = {
  ok: { mark: "✓", tone: "text-emerald-700" },
  partial: { mark: "⚠", tone: "text-amber-700" },
  none: { mark: "—", tone: "text-slate-400" },
};

/** Which period this forecast file was taken to be for, and why (the user can override it when the file is added). */
function ForecastScopeNote({ forecast }: { forecast: ForecastScope }) {
  const span = (p: { start: string; end: string } | null) => (p ? `${formatJalaliDate(p.start)} تا ${formatJalaliDate(p.end)}` : "—");
  const why: Record<ForecastScope["source"], string> = {
    override: "طبق انتخاب شما",
    title: "از عنوان فایل",
    filename: "از نام فایل",
    "title+filename": "از عنوان و نام فایل",
    ambiguous: "عنوان و نام فایل هم‌خوان نیستند؛ «نوع فایل» را خودتان انتخاب کنید",
    mixed: "فایل گزارش واقعی هم دارد؛ بخش پیش‌بینی‌اش برنامه‌ی دوره‌ی بعد حساب می‌شود",
    unknown: "دوره‌ای در فایل پیدا نشد؛ برنامه‌ی دوره‌ی بعد حساب می‌شود. اگر پیش‌بینیِ همین هفته است «نوع فایل» را عوض کنید",
  };
  const warn = forecast.source === "ambiguous" || forecast.source === "unknown";
  return (
    <p className={`mb-3 rounded-xl border px-3 py-2 text-xs ${warn ? "border-amber-200/80 bg-amber-50/70 text-amber-900" : "border-indigo-100 bg-indigo-50/60 text-indigo-900"}`}>
      {forecast.scope === "this" ? "پیش‌بینیِ همین هفته — فقط برای PV (برنامه‌ی هفته‌ی بعد حساب نمی‌شود)" : "پیش‌بینیِ هفته‌ی بعد — برنامه‌ی حجم‌ها"} · {why[forecast.source]}
      {forecast.title_period || forecast.filename_period ? ` (عنوان: ${span(forecast.title_period)} · نام فایل: ${span(forecast.filename_period)})` : ""}
    </p>
  );
}

function ReadChecklist({ reads, plan }: { reads: SourceReads; plan?: PlanInfo | null }) {
  return (
    <div className="mb-3 rounded-xl border border-slate-100 bg-slate-50/70 px-3 py-2" aria-label="پارامترهای خوانده‌شده">
      <h3 className="mb-1 text-xs font-medium text-slate-600">پارامترهای خوانده‌شده از این فایل</h3>
      <ul className="grid gap-x-6 gap-y-0.5 text-xs md:grid-cols-2">
        {readRows(reads, plan).map((row) => (
          <li key={row.label} className="flex items-baseline gap-2">
            <span className={`w-4 shrink-0 text-center font-bold ${STATE_STYLE[row.state].tone}`}>{STATE_STYLE[row.state].mark}</span>
            <span className="text-slate-700">{row.label}</span>
            <span className={`ms-auto whitespace-nowrap ${STATE_STYLE[row.state].tone}`}>{row.detail}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** What the run read from each file: used sheets, skipped sheets with the reason, and non-blocking warnings. */
export function SourceDetails({
  sources,
  compact = false,
  editable = false,
  removingId = null,
  onRemoveFile,
}: {
  sources: SourceInfo[];
  compact?: boolean;
  editable?: boolean;
  removingId?: string | null;
  onRemoveFile?: (source: SourceInfo) => void;
}) {
  if (!sources.length) return <EmptyState title="فایلی انتخاب نشده است" />;
  return (
    <div className="space-y-3">
      {sources.map((source) => {
        const used = source.sheet_log.filter((s) => s.used);
        const skipped = source.sheet_log.filter((s) => !s.used);
        const statusTone =
          source.status === "failed"
            ? "bg-rose-50 text-rose-700"
            : source.status === "parsed"
              ? "bg-emerald-50 text-emerald-700"
              : "bg-amber-50 text-amber-800";
        const statusLabel = source.status === "failed" ? "ناموفق" : source.status === "parsed" ? "خوانده‌شده" : "در انتظار پردازش";

        return (
          <Card
            key={source.id}
            title={source.filename}
            actions={
              <div className="flex items-center gap-2">
                <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${statusTone}`}>{statusLabel}</span>
                {editable && onRemoveFile && (
                  <button
                    type="button"
                    disabled={removingId === source.id}
                    onClick={() => onRemoveFile(source)}
                    className="rounded-lg px-2 py-0.5 text-xs text-rose-600 hover:bg-rose-50 disabled:opacity-50"
                  >
                    {removingId === source.id ? "در حال حذف..." : "حذف"}
                  </button>
                )}
              </div>
            }
          >
            {source.error_message && <p className="mb-2 text-xs text-red-600">{source.error_message}</p>}
            {source.status === "pending" ? (
              <p className="rounded-xl border border-amber-200/80 bg-amber-50/70 px-3 py-2 text-xs text-amber-900">
                این فایل تازه به گزارش اضافه شده است. برای خوانده‌شدن داده‌ها و به‌روزرسانی نتایج، «اجرای دور جدید» را بزنید.
              </p>
            ) : (
              <>
                {source.forecast && <ForecastScopeNote forecast={source.forecast} />}
                {source.reads && <ReadChecklist reads={source.reads} plan={source.plan} />}
                {source.warnings.length > 0 && (
                  <ul className="mb-3 space-y-1" aria-label="هشدارها">
                    {source.warnings.map((w, i) => <li key={i} className="rounded-lg bg-amber-50 px-3 py-1.5 text-xs text-amber-900">⚠ {describeWarning(w)}{w.sheet ? ` — ${w.sheet.trim()}` : ""}</li>)}
                  </ul>
                )}
                <div className="grid gap-3 md:grid-cols-2">
                  <div>
                    <h3 className="mb-1 text-xs font-medium text-emerald-700">شیت‌های خوانده‌شده ({toFa(used.length)})</h3>
                    <ul className="space-y-1 text-xs text-slate-700">
                      {used.map((s) => (
                        <li key={s.sheet}>
                          {s.sheet.trim()} — {s.kind === "evm" ? "خلاصه مالی EVM" : s.site_name}
                          {s.continuation && <span className="ms-1 rounded-full bg-slate-100 px-2 py-0.5 text-[10px] text-slate-600">ادامه‌ی جدول صفحه‌ی قبل</span>}
                          {s.basis === "planned" && <span className="ms-1 rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] text-indigo-700">برنامه / پیش‌بینی</span>}{" "}
                          <span className="text-slate-400">
                            {s.kind === "evm" ? `(${toFa(s.evm_rows ?? 0)} ردیف)` : `(${toFa(s.rows_nonzero ?? 0)} ردیف دارای حجم)`}
                          </span>
                        </li>
                      ))}
                      {used.length === 0 && <li className="text-slate-400">هیچ شیتی خوانده نشد.</li>}
                    </ul>
                  </div>
                  {!compact && (
                    <div>
                      <h3 className="mb-1 text-xs font-medium text-slate-600">شیت‌های کنار گذاشته‌شده ({toFa(skipped.length)})</h3>
                      <ul className="max-h-40 space-y-1 overflow-auto text-xs text-slate-600">
                        {skipped.map((s) => <li key={s.sheet}>{s.sheet.trim()} <span className="text-slate-400">— {SHEET_REASON_LABELS[s.reason ?? ""] ?? s.reason}</span></li>)}
                      </ul>
                    </div>
                  )}
                </div>
              </>
            )}
          </Card>
        );
      })}
    </div>
  );
}

export function SourcesPanel({
  reportId,
  refreshKey,
  editable = false,
  removingId = null,
  onOpenAddFiles,
  onRunPending,
  onRemoveFile,
}: {
  reportId: string;
  refreshKey: number;
  editable?: boolean;
  removingId?: string | null;
  onOpenAddFiles?: () => void;
  onRunPending?: () => void;
  onRemoveFile?: (source: SourceInfo) => void;
}) {
  const [sources, setSources] = useState<SourceInfo[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    let live = true;
    const cancel = runSoon(() => {
      setError(null);
      volumeReportApi.sources(reportId).then((s) => { if (live) setSources(s); }).catch((e) => { if (live) setError(e); });
    });
    return () => { live = false; cancel(); };
  }, [reportId, refreshKey]);
  if (error) return <ErrorBox error={error} />;
  if (!sources) return <LoadingBlock />;

  const pendingCount = sources.filter((s) => s.status === "pending").length;

  return (
    <div className="space-y-3">
      {editable && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200/80 bg-white px-4 py-3">
          <div className="text-xs text-slate-600">
            مجموع فایل‌های گزارش: <span className="font-semibold text-slate-900">{toFa(sources.length)} فایل</span>
            {pendingCount > 0 && (
              <span className="ms-2 rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-800">
                {toFa(pendingCount)} فایل جدید در انتظار پردازش
              </span>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            {onOpenAddFiles && (
              <Button size="sm" variant="secondary" onClick={onOpenAddFiles}>
                + افزودن فایل جدید
              </Button>
            )}
            {pendingCount > 0 && onRunPending && (
              <Button size="sm" onClick={onRunPending}>
                اجرای دور جدید ({toFa(pendingCount)} فایل)
              </Button>
            )}
          </div>
        </div>
      )}
      <SourceDetails sources={sources} editable={editable} removingId={removingId} onRemoveFile={onRemoveFile} />
    </div>
  );
}
