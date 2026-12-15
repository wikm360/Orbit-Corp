"use client";

import { useOceanEchartsTheme } from "@/shared/theme/useOceanEchartsTheme";


import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ApiError } from "@/shared/lib/apiClient";

import { volumeReportApi } from "../api/volumeReportApi";
import { Card, EmptyState, ErrorBox, LoadingBlock } from "./common";
import { formatBillionRial, formatQuantity, formatRatio, toChartNumber } from "../lib/format";
import { formatJalaliDate, toFa } from "../lib/jalali";
import { runSoon } from "../lib/defer";
import type { AnalyticsEvmSeries, AnalyticsResponse, ExpensesResponse } from "../types";

function Metric({ label, value, hint, tone = "text-slate-900" }: { label: string; value: string; hint: string; tone?: string }) {
  return <div title={hint} className="rounded-xl border border-slate-100 bg-slate-50 px-4 py-3">
    <p className="text-[11px] text-slate-500">{label}</p><p className={`mt-1 text-lg font-semibold ${tone}`}>{value}</p>
  </div>;
}

function ratioTone(value: number) { return value >= 100 ? "bg-emerald-500" : value >= 80 ? "bg-amber-400" : "bg-rose-500"; }

function EvmTrend({ series }: { series: AnalyticsEvmSeries[] }) {
  const [selected, setSelected] = useState(0);
  const host = useRef<HTMLDivElement>(null);
  const active = series[Math.min(selected, Math.max(0, series.length - 1))];
  const { mode, themeName, themeDefinition } = useOceanEchartsTheme();
  useEffect(() => {
    if (!host.current || !active?.points.length) return;
    let disposed = false;
    let chart: { setOption: (option: unknown, notMerge?: boolean) => void; resize: () => void; dispose: () => void } | null = null;
    const element = host.current;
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
          color: ["#4D8DFF", "#2BB8B4", "#F2C230"],
          tooltip: { trigger: "axis" }, legend: { bottom: 0, textStyle: { fontFamily: "inherit" } },
          grid: { left: 52, right: 18, top: 18, bottom: 48 },
          xAxis: { type: "category", data: active.points.map((point) => formatJalaliDate(point.period_end)), axisLabel: { fontFamily: "inherit" } },
          yAxis: { type: "value", name: "میلیارد ریال", axisLabel: { formatter: (v: number) => toFa(String(v)) } },
          series: ([ ["PV", "pv"], ["EV", "ev"], ["AC", "ac"] ] as const).map(([name, key]) => ({
            name, type: "line", smooth: false, connectNulls: false, showSymbol: true,
            data: active.points.map((point) => point[key] ? toChartNumber(point[key] as string) / 1_000_000_000 : null),
          })),
        }, true);
        observer.observe(element);
      } catch { /* the exact figures remain available in the table below */ }
    })();
    return () => { disposed = true; observer.disconnect(); chart?.dispose(); };
  }, [active, mode, themeName, themeDefinition]);

  if (!series.length) return <EmptyState title="سری EVM برای این پروژه در دسترس نیست" hint="با ثبت گزارش‌های هفتگی و تأیید معناشناسی EVM، روند اینجا نمایش داده می‌شود." />;
  return <Card title="روند هفتگی EVM" actions={<select aria-label="انتخاب پروژه برای روند EVM" value={selected} onChange={(event) => setSelected(Number(event.target.value))} className="rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs">
    {series.map((item, index) => <option key={`${item.company}-${item.project}-${index}`} value={index}>{item.company} · {item.project}</option>)}
  </select>}>
    <div role="img" aria-label="نمودار روند هفتگی PV، EV و AC" className="h-64 w-full" ref={host} />
    {active?.points.some((point) => point.ev_is_period_income === true) && <p className="text-[11px] text-amber-800">در بخشی از این سری، EV با درآمد همان هفته برابر بوده است؛ این مقادیر را تجمعی فرض نکنید.</p>}
    <div className="mt-3 overflow-x-auto rounded-xl border border-slate-100"><table className="w-full min-w-[620px] text-xs">
      <thead className="bg-slate-50 text-slate-600"><tr>{["دوره", "PV", "EV", "AC", "CPI", "SPI"].map((label) => <th key={label} className="px-3 py-2 text-start font-medium">{label}</th>)}</tr></thead>
      <tbody>{active?.points.map((point) => <tr key={point.period_end} className="border-t border-slate-100">
        <td className="px-3 py-2">{formatJalaliDate(point.period_end)}</td><td className="px-3 py-2">{formatBillionRial(point.pv)}</td>
        <td className="px-3 py-2">{formatBillionRial(point.ev)}</td><td className="px-3 py-2">{formatBillionRial(point.ac)}</td>
        <td className="px-3 py-2">{formatRatio(point.cpi === null ? null : String(point.cpi))}</td><td className="px-3 py-2">{formatRatio(point.spi === null ? null : String(point.spi))}</td>
      </tr>)}</tbody>
    </table></div>
    <p className="mt-2 text-[10px] text-slate-400">ارقام نمودار به میلیارد ریال‌اند؛ جدول مقدار دقیق نمایش را از پاسخ API می‌گیرد. روند به‌تنهایی علت تغییر را اثبات نمی‌کند.</p>
  </Card>;
}

export function AnalyticsPanel({ reportId, refreshKey }: { reportId: string; refreshKey: number }) {
  const [data, setData] = useState<AnalyticsResponse | null>(null);
  const [expenses, setExpenses] = useState<ExpensesResponse | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  // Explicit expansion controls (audit A8): nothing is silently truncated without a total count and toggle.
  const [showAllAchievement, setShowAllAchievement] = useState(false);
  const [showAllPrices, setShowAllPrices] = useState(false);
  const [expandedSheets, setExpandedSheets] = useState<Record<string, boolean>>({});
  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const [analytics, detail] = await Promise.all([volumeReportApi.analytics(reportId), volumeReportApi.expenses(reportId)]);
      setData(analytics); setExpenses(detail);
    } catch (cause) { setError(cause); }
    finally { setLoading(false); }
  }, [reportId]);
  useEffect(() => runSoon(() => void load()), [load, refreshKey]);

  const attention = useMemo(() => (data?.achievement ?? []).filter((row) => row.stale_plan || row.missing_actual), [data]);
  if (loading) return <LoadingBlock label="در حال آماده‌سازی تحلیل عملکرد..." />;
  if (error) {
    if (error instanceof ApiError && error.status === 404) return <Card title="تحلیل عملکرد">
      <EmptyState title="تحلیل آنالیتیکس در این محیط فعال نیست" hint="برای نمایش این بخش، مدیر سیستم باید VR_ANALYTICS_ENABLED را فعال کند. گزارش‌های عادی همچنان در دسترس‌اند." />
    </Card>;
    return <ErrorBox error={error} onRetry={() => void load()} fallback="دریافت تحلیل عملکرد ناموفق بود." />;
  }
  if (!data) return <EmptyState title="داده‌ای برای تحلیل وجود ندارد" />;
  const brokenMachines = data.expenses.reduce((sum, row) => sum + row.machines_broken, 0);
  const totalCost = data.expenses.reduce((sum, row) => sum + (row.cost_month ?? 0), 0);
  const unmatched = data.trust.reduce((sum, row) => sum + row.lines_unmatched, 0);
  const totalLines = data.trust.reduce((sum, row) => sum + row.lines_total, 0);

  return <div className="space-y-4" dir="rtl">
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-sky-100 bg-sky-50 px-4 py-3 text-xs text-sky-950">
      <span>دوره‌ی {data.period.label} · این صفحه محاسبات قطعی و وضعیت کیفیت داده را نشان می‌دهد؛ پیشنهاد علّی تولید نمی‌کند.</span>
      <span>سؤال باز: {toFa(data.open_questions)}</span>
    </div>
    <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
      <Metric label="ردیف‌های تحقق" value={toFa(data.achievement.length)} hint="تعداد ترکیب‌های کارگاه و آیتم که برنامه یا مقدار واقعی دارند." />
      <Metric label="موارد نیازمند توجه" value={toFa(attention.length)} hint="برنامه‌ی بدون تغییر نسبت به گزارش قبل یا آیتم برنامه‌ریزی‌شده‌ای که این هفته مقدار واقعی ندارد." tone={attention.length ? "text-amber-700" : "text-emerald-700"} />
      <Metric label="هزینه‌ی ماه ثبت‌شده" value={`${formatBillionRial(String(totalCost))} میلیارد ریال`} hint="جمع هزینه‌ی ماه از شیت‌های هزینه‌ی خوانده‌شده؛ با هزینه‌ی حسابداری یکی نیست." />
      <Metric label="ردیف‌های تطبیق‌نیافته" value={`${toFa(unmatched)} از ${toFa(totalLines)}`} hint="ردیف‌های عملیاتی که به آیتم استاندارد وصل نشده‌اند." tone={unmatched ? "text-amber-700" : "text-emerald-700"} />
    </div>
    <Card title="برنامه در برابر مقدار واقعی" actions={<span className="text-[11px] text-slate-500">{toFa(attention.length)} علامت داده‌ای</span>}>
      {!data.achievement.length ? <EmptyState title="داده‌ی برنامه/واقعی برای این گزارش نداریم" /> : <div className="overflow-x-auto"><table className="w-full min-w-[720px] text-xs">
        <thead className="bg-slate-50 text-slate-600"><tr>{["شرکت / کارگاه", "آیتم", "برنامه", "واقعی", "تحقق", "وضعیت"].map((label) => <th key={label} className="px-3 py-2 text-start font-medium">{label}</th>)}</tr></thead>
        <tbody>{(showAllAchievement ? data.achievement : data.achievement.slice(0, 80)).map((row, index) => <tr key={`${row.company}-${row.site}-${row.item}-${index}`} className="border-t border-slate-100">
          <td className="px-3 py-2">{row.company} · {row.site}</td><td className="px-3 py-2">{row.item}</td>
          <td className="px-3 py-2">{formatQuantity(row.planned, 2)} {row.unit}</td><td className="px-3 py-2">{formatQuantity(row.actual, 2)} {row.unit}</td>
          <td className="px-3 py-2">{row.ach_pct === null ? "—" : `${toFa(row.ach_pct.toLocaleString("en-US", { maximumFractionDigits: 1 }))}٪`}
            {row.ach_pct !== null && <div className="mt-1 h-1.5 w-24 rounded-full bg-slate-100"><div className={`h-full rounded-full ${ratioTone(row.ach_pct)}`} style={{ width: `${Math.min(row.ach_pct, 100)}%` }} /></div>}
          </td><td className="px-3 py-2"><div className="flex flex-wrap gap-1">{row.stale_plan && <span className="rounded-full bg-amber-100 px-2 py-0.5 text-amber-800">برنامه بدون تغییر</span>}{row.missing_actual && <span className="rounded-full bg-rose-100 px-2 py-0.5 text-rose-800">بدون مقدار واقعی</span>}{!row.stale_plan && !row.missing_actual && <span className="text-slate-400">—</span>}</div></td>
        </tr>)}</tbody>
      </table>{data.achievement.length > 80 && <div className="flex items-center justify-center gap-3 p-2 text-[11px] text-slate-500">
        <span>نمایش {toFa(showAllAchievement ? data.achievement.length : 80)} از {toFa(data.achievement.length)} ردیف</span>
        <button type="button" onClick={() => setShowAllAchievement((v) => !v)} className="font-medium text-teal-700 hover:underline">{showAllAchievement ? "نمایش کمتر" : "نمایش همه"}</button>
      </div>}</div>}
      <p className="mt-2 text-[10px] text-slate-400">تحقق بالاتر از ۱۰۰٪ به‌تنهایی نشانه‌ی عملکرد بهتر نیست؛ برنامه‌ی کپی‌شده یا تفاوت در ثبت هفتگی می‌تواند آن را بزرگ‌نمایی کند.</p>
    </Card>
    <EvmTrend series={data.evm_series} />
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="کیفیت داده به تفکیک شرکت">
        {!data.trust.length ? <EmptyState title="شاخص کیفیتی در دسترس نیست" /> : <div className="space-y-3">{data.trust.map((row) => <div key={row.company_id} className="rounded-xl border border-slate-100 p-3">
          <div className="flex items-center justify-between text-xs"><span className="font-medium text-slate-800">{row.company}</span><span className="font-semibold">{toFa(row.score)} از ۱۰۰</span></div>
          <div className="mt-2 h-2 rounded-full bg-slate-100"><div className={`h-full rounded-full ${row.score >= 80 ? "bg-emerald-500" : row.score >= 60 ? "bg-amber-400" : "bg-rose-500"}`} style={{ width: `${row.score}%` }} /></div>
          <p className="mt-2 text-[10px] text-slate-500">تطبیق‌نیافته: {toFa(row.unmatched_pct)}٪ · هشدار: {toFa(row.warnings)} · سؤال باز: {toFa(row.open_questions)} · کارگاه تأییدنشده: {toFa(row.unconfirmed_sites)}</p>
        </div>)}</div>}
        <p className="mt-2 text-[10px] text-slate-400">این امتیاز اولیه‌ی کیفیت داده است، نه رتبه‌بندی عملکرد شرکت‌ها.</p>
      </Card>
      <Card title="هزینه و منابع کارگاه">
        {!data.expenses.length ? <EmptyState title="شیت هزینه‌ی قابل‌خواندن در این گزارش پیدا نشد" hint="نبود داده به معنی صفر بودن هزینه نیست." /> : <div className="overflow-x-auto"><table className="w-full min-w-[520px] text-xs">
          <thead className="bg-slate-50 text-slate-600"><tr>{["شرکت / کارگاه", "هزینه‌ی ماه (میلیارد ریال)", "نفر", "ماشین فعال / خراب", "ساعت ثبت‌شده"].map((label) => <th key={label} className="px-3 py-2 text-start font-medium">{label}</th>)}</tr></thead>
          <tbody>{data.expenses.map((row, index) => <tr key={`${row.company}-${row.site_id ?? index}`} className="border-t border-slate-100"><td className="px-3 py-2">{row.company} · {row.site ?? "کارگاه نامشخص"}</td><td className="px-3 py-2">{formatBillionRial(row.cost_month === null ? null : String(row.cost_month))}</td><td className="px-3 py-2">{row.headcount === null ? "—" : toFa(row.headcount)}</td><td className="px-3 py-2">{toFa(row.machines_active)} / {toFa(row.machines_broken)} از {toFa(row.machines)}</td><td className="px-3 py-2">{toFa(row.fleet_hours.toLocaleString("en-US", { maximumFractionDigits: 1 }))}</td></tr>)}</tbody>
        </table></div>}
        <p className="mt-2 text-[10px] text-slate-400">{toFa(brokenMachines)} ماشین خراب در داده‌ی ثبت‌شده. این ارقام از شیت هفتگی‌اند و جایگزین دفتر مالی راهکاران نیستند.</p>
      </Card>
    </div>
    {expenses?.sheets.length ? <Card title="منبع ریزهزینه‌ها">
      <div className="space-y-3">{expenses.sheets.map((sheet, index) => {
        const sheetKey = `${sheet.filename}-${sheet.sheet_name}-${index}`;
        const expanded = !!expandedSheets[sheetKey];
        const machinesToShow = expanded ? sheet.machines : sheet.machines.slice(0, 20);
        const itemsToShow = expanded ? sheet.items : sheet.items.slice(0, 20);
        const hasMore = sheet.machines.length > 20 || sheet.items.length > 20;
        return <details key={sheetKey} className="rounded-xl border border-slate-100 p-3">
          <summary className="cursor-pointer text-xs font-medium text-slate-800">
            {sheet.company} · {sheet.site ?? sheet.sheet_name}
            {!sheet.site && sheet.raw_site_name && <span className="ms-1.5 rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-normal text-amber-800">عنوان خام: {sheet.raw_site_name} (بدون تطبیق کارگاه)</span>}
            <span className="font-normal text-slate-500"> — {sheet.filename} / {sheet.sheet_name}</span>
          </summary>
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            <div><p className="mb-1 text-[11px] font-medium text-slate-600">ماشین‌آلات ({toFa(machinesToShow.length)} از {toFa(sheet.machines.length)})</p><ul className="space-y-1 text-[11px] text-slate-600">{machinesToShow.map((machine, i) => <li key={`${machine.code}-${i}`} className="flex justify-between gap-2"><span>ردیف {toFa(machine.row_no)} · {machine.name ?? machine.code ?? "ماشین بدون نام"} · {machine.description ?? ""}</span><span>{machine.hours === null ? "—" : `${toFa(machine.hours)} ساعت`} · {formatBillionRial(machine.cost === null ? null : String(machine.cost))}</span></li>)}</ul></div>
            <div><p className="mb-1 text-[11px] font-medium text-slate-600">نیروی انسانی و اقلام هزینه ({toFa(itemsToShow.length)} از {toFa(sheet.items.length)})</p><p className="text-[11px] text-slate-600">نفرات: {sheet.labor?.headcount == null ? "—" : toFa(sheet.labor.headcount)} · هزینه: {formatBillionRial(sheet.labor?.cost == null ? null : String(sheet.labor.cost))} میلیارد ریال</p>
              <ul className="mt-1 space-y-1 text-[11px] text-slate-600">{itemsToShow.map((item, i) => <li key={`${item.name}-${i}`} className="flex justify-between gap-2"><span>ردیف {toFa(item.row_no)} · {item.name}</span><span>{formatBillionRial(item.cost === null ? null : String(item.cost))}</span></li>)}</ul></div>
          </div>
          {hasMore && <div className="mt-2 text-center"><button type="button" onClick={() => setExpandedSheets((prev) => ({ ...prev, [sheetKey]: !expanded }))} className="text-[11px] font-medium text-teal-700 hover:underline">{expanded ? "نمایش کمتر (۲۰ ردیف اول)" : `نمایش همه‌ی ردیف‌ها (${toFa(sheet.machines.length)} ماشین · ${toFa(sheet.items.length)} قلم)`}</button></div>}
        </details>;
      })}</div>
    </Card> : null}
    {expenses?.line_prices?.length ? <Card title="قیمت واحد و ارزش ردیف‌های صورت‌وضعیت">
      <p className="mb-3 text-[11px] text-slate-500">قیمت‌ها از شیت‌های درآمدی قابل‌خواندن آمده‌اند و جدا از کمیت عملیاتی نگهداری می‌شوند.</p>
      <div className="overflow-x-auto rounded-xl border border-slate-100"><table className="w-full min-w-[900px] text-xs">
        <thead className="bg-slate-50 text-slate-600"><tr>{["منبع", "شرح", "مقدار", "قیمت واحد (ریال)", "مبلغ پایه (میلیارد ریال)", "با ضرایب (میلیارد ریال)"].map((label) => <th key={label} className="px-3 py-2 text-start font-medium">{label}</th>)}</tr></thead>
        <tbody>{(showAllPrices ? expenses.line_prices : expenses.line_prices.slice(0, 200)).map((row, index) => <tr key={`${row.filename}-${row.sheet_name}-${row.row_no}-${index}`} className="border-t border-slate-100">
          <td className="px-3 py-2">{row.company} · {row.sheet_name} · ردیف {toFa(row.row_no)}{row.kind === "lump" ? " · مقطوع" : ""}</td>
          <td className="px-3 py-2">{row.description ?? "—"}</td><td className="px-3 py-2">{row.quantity === null ? "—" : `${formatQuantity(row.quantity, 2)} ${row.unit ?? ""}`}</td>
          <td className="px-3 py-2">{formatQuantity(row.unit_price, 2)}</td><td className="px-3 py-2">{formatBillionRial(row.base_total)}</td><td className="px-3 py-2">{formatBillionRial(row.adjusted_total)}</td>
        </tr>)}</tbody>
      </table></div>
      {expenses.line_prices.length > 200 && <div className="mt-2 flex items-center justify-center gap-3 text-[11px] text-slate-500">
        <span>نمایش {toFa(showAllPrices ? expenses.line_prices.length : 200)} از {toFa(expenses.line_prices.length)} ردیف</span>
        <button type="button" onClick={() => setShowAllPrices((v) => !v)} className="font-medium text-teal-700 hover:underline">{showAllPrices ? "نمایش کمتر" : "نمایش همه"}</button>
      </div>}
    </Card> : null}
  </div>;
}
