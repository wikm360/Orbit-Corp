"use client";

import { useOceanEchartsTheme } from "@/shared/theme/useOceanEchartsTheme";


import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { ApiError } from "@/shared/lib/apiClient";
import { Card, EmptyState, ErrorBox, LoadingBlock, ReportStatusBadge } from "../components/common";
import { useVolumeEnabled } from "../hooks/useVolumeEnabled";
import { useWorkspaceProjects } from "../hooks/useWorkspaceProjects";
import { volumeReportApi } from "../api/volumeReportApi";
import { runSoon } from "../lib/defer";
import { formatBillionRial, formatRatio } from "../lib/format";
import { formatJalaliDate, toFa } from "../lib/jalali";
import { getCompanyColor } from "../lib/presentation";
import type { InsightsCompany, InsightsResponse, ReportStatus, TrafficLight } from "../types";
import type { Project } from "@/shared/types";

const WEEK_CHOICES = [8, 12, 26] as const;

/** «قرمز/زرد/سبز/—» — the same bands the backend used (vr_settings.thresholds), missing data stays «—». */
const LIGHT_LABEL: Record<NonNullable<TrafficLight> | "none", string> = { red: "قرمز", yellow: "زرد", green: "سبز", none: "—" };
const LIGHT_CELL: Record<NonNullable<TrafficLight> | "none", string> = {
  red: "bg-red-100 text-red-800 border-red-200",
  yellow: "bg-amber-100 text-amber-800 border-amber-200",
  green: "bg-emerald-100 text-emerald-800 border-emerald-200",
  none: "bg-slate-100 text-slate-500 border-slate-200",
};

export function LightChip({ status, label }: { status: TrafficLight; label: string }) {
  const key = status ?? "none";
  return <span aria-label={`${label}: ${LIGHT_LABEL[key]}`} className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium ${LIGHT_CELL[key]}`}>
    <span aria-hidden className={`inline-block h-1.5 w-1.5 rounded-full ${status === "red" ? "bg-red-500" : status === "yellow" ? "bg-amber-500" : status === "green" ? "bg-emerald-500" : "bg-slate-400"}`} />
    {label}
  </span>;
}

/** The worse of the two lights decides a heatmap cell's colour; missing stays neutral («نبود داده ≠ قرمز»). */
export function worseStatus(a: TrafficLight, b: TrafficLight): NonNullable<TrafficLight> | "none" {
  const rank = (value: TrafficLight): number => (value === "red" ? 3 : value === "yellow" ? 2 : value === "green" ? 1 : 0);
  return (rank(a) >= rank(b) ? a : b) ?? "none";
}

function KpiCard({ title, value, hint, status }: { title: string; value: string; hint: string; status?: TrafficLight }) {
  return <div className="rounded-xl border border-slate-100 bg-white px-4 py-3" title={hint}>
    <p className="text-[11px] text-slate-500">{title}</p>
    <p className="mt-1 flex items-center gap-2 text-xl font-semibold text-slate-900">
      {value}
      {status !== undefined && <span className={`inline-block h-2.5 w-2.5 rounded-full ${status === "red" ? "bg-red-500" : status === "yellow" ? "bg-amber-500" : status === "green" ? "bg-emerald-500" : "bg-slate-300"}`}
        aria-label={`${title}: ${LIGHT_LABEL[status ?? "none"]}`} />}
    </p>
  </div>;
}

function ScorecardTable({ company }: { company: InsightsCompany }) {
  return <div className="overflow-x-auto">
    <table className="w-full min-w-[640px] text-sm">
      <thead>
        <tr className="border-b border-slate-200 text-right text-[11px] text-slate-500">
          <th className="py-2">پروژه</th><th className="py-2">PV</th><th className="py-2">EV</th><th className="py-2">AC</th>
          <th className="py-2">SPI</th><th className="py-2">CPI</th><th className="py-2">حاشیه (EV−AC)</th><th className="py-2">چراغ‌ها</th>
        </tr>
      </thead>
      <tbody>
        {company.projects.map((project) => (
          <tr key={`${project.project}-${project.filename}`} className="border-b border-slate-100">
            <td className="py-2 font-medium text-slate-800">{project.project ?? "—"}
              <span className="block text-[10px] text-slate-400">{project.pv_source_label ? `PV: ${project.pv_source_label}` : ""}</span>
            </td>
            <td className="py-2 text-slate-600">{formatBillionRial(project.pv)}</td>
            <td className="py-2 text-slate-600">{formatBillionRial(project.ev)}</td>
            <td className="py-2 text-slate-600">{formatBillionRial(project.ac)}</td>
            <td className="py-2 text-slate-700">{formatRatio(project.spi)}</td>
            <td className="py-2 text-slate-700">{formatRatio(project.cpi)}</td>
            <td className={`py-2 ${project.margin_state === "red" ? "text-red-700" : project.margin_state === "green" ? "text-emerald-700" : "text-slate-500"}`}>
              {formatBillionRial(project.margin ?? null)}
            </td>
            <td className="py-2">
              <div className="flex items-center gap-1">
                <LightChip status={project.spi_status} label="پیشرفت" />
                <LightChip status={project.cpi_status} label="هزینه" />
                <LightChip status={project.margin_state} label="سود" />
              </div>
            </td>
          </tr>
        ))}
        {!company.projects.length && <tr><td colSpan={8} className="py-3 text-center text-xs text-slate-400">پروژه‌ای در این گزارش نیست</td></tr>}
      </tbody>
    </table>
  </div>;
}

function pct(value: number | null): string {
  return value === null ? "—" : toFa(String(value)).replace(".", "٫") + "٪";
}

function ForecastAccuracyPanel({ company }: { company: InsightsCompany }) {
  const accuracy = company.forecast_accuracy;
  if (!accuracy.weeks) return <p className="text-xs text-slate-400">هنوز هفته‌ای با پیش‌بینی و واقعیِ هم‌زمان ثبت نشده است.</p>;
  const biasTone = accuracy.bias_pct === null ? "text-slate-500" : accuracy.bias_pct > 0 ? "text-orange-700" : accuracy.bias_pct < 0 ? "text-sky-700" : "text-slate-700";
  return <div className="space-y-2 text-sm">
    <div className="flex flex-wrap gap-4">
      <p>بایاس پیش‌بینی: <span className={`font-semibold ${biasTone}`}>{pct(accuracy.bias_pct)}</span>
        <span className="ms-1 text-[10px] text-slate-400">({accuracy.bias_pct !== null && accuracy.bias_pct > 0 ? "خوش‌بین" : accuracy.bias_pct !== null && accuracy.bias_pct < 0 ? "بدبین" : "بی‌بایاس"})</span>
      </p>
      <p>میانگین قدر مطلق خطا: <span className="font-semibold text-slate-700">{pct(accuracy.mae_pct)}</span></p>
      <p className="text-[11px] text-slate-400">از {toFa(String(accuracy.weeks_measured))} هفته‌ی اندازه‌گیری‌شده</p>
    </div>
    {accuracy.alert_streak_weeks !== null && <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
      هشدار: بایاس {accuracy.alert_streak_kind === "optimistic" ? "خوش‌بینانه" : "بدبینانه"} در {toFa(String(accuracy.alert_streak_weeks))} هفته‌ی پیاپی از آستانه گذشته است.
    </p>}
  </div>;
}

function CausesBoard({ company }: { company: InsightsCompany }) {
  const causes = company.causes;
  if (!causes.total) return <p className="text-xs text-slate-400">یادداشت مدیریتی برای این شرکت در این هفته ثبت نشده است.</p>;
  return <div className="space-y-2">
    <div className="flex flex-wrap gap-1.5">
      {causes.pareto.map((entry) => (
        <span key={entry.category} className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] text-slate-700">
          {entry.category}: <span className="font-semibold">{toFa(String(entry.count))}</span>
        </span>
      ))}
    </div>
    <ul className="space-y-1">
      {causes.notes.map((note, index) => (
        <li key={index} className="rounded-lg border border-slate-100 bg-white px-3 py-1.5 text-xs text-slate-600">
          <span className="me-2 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500">{note.category}</span>
          {note.text}
        </li>
      ))}
    </ul>
  </div>;
}

function TrendsChart({ series, companyFilter }: { series: InsightsResponse["trends"]["series"]; companyFilter: string | null }) {
  const [host, setHost] = useState<HTMLDivElement | null>(null);
  const { mode, themeName, themeDefinition } = useOceanEchartsTheme();
  const scoped = useMemo(() => series.filter((item) => !companyFilter || item.company === companyFilter), [series, companyFilter]);
  const periods = useMemo(() => [...new Set(scoped.flatMap((item) => item.points.map((point) => point.period_end)))].sort(), [scoped]);
  useEffect(() => {
    if (!host || !scoped.length || !periods.length) return;
    let disposed = false;
    let chart: { setOption: (option: unknown, notMerge?: boolean) => void; resize: () => void; dispose: () => void } | null = null;
    const element = host;
    const observer = new ResizeObserver(() => chart?.resize());
    void (async () => {
      try {
        const [core, charts, components, renderers] = await Promise.all([
          import("echarts/core"), import("echarts/charts"), import("echarts/components"), import("echarts/renderers"),
        ]);
        if (disposed) return;
        core.use([charts.LineChart, components.GridComponent, components.TooltipComponent, components.LegendComponent, renderers.CanvasRenderer]);
        core.registerTheme(themeName, themeDefinition);
        chart = core.init(element, themeName, { renderer: "canvas" });
        chart.setOption({
          color: ["#4D8DFF", "#F2C230"],
          tooltip: { trigger: "axis" }, legend: { bottom: 0, textStyle: { fontFamily: "inherit" } },
          grid: { left: 48, right: 18, top: 18, bottom: 48 },
          xAxis: { type: "category", data: periods.map((period) => formatJalaliDate(period)), axisLabel: { fontFamily: "inherit" } },
          yAxis: { type: "value", min: 0, max: 2, axisLabel: { formatter: (v: number) => toFa(String(v)) } },
          series: ([["SPI", "spi"], ["CPI", "cpi"]] as const).map(([name, key]) => ({
            name, type: "line", connectNulls: false, showSymbol: true,
            data: periods.map((period) => {
              const values = scoped.flatMap((item) => item.points.filter((point) => point.period_end === period).map((point) => point[key]));
              const usable = values.filter((value): value is number => value !== null);
              return usable.length ? Number((usable.reduce((a, b) => a + b, 0) / usable.length).toFixed(2)) : null;
            }),
          })),
        }, true);
        observer.observe(element);
      } catch { /* figures stay visible in the scorecard */ }
    })();
    return () => { disposed = true; observer.disconnect(); chart?.dispose(); };
  }, [host, scoped, periods, mode, themeName, themeDefinition]);

  if (!scoped.length || !periods.length) return <p className="text-xs text-slate-400">برای روند، حداقل یک هفته‌ی پایدار لازم است.</p>;
  return <div role="img" aria-label="روند هفتگی SPI و CPI" className="h-64 w-full" ref={setHost} />;
}

/** Pure dashboard body (renders the API payload): the screen wrapper only picks the project and fetches. */
export function InsightsDashboard({ data, weeks, onWeeksChange, onDownloadPack, downloadingFormat }: {
  data: InsightsResponse; weeks: number; onWeeksChange: (weeks: number) => void;
  onDownloadPack?: (format: "pdf" | "xlsx") => void; downloadingFormat?: "pdf" | "xlsx" | null;
}) {
  const [selectedCompany, setSelectedCompany] = useState<string | null>(null);
  const active = data.companies.find((company) => company.company_id === selectedCompany) ?? data.companies[0] ?? null;
  const redProjects = data.companies.reduce((total, company) => total + company.projects.filter((project) => project.spi_status === "red" || project.cpi_status === "red").length, 0);
  const projectCount = data.companies.reduce((total, company) => total + company.projects.length, 0);

  return <div className="space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 className="text-lg font-semibold text-slate-900">داشبورد پایش هلدینگ</h1>
        <p className="mt-0.5 text-xs text-slate-500">
          آخرین گزارش پایدار: {data.report.period_label} ({formatJalaliDate(data.report.period_start)} تا {formatJalaliDate(data.report.period_end)})
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {onDownloadPack && <>
          <button type="button" disabled={downloadingFormat !== null && downloadingFormat !== undefined} onClick={() => onDownloadPack("pdf")}
            className="rounded-lg bg-[#163b48] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#102d37] disabled:opacity-50">
            {downloadingFormat === "pdf" ? "در حال ساخت PDF…" : "گزارش هفتگی PDF"}
          </button>
          <button type="button" disabled={downloadingFormat !== null && downloadingFormat !== undefined} onClick={() => onDownloadPack("xlsx")}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50">
            {downloadingFormat === "xlsx" ? "در حال ساخت Excel…" : "گزارش هفتگی Excel"}
          </button>
        </>}
        <label htmlFor="insights-weeks" className="text-xs text-slate-500">بازه روند</label>
        <select id="insights-weeks" value={weeks} onChange={(event) => onWeeksChange(Number(event.target.value))}
          className="rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs">
          {WEEK_CHOICES.map((choice) => <option key={choice} value={choice}>{toFa(String(choice))} هفته</option>)}
        </select>
        <ReportStatusBadge status={data.report.status as ReportStatus} />
      </div>
    </div>

    {(data.report.status === "needs_review" || data.report.status === "awaiting_user") && (
      <p className="rounded-xl border border-amber-200 bg-amber-50/80 px-3 py-2 text-xs text-amber-900">
        داده‌های فعلی از جدیدترین گزارش پردازش‌شده (در حال بازبینی) خوانده شده‌اند و هنوز منتشر نشده‌اند.
        {" "}
        <Link href={`/volume-reports/${data.report.id}`} className="font-medium underline">باز کردن گزارش</Link>
      </p>
    )}

    <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
      <KpiCard title="SPI هلدینگ (ΣEV÷ΣPV)" value={formatRatio(data.holding?.spi ?? null)} status={data.holding?.spi_status ?? null} hint="پیشرفت برنامه‌ای کل هلدینگ" />
      <KpiCard title="CPI هلدینگ (Σev÷ΣAC)" value={formatRatio(data.holding?.cpi ?? null)} status={data.holding?.cpi_status ?? null} hint="بازده هزینه‌ی کل هلدینگ" />
      <KpiCard title="حاشیه سود (EV−AC)" value={formatBillionRial(data.holding?.margin ?? null)} status={data.holding?.margin_state ?? null} hint="ارزش کسب‌شده منهای هزینه‌ی واقعی، میلیارد ریال" />
      <KpiCard title="پروژه‌های قرمز" value={`${toFa(String(redProjects))} از ${toFa(String(projectCount))}`} hint="پروژه‌هایی که SPI یا CPI شان قرمز است" />
    </div>

    <Card title="نقشه‌ی حرارتی پروژه‌ها (SPI × CPI)">
      <p className="mb-2 text-[11px] text-slate-400">رنگ هر خانه از بدترینِ دو شاخص می‌آید؛ با کلیک، کارت امتیاز شرکت باز می‌شود.</p>
      {data.companies.length ? <div className="space-y-2">
        {data.companies.map((company, idx) => <div key={company.company_id} className="flex flex-wrap items-start gap-2">
          <button type="button" onClick={() => setSelectedCompany(company.company_id)}
            className="min-w-[8rem] rounded-lg px-2 py-1 text-start text-xs font-semibold text-white" style={{ backgroundColor: getCompanyColor(company.company, idx, company.color) }}>
            {company.company}
          </button>
          <div className="flex flex-1 flex-wrap gap-1.5">
            {company.projects.map((project) => {
              const state = worseStatus(project.spi_status, project.cpi_status);
              return <button key={`${company.company_id}-${project.project}`} type="button"
                onClick={() => setSelectedCompany(company.company_id)}
                title={`${project.project ?? "—"} — SPI: ${project.spi ?? "—"} · CPI: ${project.cpi ?? "—"} · حاشیه: ${formatBillionRial(project.margin ?? null)}`}
                className={`min-w-[7rem] rounded-lg border px-2 py-1.5 text-start text-[11px] leading-4 ${LIGHT_CELL[state]}`}>
                <span className="block truncate font-medium">{project.project ?? "—"}</span>
                <span className="block text-[10px] opacity-80">SPI {project.spi ?? "—"} · CPI {project.cpi ?? "—"}</span>
              </button>;
            })}
            {!company.projects.length && <span className="text-[11px] text-slate-400">پروژه‌ای نیست</span>}
          </div>
        </div>)}
      </div> : <EmptyState title="شرکتی در این گزارش نیست" hint="با ثبت گزارش هفتگی شرکت‌ها، نقشه پر می‌شود." />}
    </Card>

    {active && <Card title={`کارت امتیاز ${active.company}`}>
      <p className="mb-2 text-[11px] text-slate-400">همان اعداد تب EVM همین گزارش، با چراغ‌راهنمای آستانه‌ای.</p>
      <ScorecardTable company={active} />
      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <div className="rounded-xl border border-slate-100 p-3">
          <p className="mb-2 text-xs font-semibold text-slate-600">دقت پیش‌بینی شرکت</p>
          <ForecastAccuracyPanel company={active} />
        </div>
        <div className="rounded-xl border border-slate-100 p-3">
          <p className="mb-2 text-xs font-semibold text-slate-600">تابلوی علل (از یادداشت مدیران)</p>
          <CausesBoard company={active} />
        </div>
      </div>
    </Card>}

    <Card title={`روند هفتگی SPI و CPI — ${toFa(String(data.trends.weeks))} هفته‌ی اخیر`}>
      <p className="mb-2 text-[11px] text-slate-400">میانگین ساده‌ی پروژه‌های هر شرکت در هر هفته.</p>
      <TrendsChart series={data.trends.series} companyFilter={active?.company ?? null} />
    </Card>
  </div>;
}

const PROCESSED_STATUSES = new Set(["published", "ready", "needs_review", "awaiting_user"]);

export function InsightsDashboardScreen() {
  const enabled = useVolumeEnabled();
  const { projects, loading: workspaceLoading } = useWorkspaceProjects();
  const [projectId, setProjectId] = useState<string | null>(null);
  const [weeks, setWeeks] = useState<number>(8);
  const [data, setData] = useState<InsightsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [downloadingFormat, setDownloadingFormat] = useState<"pdf" | "xlsx" | null>(null);
  const [downloadError, setDownloadError] = useState<unknown>(null);

  const handleDownloadPack = useCallback(async (format: "pdf" | "xlsx") => {
    if (!data?.report.id) return;
    setDownloadingFormat(format);
    setDownloadError(null);
    try {
      await volumeReportApi.downloadWeeklyPack(data.report.id, format);
    } catch (cause) {
      setDownloadError(cause);
    } finally {
      setDownloadingFormat(null);
    }
  }, [data]);

  useEffect(() => {
    if (projectId || !projects.length || !enabled) return;
    let live = true;
    const cancel = runSoon(() => {
      void (async () => {
        // Pick the first project that actually has a processed weekly report so users with multiple workspace
        // projects (e.g. a dedicated «گزارشات» project) do not land on an empty 404 by default.
        const checks = await Promise.all(
          projects.map(async (p) => {
            try {
              const reports = await volumeReportApi.list(p.id);
              return reports.some((r) => PROCESSED_STATUSES.has(r.status)) ? p.id : null;
            } catch {
              return null;
            }
          }),
        );
        if (!live) return;
        const withReports = checks.find((id): id is string => id !== null);
        setProjectId(withReports ?? projects[0]!.id);
      })();
    });
    return () => { live = false; cancel(); };
  }, [projects, projectId, enabled]);

  const load = useCallback(async (id: string, span: number) => {
    setLoading(true);
    setError(null);
    try {
      setData(await volumeReportApi.insights(id, span));
    } catch (cause) {
      setError(cause);
      setData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!enabled || !projectId) return;
    runSoon(() => { void load(projectId, weeks); });
  }, [enabled, projectId, weeks, load]);

  if (!enabled) return <EmptyState title="ماژول گزارش حجم عملیات فعال نیست" hint="از مدیر سیستم بخواهید VOLUME_REPORT_ENABLED را روشن کند." />;
  if (workspaceLoading) return <LoadingBlock label="در حال خواندن پروژه‌ها" />;
  if (!projects.length) return <EmptyState title="پروژه‌ای در دسترس نیست" hint="داشبورد پایش به یک پروژه‌ی فضای کاری و گزارش‌های هفتگی آن نیاز دارد." />;

  const noReportYet = error instanceof ApiError && error.status === 404;

  return <div className="space-y-4">
    <div className="flex flex-wrap items-center gap-2">
      <label htmlFor="insights-project" className="text-xs text-slate-500">پروژه</label>
      <select id="insights-project" value={projectId ?? ""} onChange={(event) => setProjectId(event.target.value)}
        className="rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs">
        {projects.map((project: Project) => <option key={project.id} value={project.id}>{project.name}</option>)}
      </select>
      <Link href="/volume-reports" className="text-xs text-teal-700 hover:underline">گزارش‌ها</Link>
      <Link href="/volume-reports/analytics" className="text-xs text-teal-700 hover:underline">نمای سبد</Link>
    </div>
    {noReportYet ? (
      <EmptyState
        title="برای این پروژه هنوز گزارش هفتگی پردازش‌شده‌ای وجود ندارد"
        hint="از فهرست بالا پروژه‌ای را انتخاب کنید که گزارش هفتگی در آن اجرا شده باشد، یا در بخش گزارش حجم عملیات یک گزارش بسازید."
        action={<Link href="/volume-reports" className="inline-flex items-center rounded-xl bg-[#163b48] px-4 py-2 text-xs font-medium text-white hover:bg-[#102d37]">رفتن به گزارش حجم عملیات</Link>}
      />
    ) : error ? (
      <ErrorBox error={error} onRetry={() => projectId && void load(projectId, weeks)} />
    ) : null}
    {downloadError ? <ErrorBox error={downloadError} fallback="دانلود گزارش هفتگی ناموفق بود." /> : null}
    {loading && <LoadingBlock label="در حال محاسبه‌ی شاخص‌ها" />}
    {!loading && !error && data && <InsightsDashboard data={data} weeks={weeks} onWeeksChange={setWeeks} onDownloadPack={(f) => void handleDownloadPack(f)} downloadingFormat={downloadingFormat} />}
  </div>;
}
