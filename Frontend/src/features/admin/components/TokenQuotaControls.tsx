"use client";

import { useState } from "react";
import { Button } from "@/shared/components/ui/Button";
import { ProgressBar } from "@/shared/ui";
import { adminApi } from "../api/adminApi";
import { Disclosure, Field, Notice } from "./ui";
import type { TokenUsageReport, User } from "@/shared/types";

const PURPOSE_LABEL: Record<string, string> = { chat: "چت", sql: "پرس‌وجوی مالی", rerank: "رتبه‌بندی جست‌وجو", vr_agent: "گزارش حجم", ocr: "OCR اسناد", embedding: "embedding" };
const fa = (value: number) => value.toLocaleString("fa-IR");

/** Token quota of one user: usage bar and the admin actions (set / extend / reset / remove). `editable` is false for targets the
 *  caller may not manage (the server enforces the same rule). */
export function TokenQuotaControls({ user, editable, busy, onSetLimit, onExtend, onReset }: {
  user: User;
  editable: boolean;
  busy: boolean;
  onSetLimit: (limit: number | null) => Promise<unknown>;
  onExtend: (add: number) => Promise<unknown>;
  onReset: () => Promise<unknown>;
}) {
  const [amount, setAmount] = useState("");
  const [report, setReport] = useState<TokenUsageReport | null>(null);
  const [reportError, setReportError] = useState(false);
  const limit = user.token_limit ?? null;
  const used = user.tokens_used ?? 0;
  const percent = limit ? Math.min(100, Math.round((used / limit) * 100)) : 0;
  const exhausted = limit !== null && used >= limit;
  const value = Number(amount.replace(/[^\d]/g, ""));
  const valid = Number.isInteger(value) && value > 0;

  async function toggleReport() {
    if (report) { setReport(null); return; }
    try { setReport(await adminApi.tokenUsage(user.id)); setReportError(false); } catch { setReportError(true); }
  }
  const run = (action: () => Promise<unknown>) => void action().then(() => setAmount("")).catch(() => {});

  if (user.role === "super_admin") return null;

  return <Disclosure title="سقف توکنی (روش قدیمی)" meta={`${fa(used)}${limit !== null ? ` از ${fa(limit)}` : " · بدون سقف"} توکن`}>
    {limit !== null && <ProgressBar value={percent} label={`مصرف توکن ${user.email}`} tone={exhausted ? "danger" : percent >= 80 ? "violet" : "mint"} />}
    {exhausted && <Notice>سقف تمام شده است؛ کاربر تا تمدید یا ریست نمی‌تواند چت کند.</Notice>}
    {editable && <>
      <div className="ad-form-row">
        <Field label="تعداد توکن" className="ad-field--grow"><input className="ad-input" aria-label={`تعداد توکن برای ${user.email}`} inputMode="numeric" placeholder="مثلاً ۵۰۰۰۰۰" value={amount} onChange={(event) => setAmount(event.target.value)} /></Field>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button type="button" size="sm" variant="secondary" disabled={busy || !valid} onClick={() => run(() => onSetLimit(value))}>تعیین سقف</Button>
        <Button type="button" size="sm" variant="secondary" disabled={busy || !valid || limit === null} onClick={() => run(() => onExtend(value))}>تمدید (افزودن)</Button>
        <Button type="button" size="sm" variant="ghost" disabled={busy || used === 0} onClick={() => run(onReset)}>ریست مصرف</Button>
        <Button type="button" size="sm" variant="ghost" disabled={busy || limit === null} onClick={() => run(() => onSetLimit(null))}>حذف سقف</Button>
      </div>
    </>}
    <Button type="button" size="sm" variant="ghost" onClick={() => void toggleReport()}>{report ? "بستن جزئیات مصرف" : "جزئیات مصرف"}</Button>
    {reportError && <Notice>دریافت جزئیات مصرف ناموفق بود.</Notice>}
    {report && <div className="space-y-1 text-xs text-[var(--text-secondary)]">
      <p>از {new Date(report.period_start).toLocaleDateString("fa-IR")} (دورهٔ جاری):</p>
      {report.by_purpose.length === 0 ? <p className="text-[var(--text-muted)]">مصرفی ثبت نشده است.</p> : <ul className="space-y-0.5">{report.by_purpose.map((row) => <li key={`${row.purpose}-${row.counts_toward_quota}`}>
        {PURPOSE_LABEL[row.purpose] ?? row.purpose}: {fa(row.prompt_tokens + row.completion_tokens)} توکن ({fa(row.calls)} فراخوانی){row.counts_toward_quota ? "" : " — فقط ثبت، بدون محدودیت"}
      </li>)}</ul>}
      {report.daily.length > 0 && <p className="text-[var(--text-muted)]">۷ روز اخیر: {report.daily.slice(-7).map((day) => `${new Date(day.date).toLocaleDateString("fa-IR", { month: "numeric", day: "numeric" })}: ${fa(day.tokens)}`).join(" · ")}</p>}
    </div>}
  </Disclosure>;
}
