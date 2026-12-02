"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { volumeReportApi } from "@/features/volume-reports/api/volumeReportApi";
import { CompanyProfileBody } from "../components/CompanyProfileSlide";
import {
  CompanyComparisonSlide,
  COMPANY_COMPARISON_MODE_LABEL,
  COMPANY_COMPARISON_MODES,
  type CompanyComparisonMode,
} from "../components/CompanyComparisonSlide";
import { CompanyMark, HoldingRadialOverview } from "../components/HoldingRadialOverview";
import { SummarySlideContent } from "../components/SummarySlideViews";
import { CompanyShareGrid, type CompanyContribution, type ItemShareData } from "../components/CompanyShareGrid";
import { NarrativeSlideView, getCompanyNarrativeItems } from "../components/NarrativeSlideView";
import { ScorecardTable } from "../components/ScorecardTable";
import { Slide, type SlideSpec } from "../components/PresentationSlide";
import { ErrorBox, LoadingBlock } from "@/features/volume-reports/components/common";
import { runSoon } from "@/features/volume-reports/lib/defer";
import { formatJalaliDate, formatWeekLabel, toFa } from "@/features/volume-reports/lib/jalali";
import {
  addDecimalStrings,
  buildOverviewWheelCompanies,
  formatCompanyScorecardPeriodNote,
  getCanonicalCompanyName,
  getCompanyColor,
  mergeCoatCatalog,
  mergeCoatResultRows,
  splitSharePages,
} from "../lib/presentation";
import { balancedChunks, chunks, groupByCompany, groupByProject } from "../lib/presentationGroups";
import { downloadPdf, useSlideScale } from "../lib/presentationExport";
import type { CatalogItem, Company, EvmResponse, PreviousActualsResponse, ReportDetail, ResultRow, ResultsResponse } from "@/features/volume-reports/types";

const NAVY = "#252850";
const READY_STATUSES = new Set(["awaiting_user", "needs_review", "ready", "published"]);

export function PresentationScreen({ reportId }: { reportId: string }) {
  const [report, setReport] = useState<ReportDetail | null>(null);
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [holding, setHolding] = useState<ResultsResponse | null>(null);
  const [companyRows, setCompanyRows] = useState<ResultRow[]>([]);
  const [siteRows, setSiteRows] = useState<ResultRow[]>([]);
  const [holdingPlanned, setHoldingPlanned] = useState<ResultsResponse | null>(null);
  const [companyPlannedRows, setCompanyPlannedRows] = useState<ResultRow[]>([]);
  const [sitePlannedRows, setSitePlannedRows] = useState<ResultRow[]>([]);
  const [settingsCompanies, setSettingsCompanies] = useState<Company[]>([]);
  const [evm, setEvm] = useState<EvmResponse | null>(null);
  const [previousActuals, setPreviousActuals] = useState<PreviousActualsResponse | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [exporting, setExporting] = useState<{ done: number; total: number } | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const [comparisonMode, setComparisonMode] = useState<CompanyComparisonMode>("overview");
  const { scale, ref: pageRef } = useSlideScale();

  const load = useCallback(async () => {
    setError(null);
    try {
      const [
        detail,
        items,
        holdingResult,
        companyResult,
        siteResult,
        companyPlannedResult,
        holdingPlannedResult,
        sitePlannedResult,
        companySettings,
        evmResult,
        previousActualsResult,
      ] = await Promise.all([
        volumeReportApi.get(reportId),
        volumeReportApi.catalog(),
        volumeReportApi.results(reportId, "holding"),
        volumeReportApi.results(reportId, "company"),
        volumeReportApi.results(reportId, "site"),
        volumeReportApi.results(reportId, "company", [], "planned").catch(() => null),
        volumeReportApi.results(reportId, "holding", [], "planned").catch(() => null),
        volumeReportApi.results(reportId, "site", [], "planned").catch(() => null),
        volumeReportApi.settings.companies().catch(() => [] as Company[]),
        volumeReportApi.evm(reportId).catch(() => null),
        volumeReportApi.previousActuals(reportId, "holding").catch(() => null),
      ]);
      setReport(detail);
      setCatalog(items);
      setHolding(holdingResult);
      setCompanyRows(companyResult.rows);
      setSiteRows(siteResult.rows);
      setCompanyPlannedRows(companyPlannedResult?.rows ?? []);
      setHoldingPlanned(holdingPlannedResult ?? null);
      setSitePlannedRows(sitePlannedResult?.rows ?? []);
      setSettingsCompanies(companySettings);
      setEvm(evmResult);
      setPreviousActuals(previousActualsResult);
    } catch (reason) {
      setError(reason);
    }
  }, [reportId]);

  useEffect(() => runSoon(() => void load()), [load]);

  const weekSubtitle = useMemo(() => {
    if (!report) return "";
    if (report.period_label && /هفته\s+(اول|دوم|سوم|چهارم|پنجم)/i.test(report.period_label)) {
      return toFa(report.period_label);
    }
    if (report.period_start) {
      const derived = formatWeekLabel(report.period_start);
      if (derived) return derived;
    }
    if (report.period_label && !report.period_label.includes("تا")) {
      return toFa(report.period_label);
    }
    return "هفته اول آبان ۱۴۰۵";
  }, [report]);

  const slides = useMemo<SlideSpec[]>(() => {
    if (!report || !holding) return [];
    const { items: visibleItems, coatUnit, coatDecimals } = mergeCoatCatalog(catalog);
    const mergedHoldingRows = mergeCoatResultRows(holding.rows, coatUnit, coatDecimals);
    const mergedHoldingPlannedRows = mergeCoatResultRows(holdingPlanned?.rows ?? [], coatUnit, coatDecimals);
    const mergedCompanyRows = mergeCoatResultRows(companyRows, coatUnit, coatDecimals);
    const mergedCompanyPlannedRows = mergeCoatResultRows(companyPlannedRows, coatUnit, coatDecimals);
    const mergedSiteRows = mergeCoatResultRows(siteRows, coatUnit, coatDecimals);
    const mergedSitePlannedRows = mergeCoatResultRows(sitePlannedRows, coatUnit, coatDecimals);

    const holdingMap = new Map(mergedHoldingRows.map((row) => [row.item_key, row]));
    const holdingPlannedMap = new Map(mergedHoldingPlannedRows.map((row) => [row.item_key, row]));
    const companies = groupByCompany(mergedCompanyRows, mergedCompanyPlannedRows, settingsCompanies);
    const projects = groupByProject(mergedSiteRows, mergedSitePlannedRows, settingsCompanies);
    const period = weekSubtitle || report.period_label;
    const hasAnyReportPlanned =
      mergedCompanyPlannedRows.some((r) => Number.parseFloat(r.qty || "0") > 0) ||
      mergedSitePlannedRows.some((r) => Number.parseFloat(r.qty || "0") > 0);
    const result: SlideSpec[] = [];

    result.push({
      key: "cover",
      render: () => (
        <section className="presentation-slide-print">
          <div
            className="slide-canvas flex bg-[#252850] text-white"
            style={{ backgroundColor: NAVY, color: "#ffffff" }}
            data-slide-bg={NAVY}
          >
            <div className="absolute inset-y-0 start-0 w-4 bg-[#fed836]" />
            <div className="flex min-w-0 flex-1 flex-col justify-center ps-14 pe-8">
              <div className="mb-4 inline-flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-[#fed836]" />
                <span className="text-[20px] font-bold text-[#fed836]">گزارش مدیریتی احجام عملیات اجرایی</span>
              </div>
              <h1 className="max-w-[820px] text-[64px] font-black leading-[1.25] text-white">گزارش عملکرد هلدینگ عمرانی</h1>
              <h2 className="mt-4 text-[32px] font-bold text-[#fed836]">{weekSubtitle}</h2>
              <div className="mt-8 h-1.5 w-32 rounded-full bg-[#fed836]" />
              <div className="mt-6 flex flex-col gap-1 text-[20px] text-white/80">
                <span className="text-[18px] text-white/60">{formatJalaliDate(report.period_start)} تا {formatJalaliDate(report.period_end)}</span>
              </div>
            </div>
            <div className="flex w-[44%] items-center justify-center pe-10">
              <div className="flex items-center justify-center gap-8 rounded-[40px] bg-white p-8 shadow-2xl">
                <div className="flex items-center justify-center">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src="/volume-reports/jihad_nasr_kerman.png"
                    alt="لوگوی جهاد نصر کرمان"
                    loading="eager"
                    decoding="sync"
                    width={210}
                    height={190}
                    className="h-[190px] w-[210px] object-contain"
                  />
                </div>
                <div className="h-36 w-px bg-slate-200" />
                <div className="flex items-center justify-center">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src="/volume-reports/logo_mehvar.png"
                    alt="لوگوی شرکت محور گستر نصر"
                    loading="eager"
                    decoding="sync"
                    width={210}
                    height={190}
                    className="h-[190px] w-[210px] object-contain"
                  />
                </div>
              </div>
            </div>
          </div>
        </section>
      ),
    });

    const companySites = new Map<string, Set<string>>();
    for (const row of [...mergedSiteRows, ...mergedSitePlannedRows]) {
      const compKey = row.company_id ?? row.company;
      const siteKey = row.site_id ?? row.site;
      if (!compKey || !siteKey) continue;
      let sites = companySites.get(compKey);
      if (!sites) {
        sites = new Set();
        companySites.set(compKey, sites);
      }
      sites.add(siteKey);
    }
    const overviewCompanies = buildOverviewWheelCompanies(
      companies.map((company) => ({
        id: company.id,
        name: company.name,
        projectCount: (companySites.get(company.id) ?? companySites.get(company.name))?.size ?? 0,
      })),
      settingsCompanies,
    );
    result.push({
      key: "overview",
      render: (page) => (
        <Slide title="نمای کلی گزارش" subtitle={period} page={page} period={period}>
          <HoldingRadialOverview companies={overviewCompanies} totalProjects={projects.length} />
        </Slide>
      ),
    });

    const mergedPreviousHoldingRows = mergeCoatResultRows(previousActuals?.rows ?? [], coatUnit, coatDecimals);
    const previousHoldingMap = new Map(mergedPreviousHoldingRows.map((row) => [row.item_key, row]));

    result.push({
      key: "summary",
      render: (page) => (
        <Slide
          title="خلاصه عملکرد هلدینگ"
          subtitle={period}
          page={page}
          period={period}
        >
          <SummarySlideContent
            items={visibleItems}
            holdingMap={holdingMap}
            previousHoldingMap={previousHoldingMap}
            previousReportLabel={previousActuals?.previous_report?.period_label}
          />
        </Slide>
      ),
    });

    const plannedCompanyGroupMap = new Map<string, Map<string, ResultRow>>();
    for (const row of mergedCompanyPlannedRows) {
      if (!row.company_id) continue;
      let sub = plannedCompanyGroupMap.get(row.company_id);
      if (!sub) {
        sub = new Map();
        plannedCompanyGroupMap.set(row.company_id, sub);
      }
      sub.set(row.item_key, row);
    }

    const plannedProjectGroupMap = new Map<string, Map<string, ResultRow>>();
    for (const row of mergedSitePlannedRows) {
      const id = row.site_id ?? row.site;
      if (!id) continue;
      let sub = plannedProjectGroupMap.get(id);
      if (!sub) {
        sub = new Map();
        plannedProjectGroupMap.set(id, sub);
      }
      sub.set(row.item_key, row);
    }

    const activeItemKeys = new Set([
      ...mergedHoldingRows.filter((r) => Number.parseFloat(r.qty || "0") > 0).map((r) => r.item_key),
      ...mergedHoldingPlannedRows.filter((r) => Number.parseFloat(r.qty || "0") > 0).map((r) => r.item_key),
      ...mergedCompanyRows.filter((r) => Number.parseFloat(r.qty || "0") > 0).map((r) => r.item_key),
      ...mergedCompanyPlannedRows.filter((r) => Number.parseFloat(r.qty || "0") > 0).map((r) => r.item_key),
      ...mergedSiteRows.filter((r) => Number.parseFloat(r.qty || "0") > 0).map((r) => r.item_key),
      ...mergedSitePlannedRows.filter((r) => Number.parseFloat(r.qty || "0") > 0).map((r) => r.item_key),
    ]);
    const filteredMetrics = visibleItems.filter((item) => activeItemKeys.has(item.key));
    const tableMetrics = filteredMetrics.length ? filteredMetrics : visibleItems;

    const tableLegend = hasAnyReportPlanned ? (
      <div className="flex items-center gap-3 rounded-full border border-[#252850]/10 bg-white/90 px-3.5 py-1 text-[12px] font-semibold text-slate-700 shadow-sm">
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-[#252850]" />
          <span>عملکرد واقعی</span>
        </span>
        <span className="h-3 w-px bg-slate-300" />
        <span className="flex items-center gap-1.5">
          <span className="text-[#9b7a05]">برنامه:</span>
          <span className="text-slate-500">حجم مصوب</span>
        </span>
      </div>
    ) : undefined;

    const companyScorecardPeriodNote = formatCompanyScorecardPeriodNote(
      report.period_start,
      report.period_end,
    );
    const companyScorecardBadge = companyScorecardPeriodNote ? (
      <span className="inline-flex items-center gap-2 whitespace-nowrap rounded-full border border-[#252850]/12 bg-white px-4 py-1 text-[14px] font-bold text-[#252850] shadow-sm">
        <span className="h-2 w-2 shrink-0 rounded-full bg-[#fed836]" />
        <span>{companyScorecardPeriodNote}</span>
      </span>
    ) : undefined;

    // A selectable holding-wide comparison is deliberately placed immediately before company scorecards.
    // The toolbar controls the single comparison slide and therefore the selected view is also exported to PDF.
    result.push({
      key: `company-comparison-${comparisonMode}`,
      render: (page) => (
        <Slide
          title="مقایسه شرکت‌ها و هلدینگ"
          subtitle={`${period} · ${COMPANY_COMPARISON_MODE_LABEL[comparisonMode]}`}
          page={page}
          period={period}
        >
          <CompanyComparisonSlide
            mode={comparisonMode}
            companies={evm?.actual.companies ?? []}
            holding={evm?.actual.holding ?? null}
          />
        </Slide>
      ),
    });

    // 1. Company Shares / Pie Charts: immediately after holding executive summary
    const shareDataList: ItemShareData[] = tableMetrics
      .map((item) => {
        const contributions: CompanyContribution[] = [];
        let sumQtyStr = "0";
        for (let cIdx = 0; cIdx < companies.length; cIdx += 1) {
          const comp = companies[cIdx]!;
          const row = comp.rows.get(item.key);
          const qty = row ? Number.parseFloat(row.qty || "0") : 0;
          if (qty > 0) {
            sumQtyStr = addDecimalStrings(sumQtyStr, row!.qty || "0");
            contributions.push({
              companyId: comp.id,
              companyName: comp.name,
              qty,
              pct: 0,
              color: getCompanyColor(comp.name, cIdx),
            });
          }
        }
        const holdingRow = holdingMap.get(item.key);
        const holdingQty = holdingRow ? Number.parseFloat(holdingRow.qty || "0") : 0;
        const sumQty = contributions.reduce((acc, c) => acc + c.qty, 0);
        const baseTotal = sumQty > 0 ? sumQty : holdingQty;
        const baseTotalStr = sumQty > 0 ? sumQtyStr : (holdingRow?.qty ?? "0");
        if (baseTotal > 0) {
          for (const c of contributions) {
            c.pct = (c.qty / baseTotal) * 100;
          }
          contributions.sort((a, b) => b.qty - a.qty);
        }
        return {
          item,
          totalQty: baseTotal,
          totalQtyStr: baseTotalStr,
          contributions,
        };
      })
      .filter((data) => data.totalQty > 0);

    const activeShareData =
      shareDataList.length > 0
        ? shareDataList
        : tableMetrics.map((item) => ({
            item,
            totalQty: 0,
            totalQtyStr: "0",
            contributions: [],
          }));

    const companyShareLegend = (
      <div
        className={`flex flex-wrap items-center gap-4 rounded-full border border-[#252850]/15 bg-white/95 font-bold text-[#252850] shadow-sm ${
          companies.length <= 6 ? "px-5 py-2 text-[14px]" : "px-4 py-1.5 text-[12.5px]"
        }`}
      >
        {companies.map((comp, idx) => (
          <span key={comp.id} className="flex items-center gap-2">
            <span
              className="h-3 w-3 shrink-0 rounded-full shadow-sm"
              style={{ backgroundColor: getCompanyColor(comp.name, idx) }}
            />
            <span className="whitespace-nowrap">{comp.name}</span>
          </span>
        ))}
      </div>
    );

    const sharePages = splitSharePages(activeShareData, 8);
    sharePages.forEach((pageItems, pageIndex) => {
      result.push({
        key: `company-shares-${pageIndex}`,
        render: (page) => (
          <Slide
            title="سهم شرکت‌ها در احجام عملیات"
            subtitle={
              sharePages.length > 1
                ? `بخش ${toFa(pageIndex + 1)} از ${toFa(sharePages.length)}`
                : "توزیع درصدی عملکرد هر شرکت نسبت به کل هلدینگ"
            }
            headerRight={companyShareLegend}
            page={page}
            period={period}
          >
            <CompanyShareGrid items={pageItems} />
          </Slide>
        ),
      });
    });

    // 2. Company Scorecard Table
    const COMPANY_ROWS_PER_SLIDE = 10;
    const companyPages = chunks(companies, COMPANY_ROWS_PER_SLIDE);
    if (!companyPages.length) companyPages.push([]);
    companyPages.forEach((groupSet, pageIndex) => {
      result.push({
        key: `companies-${pageIndex}`,
        render: (page) => (
          <Slide
            title="کارنامه شرکت‌ها"
            subtitle={companyPages.length > 1 ? `بخش ${toFa(pageIndex + 1)} از ${toFa(companyPages.length)}` : period}
            titleAside={companyScorecardBadge}
            headerRight={tableLegend}
            page={page}
            period={period}
          >
            <ScorecardTable
              entityType="company"
              groups={groupSet}
              metrics={tableMetrics}
              holdingMap={holdingMap}
              plannedHoldingMap={holdingPlannedMap}
              plannedGroupMap={plannedCompanyGroupMap}
              showTotal={pageIndex === companyPages.length - 1}
            />
          </Slide>
        ),
      });
    });

    // 3. Company EVM Profiles: One page per company
    const evmByCompany = new Map((evm?.actual.companies ?? []).map((c) => [c.company_id, c]));
    const profileCompanies = [
      ...companies.map((c) => ({ id: c.id, name: c.name, rows: c.rows })),
      ...(evm?.actual.companies ?? [])
        .filter((c) => !companies.some((x) => x.id === c.company_id))
        .map((c) => ({
          id: c.company_id,
          name: getCanonicalCompanyName(c.company, settingsCompanies),
          rows: new Map<string, ResultRow>(),
        })),
    ];
    profileCompanies.forEach((comp) => {
      result.push({
        key: `company-profile-${comp.id}`,
        render: (page) => (
          <Slide
            title={comp.name}
            subtitle={`کارنامه شرکت · ${period}`}
            titleAside={companyScorecardBadge}
            headerRight={<CompanyMark name={comp.name} size={54} />}
            page={page}
            period={period}
          >
            <CompanyProfileBody
              evm={evmByCompany.get(comp.id) ?? null}
            />
          </Slide>
        ),
      });
    });

    // 4. Construction Project Narratives: after company profile pages
    const narrativeCompanies = companies
      .map((comp) => {
        const narrative =
          report.narratives?.[comp.id] ||
          report.narratives?.[comp.name] ||
          (comp.rawName ? report.narratives?.[comp.rawName] : undefined);
        const items = getCompanyNarrativeItems(narrative);
        return { comp, items };
      })
      .filter(({ items }) => items.length > 0);

    if (narrativeCompanies.length > 0) {
      result.push({
        key: "narratives",
        render: (page) => (
          <Slide
            title="گزارش عملکرد پروژه‌های عمرانی"
            subtitle="مرور وضعیت و اقدامات شرکت‌ها"
            page={page}
            period={period}
          >
            <NarrativeSlideView companies={narrativeCompanies} />
          </Slide>
        ),
      });
    }

    // 5. Projects Scorecard Table
    const PROJECT_ROWS_PER_SLIDE = 8;
    const projectPages = balancedChunks(projects, PROJECT_ROWS_PER_SLIDE);
    if (!projectPages.length) projectPages.push([]);
    projectPages.forEach((groupSet, pageIndex) => {
      result.push({
        key: `projects-${pageIndex}`,
        render: (page) => (
          <Slide
            title="کارنامه پروژه‌ها"
            subtitle={projectPages.length > 1 ? `بخش ${toFa(pageIndex + 1)} از ${toFa(projectPages.length)}` : period}
            headerRight={tableLegend}
            page={page}
            period={period}
          >
            <ScorecardTable
              entityType="project"
              groups={groupSet}
              metrics={tableMetrics}
              holdingMap={holdingMap}
              plannedHoldingMap={holdingPlannedMap}
              plannedGroupMap={plannedProjectGroupMap}
              showTotal={pageIndex === projectPages.length - 1}
            />
          </Slide>
        ),
      });
    });

    result.push({
      key: "closing",
      render: () => (
        <section className="presentation-slide-print">
          <div
            className="slide-canvas flex flex-col items-center justify-center bg-[#252850] text-center text-white"
            style={{ backgroundColor: NAVY, color: "#ffffff" }}
            data-slide-bg={NAVY}
          >
            <div className="absolute inset-y-0 start-0 w-4 bg-[#fed836]" />
            <div className="flex items-center justify-center gap-6 rounded-[32px] bg-white px-8 py-6 shadow-2xl">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src="/volume-reports/jihad_nasr_kerman.png"
                alt="لوگوی جهاد نصر کرمان"
                loading="eager"
                decoding="sync"
                width={160}
                height={140}
                className="h-[140px] w-[160px] object-contain"
              />
              <div className="h-24 w-px bg-slate-200" />
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src="/volume-reports/logo_mehvar.png"
                alt="لوگوی شرکت محور گستر نصر"
                loading="eager"
                decoding="sync"
                width={160}
                height={140}
                className="h-[140px] w-[160px] object-contain"
              />
            </div>
            <h2 className="mt-10 text-[52px] font-black">گزارش عملکرد هلدینگ عمرانی</h2>
            <div className="mt-6 h-1.5 w-28 rounded-full bg-[#fed836]" />
            <p className="mt-6 text-[22px] text-white/70">{period} · {formatJalaliDate(report.period_end)}</p>
          </div>
        </section>
      ),
    });
    return result;
  }, [
    catalog,
    companyPlannedRows,
    companyRows,
    evm,
    comparisonMode,
    holding,
    holdingPlanned,
    previousActuals,
    report,
    settingsCompanies,
    sitePlannedRows,
    siteRows,
    weekSubtitle,
  ]);

  async function exportPdf() {
    if (!report || exporting) return;
    setExportError(null);
    setExporting({ done: 0, total: slides.length });
    try {
      await downloadPdf(report.title.replace(/[\\/:*?"<>|]+/g, " ").trim() || "volume-report", (done, total) => setExporting({ done, total }));
    } catch (reason) {
      setExportError(reason instanceof Error ? reason.message : "ساخت PDF ناموفق بود.");
    } finally {
      setExporting(null);
    }
  }

  if (error) return <div className="p-6"><ErrorBox error={error} onRetry={() => void load()} /></div>;
  if (!report || !holding) return <LoadingBlock />;

  if (!READY_STATUSES.has(report.status)) {
    return (
      <div className="mx-auto max-w-2xl p-8 text-center">
        <p className="text-lg font-semibold text-slate-800">ارائه هنوز آماده نیست</p>
        <p className="mt-2 text-sm text-slate-500">ابتدا پردازش گزارش را کامل کنید.</p>
        <Link href={`/volume-reports/${reportId}`} className="mt-5 inline-flex rounded-xl bg-[#252850] px-4 py-2 text-sm text-white">بازگشت به گزارش</Link>
      </div>
    );
  }

  return (
    <div className="presentation-page min-h-full bg-[#edf0f3] p-3 md:p-6" dir="rtl" lang="fa">
      <div className="no-print mx-auto mb-4 flex max-w-[1600px] flex-col gap-3 rounded-2xl bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <Link href={`/volume-reports/${reportId}`} className="text-xs text-slate-500 hover:text-[#252850]">بازگشت به گزارش</Link>
            <h1 className="mt-1 text-base font-bold text-[#252850]">گزارش عملکرد هلدینگ عمرانی — {weekSubtitle}</h1>
            <p className="mt-1 text-[11px] text-slate-500">{toFa(slides.length)} اسلاید</p>
          </div>
          <div className="flex items-center gap-3">
            {exportError && <span className="text-xs text-red-600">{exportError}</span>}
            <button type="button" disabled={Boolean(exporting)} onClick={() => void exportPdf()} className="rounded-xl bg-[#252850] px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-[#1e2246] disabled:opacity-60">
              {exporting ? `در حال ساخت PDF… ${toFa(exporting.done)} از ${toFa(exporting.total)}` : "دانلود PDF"}
            </button>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
          <span className="me-1 text-[11px] font-semibold text-slate-500">نمای مقایسه شرکت‌ها:</span>
          {COMPANY_COMPARISON_MODES.map((mode) => (
            <button
              key={mode}
              type="button"
              onClick={() => setComparisonMode(mode)}
              aria-pressed={comparisonMode === mode}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                comparisonMode === mode
                  ? "bg-[#252850] text-white"
                  : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
              }`}
            >
              {COMPANY_COMPARISON_MODE_LABEL[mode]}
            </button>
          ))}
          <span className="text-[10px] text-slate-400">نمای انتخاب‌شده در خروجی PDF نیز ثبت می‌شود.</span>
        </div>
      </div>
      <div ref={pageRef} className="print-only-container mx-auto flex max-w-[1600px] flex-col gap-5" style={{ ["--slide-scale" as string]: scale }}>
        {slides.map((slide, index) => <SlideItem key={slide.key} slide={slide} page={toFa(index + 1)} />)}
      </div>
    </div>
  );
}

function SlideItem({ slide, page }: { slide: SlideSpec; page: string }) {
  return <>{slide.render(page)}</>;
}
