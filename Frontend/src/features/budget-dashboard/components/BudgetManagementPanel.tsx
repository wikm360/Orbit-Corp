"use client";

import { CheckCircle2, FileSpreadsheet, TriangleAlert, UploadCloud } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type DragEvent } from "react";

import { Button } from "@/shared/components/ui/Button";
import { cn } from "@/shared/lib/utils";
import { StatusPill } from "@/shared/ui";

import { budgetDashboardApi } from "../api/budgetDashboardApi";
import { PeriodInputsForm } from "./PeriodInputsForm";
import { formatMilliard, toFa } from "../lib/format";
import type { BudgetVersion } from "../types";

const STATUS: Record<BudgetVersion["status"], { label: string; tone: "mint" | "violet" | "neutral" }> = {
  approved: { label: "بودجهٔ مبنای مصوب", tone: "mint" },
  revised: { label: "نسخهٔ اصلاحی (مبنا تغییر نمی‌کند)", tone: "violet" },
  draft: { label: "پیش‌نویس", tone: "neutral" },
};

/** Human names of the workbook reconciliation checks the parser stores in `validation.checks`. */
const CHECK_LABEL: Record<string, string> = {
  pnl_vs_detail: "درآمد: صورت سود و زیان ↔ جزئیات درآمد",
  pnl_vs_monthly_schedule: "درآمد: صورت سود و زیان ↔ برنامهٔ ماهانه",
  schedule_cumulative_vs_pnl: "درآمد: برنامهٔ ماهانهٔ شیت ۹ ↔ صورت سود و زیان",
  pnl_vs_cost_summary: "بهای تمام‌شده: صورت سود و زیان ↔ خلاصهٔ بها",
  components_vs_pnl: "بهای تمام‌شده: مواد + دستمزد + سربار ↔ صورت سود و زیان",
  pnl_operating_profit: "سود عملیاتی ↔ اجزای صورت سود و زیان",
};

export function BudgetManagementPanel({ fiscalYear, fromMonth, toMonth, onChanged }: { fiscalYear: number; fromMonth: number; toMonth: number; onChanged: () => void }) {
  const [versions, setVersions] = useState<BudgetVersion[] | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => {
    try {
      setVersions(await budgetDashboardApi.budgetVersions(fiscalYear));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "دریافت نسخه‌های بودجه ناموفق بود.");
    }
  }, [fiscalYear]);

  useEffect(() => {
    let cancelled = false;
    budgetDashboardApi
      .budgetVersions(fiscalYear)
      .then((items) => { if (!cancelled) setVersions(items); })
      .catch((reason: unknown) => { if (!cancelled) setError(reason instanceof Error ? reason.message : "دریافت نسخه‌های بودجه ناموفق بود."); });
    return () => { cancelled = true; };
  }, [fiscalYear]);

  async function run(action: () => Promise<string>) {
    setBusy(true);
    setMessage(null);
    setError(null);
    try {
      setMessage(await action());
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "عملیات ناموفق بود.");
    } finally {
      setBusy(false);
    }
  }

  const upload = () => file && run(async () => {
    const created = await budgetDashboardApi.importBudget(fiscalYear, file);
    setFile(null);
    if (inputRef.current) inputRef.current.value = "";
    return `نسخهٔ ${toFa(created.version_number)} دریافت و کنترل‌های جمع موفق بود. پس از بررسی، آن را تأیید کنید.`;
  });

  const approve = (id: string) => run(async () => {
    const approved = await budgetDashboardApi.approveBudget(id);
    onChanged();
    return approved.status === "approved"
      ? "نسخه به‌عنوان بودجهٔ مبنای مصوب فعال شد."
      : "نسخهٔ اصلاحی تأیید و در سوابق ثبت شد؛ بودجهٔ مبنای داشبورد تغییر نکرد.";
  });

  const remove = (id: string, number: number) => run(async () => {
    setConfirmDelete(null);
    await budgetDashboardApi.deleteBudget(id);
    onChanged();
    return `نسخهٔ ${toFa(number)} حذف شد.`;
  });

  function onDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setDragging(false);
    const dropped = event.dataTransfer.files?.[0];
    if (dropped) setFile(dropped);
  }

  return (
    <section className="bd-panel bd-manage" aria-labelledby="bd-manage-title">
      <div className="bd-panel__head">
        <div>
          <h2 id="bd-manage-title" className="bd-panel__title">مدیریت بودجهٔ سال مالی {toFa(fiscalYear)}</h2>
          <p className="bd-panel__sub">اولین نسخهٔ تأییدشده که پیش از ۱ مهر تصویب شده باشد، مبنای مقایسه می‌شود؛ نسخه‌های بعدی فقط در سوابق می‌مانند.</p>
        </div>
      </div>

      <div className="bd-manage__grid">
        <div className="bd-manage__upload">
          <label
            className={cn("bd-drop", dragging && "bd-drop--active", file && "bd-drop--has-file")}
            onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
          >
            <input ref={inputRef} type="file" accept=".xlsx" className="bd-sr" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
            {file ? <FileSpreadsheet size={22} aria-hidden="true" /> : <UploadCloud size={22} aria-hidden="true" />}
            <span className="bd-drop__title">{file ? <span dir="ltr">{file.name}</span> : "فایل بودجهٔ مصوب (xlsx) را اینجا رها کنید"}</span>
            <span className="bd-drop__hint">{file ? "برای تغییر فایل کلیک کنید" : "یا برای انتخاب فایل کلیک کنید · حداکثر ۲۰ مگابایت"}</span>
          </label>
          <Button onClick={() => void upload()} disabled={busy || !file} isLoading={busy && Boolean(file)}>بارگذاری و اعتبارسنجی</Button>
          <p className="bd-note">تاریخ تصویب از جملهٔ تصویب هیئت‌مدیره و سال مالی از هدر شیت ۷ خوانده و با سال انتخاب‌شده کنترل می‌شود.</p>
        </div>

        <div className="bd-manage__versions">
          {message && <p role="status" className="bd-alert bd-alert--ok"><CheckCircle2 size={16} aria-hidden="true" />{message}</p>}
          {error && <p role="alert" className="bd-alert bd-alert--bad"><TriangleAlert size={16} aria-hidden="true" />{error}</p>}
          {versions === null ? (
            <div className="hp-skeleton" style={{ minHeight: 96 }} />
          ) : versions.length === 0 ? (
            <p className="bd-empty">برای این سال مالی هنوز نسخه‌ای بارگذاری نشده است.</p>
          ) : (
            <ul className="bd-versions">
              {versions.map((version) => {
                const status = STATUS[version.status];
                return (
                  <li key={version.id} className="bd-version">
                    <div className="bd-version__top">
                      <StatusPill tone={status.tone}>نسخهٔ {toFa(version.version_number)} · {status.label}</StatusPill>
                      <div className="bd-version__actions">
                        {version.status === "draft" && <Button size="sm" disabled={busy} onClick={() => void approve(version.id)}>تأیید نسخه</Button>}
                        {confirmDelete === version.id ? (
                          <>
                            <Button size="sm" variant="danger" disabled={busy} onClick={() => void remove(version.id, version.version_number)}>حذف قطعی</Button>
                            <Button size="sm" variant="secondary" onClick={() => setConfirmDelete(null)}>انصراف</Button>
                          </>
                        ) : (
                          <Button size="sm" variant="secondary" disabled={busy} onClick={() => setConfirmDelete(version.id)}>حذف</Button>
                        )}
                      </div>
                    </div>
                    <p className="bd-version__meta">
                      <span dir="ltr">{version.source_filename}</span>
                      <span>تصویب <b dir="ltr">{version.approval_date ? toFa(version.approval_date) : "ثبت نشده"}</b></span>
                      <span>درآمد عملیاتی سالانه <b className="tabular-nums">{formatMilliard(version.annual_operating_revenue)}</b> میلیارد ریال</span>
                      <span>{toFa(version.lines.length)} سرفصل</span>
                    </p>
                    <ul className="bd-checks" aria-label="کنترل‌های اعتبارسنجی">
                      {Object.entries(version.validation.checks ?? {}).map(([key, value]) => {
                        const ok = Math.abs(Number(value)) <= 1;
                        return (
                          <li key={key} className={cn("bd-check", ok ? "bd-check--ok" : "bd-check--bad")}>
                            {ok ? <CheckCircle2 size={13} aria-hidden="true" /> : <TriangleAlert size={13} aria-hidden="true" />}
                            {CHECK_LABEL[key] ?? key}
                            {!ok && <b className="tabular-nums"> (اختلاف {toFa(Number(value).toLocaleString("en-US", { maximumFractionDigits: 1 }))} میلیون ریال)</b>}
                          </li>
                        );
                      })}
                    </ul>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
      {/* Re-mounted per range so the form always shows exactly the header's months with fresh saved values. */}
      <PeriodInputsForm key={`${fiscalYear}:${fromMonth}:${toMonth}`} fiscalYear={fiscalYear} fromMonth={fromMonth} toMonth={toMonth} onChanged={onChanged} />
    </section>
  );
}
