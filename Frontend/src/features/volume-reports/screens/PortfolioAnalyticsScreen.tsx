"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { Card, EmptyState, ErrorBox, LoadingBlock, ReportStatusBadge } from "../components/common";
import { useVolumeEnabled } from "../hooks/useVolumeEnabled";
import { useWorkspaceProjects } from "../hooks/useWorkspaceProjects";
import { volumeReportApi } from "../api/volumeReportApi";
import { runSoon } from "../lib/defer";
import { formatJalaliDate, toFa } from "../lib/jalali";
import { formatBillionRial, formatInt } from "../lib/format";
import type { AnalyticsResponse, ReportSummary } from "../types";
import type { Project } from "@/shared/types";

interface PortfolioRow {
  project: Project;
  report: ReportSummary | null;
  analytics?: AnalyticsResponse | null;
  error?: unknown;
}

const COMPLETED = new Set(["published", "ready", "needs_review", "awaiting_user"]);

async function mapConcurrent<T, R>(items: T[], limit: number, fn: (item: T) => Promise<R>): Promise<R[]> {
  const out = new Array<R>(items.length);
  let cursor = 0;
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, async () => {
    while (cursor < items.length) {
      const index = cursor++;
      out[index] = await fn(items[index]!);
    }
  }));
  return out;
}

function PortfolioMetric({ title, value, hint }: { title: string; value: string; hint: string }) {
  return <div className="rounded-xl border border-slate-100 bg-white px-4 py-3" title={hint}>
    <p className="text-[11px] text-slate-500">{title}</p><p className="mt-1 text-xl font-semibold text-slate-900">{value}</p>
  </div>;
}

export function PortfolioAnalyticsScreen() {
  const router = useRouter();
  const enabled = useVolumeEnabled();
  const { projects, loading: workspaceLoading, error: workspaceError, reload: reloadWorkspace } = useWorkspaceProjects();
  const [rows, setRows] = useState<PortfolioRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [reloadKey, setReloadKey] = useState(0);

  const load = useCallback(async () => {
    if (workspaceLoading || !projects.length) {
      setRows([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const reportGroups = await mapConcurrent(projects, 5, async (project) => {
        try {
          const reports = await volumeReportApi.list(project.id);
          const latest = reports.filter((report) => COMPLETED.has(report.status))
            .sort((a, b) => b.period_end.localeCompare(a.period_end) || b.version - a.version)[0] ?? null;
          return { project, report: latest, error: undefined };
        } catch (cause) { return { project, report: null, error: cause }; }
      });
      const analyzed = await mapConcurrent(reportGroups, 3, async (item): Promise<PortfolioRow> => {
        if (!item.report || item.error) return item;
        try { return { ...item, analytics: await volumeReportApi.analytics(item.report.id) }; }
        catch (cause) { return { ...item, analytics: null, error: cause }; }
      });
      setRows(analyzed);
    } catch (cause) { setError(cause); }
    finally { setLoading(false); }
  }, [projects, workspaceLoading]);

  useEffect(() => runSoon(() => void load()), [load, reloadKey]);
  useEffect(() => { if (enabled === false) router.replace("/chat"); }, [enabled, router]);

  const totals = useMemo(() => rows.reduce((acc, row) => {
    if (!row.analytics) return acc;
    acc.reports += 1;
    acc.questions += row.analytics.open_questions;
    acc.alertProjects += row.analytics.achievement.some((item) => item.stale_plan || item.missing_actual) ? 1 : 0;
    for (const trust of row.analytics.trust) {
      acc.unmatched += trust.lines_unmatched;
      acc.lines += trust.lines_total;
    }
    return acc;
  }, { reports: 0, questions: 0, alertProjects: 0, unmatched: 0, lines: 0 }), [rows]);

  if (enabled === null || workspaceLoading || loading) return <LoadingBlock label="در حال آماده‌سازی نمای مدیریتی..." />;
  if (enabled === false) return null;
  if (workspaceError) return <div className="p-6"><ErrorBox error={workspaceError} onRetry={() => void reloadWorkspace()} /></div>;
  if (error) return <div className="p-6"><ErrorBox error={error} onRetry={() => setReloadKey((value) => value + 1)} /></div>;

  const flagOff = rows.some((row) => row.error && typeof row.error === "object" && "status" in row.error && row.error.status === 404);
  if (flagOff) return <div className="mx-auto max-w-6xl p-4 md:p-6"><Card title="نمای مدیریتی عملکرد">
    <EmptyState title="تحلیل آنالیتیکس در این محیط فعال نیست" hint="برای نمایش این بخش، مدیر سیستم باید VR_ANALYTICS_ENABLED را فعال کند. گزارش‌های معمول همچنان در دسترس‌اند." />
  </Card></div>;
  if (projects.length === 0) return <div className="mx-auto max-w-6xl p-4 md:p-6"><EmptyState title="پروژه‌ای در دسترس نیست" hint="این صفحه فقط پروژه‌هایی را بررسی می‌کند که طبق دسترسی فعلی شما قابل مشاهده‌اند." /></div>;

  return <main className="mx-auto max-w-7xl space-y-4 p-4 md:p-6" dir="rtl">
    <header className="flex flex-wrap items-center justify-between gap-3">
      <div><Link href="/volume-reports" className="text-xs text-teal-700 hover:underline">← گزارش‌های حجم عملیات</Link>
        <h1 className="mt-1 text-lg font-semibold text-slate-900">نمای مدیریتی عملکرد پروژه‌ها</h1>
        <p className="mt-1 text-xs text-slate-500">آخرین گزارش قابل‌تحلیل هر پروژه‌ی در دسترس شما؛ جزئیات هر نتیجه در خود گزارش قابل پیگیری است.</p>
      </div>
      <button type="button" onClick={() => setReloadKey((value) => value + 1)} className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700 hover:bg-slate-50">به‌روزرسانی</button>
    </header>
    <section className="grid grid-cols-2 gap-2 md:grid-cols-5" aria-label="خلاصه‌ی سبد پروژه‌ها">
      <PortfolioMetric title="گزارش تحلیل‌شده" value={`${toFa(totals.reports)} از ${toFa(projects.length)}`} hint="برای هر پروژه فقط آخرین گزارش کامل‌شده خوانده شده است." />
      <PortfolioMetric title="پروژه‌های دارای علامت" value={toFa(totals.alertProjects)} hint="حداقل یک برنامه‌ی بدون تغییر یا آیتم برنامه‌ریزی‌شده‌ی بدون مقدار واقعی دارند." />
      <PortfolioMetric title="سؤال باز" value={toFa(totals.questions)} hint="مجموع سؤال‌های باز در آخرین گزارش‌های تحلیل‌شده." />
      <PortfolioMetric title="ردیف تطبیق‌نیافته" value={formatInt(totals.unmatched)} hint="ردیف‌های عملیاتی که هنوز به آیتم استاندارد متصل نشده‌اند." />
      <PortfolioMetric title="پوشش تطبیق" value={totals.lines ? `${toFa(((totals.lines - totals.unmatched) * 100 / totals.lines).toFixed(1))}٪` : "—"} hint="سهم ردیف‌های تطبیق‌یافته در آخرین گزارش‌های قابل‌تحلیل." />
    </section>
    <Card title="وضعیت پروژه‌ها">
      <div className="overflow-x-auto rounded-xl border border-slate-100"><table className="w-full min-w-[1080px] text-xs">
        <thead className="bg-slate-50 text-slate-600"><tr>{["پروژه", "آخرین دوره", "وضعیت گزارش", "علامت برنامه/واقعی", "کیفیت داده", "هزینه‌ی ماه شیت‌ها (میلیارد ریال)", "سؤال باز", "جزئیات"].map((label) => <th key={label} className="px-3 py-2 text-start font-medium">{label}</th>)}</tr></thead>
        <tbody>{rows.map((row) => {
          const anomalies = row.analytics?.achievement.filter((item) => item.stale_plan || item.missing_actual).length ?? 0;
          const trust = row.analytics?.trust.length ? Math.round(row.analytics.trust.reduce((sum, item) => sum + item.score, 0) / row.analytics.trust.length) : null;
          const monthCost = row.analytics?.expenses.reduce((sum, item) => sum + (item.cost_month ?? 0), 0) ?? null;
          return <tr key={row.project.id} className="border-t border-slate-100">
            <td className="px-3 py-2 font-medium text-slate-800">{row.project.name}</td>
            <td className="px-3 py-2">{row.report ? <>{row.report.period_label}<span className="block text-[10px] text-slate-400">تا {formatJalaliDate(row.report.period_end)}</span></> : "گزارش کامل‌شده ندارد"}</td>
            <td className="px-3 py-2">{row.report ? <ReportStatusBadge status={row.report.status} /> : "—"}</td>
            <td className="px-3 py-2">{row.analytics ? <span className={anomalies ? "font-medium text-amber-700" : "text-emerald-700"}>{toFa(anomalies)} مورد</span> : row.error ? <span className="text-rose-700">تحلیل ناموفق</span> : "—"}</td>
            <td className="px-3 py-2">{trust === null ? "—" : <span className={trust >= 80 ? "text-emerald-700" : trust >= 60 ? "text-amber-700" : "text-rose-700"}>{toFa(trust)} از ۱۰۰</span>}</td>
            <td className="px-3 py-2">{monthCost === null ? "—" : formatBillionRial(String(monthCost))}</td>
            <td className="px-3 py-2">{row.analytics ? toFa(row.analytics.open_questions) : "—"}</td>
            <td className="px-3 py-2">{row.report && <Link className="rounded-lg bg-teal-50 px-2.5 py-1 text-teal-800 hover:bg-teal-100" href={`/volume-reports/${row.report.id}`}>بازکردن</Link>}</td>
          </tr>;
        })}</tbody>
      </table></div>
      <p className="mt-2 text-[10px] text-slate-400">امتیاز کیفیت، رتبه‌بندی عملکرد نیست. هزینه از جمع ماهِ شیت هفتگی آمده و داده‌ی راهکاران نیست. جدول فقط آخرین گزارش هر پروژه را مقایسه می‌کند؛ تازگی و معنای هر شاخص را در جزئیات گزارش ببینید.</p>
    </Card>
  </main>;
}
