"use client";

/** ورود و پوشش داده: چه فایل‌هایی رسیده، هرکدام چقدر خوانده شده و چه چیزی آدم لازم دارد. */

import { App, Tabs } from "antd";
import type { ColumnsType } from "antd/es/table";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { DataTable } from "@/shared/components/DataTable";
import { EmptyState } from "@/shared/components/EmptyState";
import { PageCard } from "@/shared/components/PageCard";
import { PageHeader } from "@/shared/components/PageHeader";
import { StatTile } from "@/shared/components/StatTile";
import { Button } from "@/shared/components/ui/Button";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";

import { formatInt } from "../../volume-reports/lib/format";
import { formatWeekLabel } from "../../volume-reports/lib/jalali";
import { dataLabApi } from "../api/dataLabApi";
import { CoverageMatrix, NO_COMPANY, NO_WEEK } from "../components/CoverageMatrix";
import { CoverageBar, ErrorNote, LabGate, Pill } from "../components/LabFrame";
import { UploadDialog } from "../components/UploadDialog";
import { useLoad } from "../hooks/useLoad";
import { BLOCK_STATUS, CHECK_STATUS, coverageRatio, FILE_STATUS, formatPercent, formatPeriod, percent, SHEET_KIND } from "../lib/labels";
import type { Coverage, CoverageProblem, LabFile } from "../types";

const isBusy = (files: LabFile[]) => files.some((file) => file.status === "queued" || file.status === "processing");

export function LabOverviewScreen() {
  return <LabGate>{(status) => <Overview canAnalyze={status.can_analyze} />}</LabGate>;
}

function Overview({ canAnalyze }: { canAnalyze: boolean }) {
  const router = useRouter();
  const params = useSearchParams();
  const { message } = App.useApp();
  const tab = params.get("tab") ?? "coverage";
  const week = params.get("week");
  const company = params.get("company");
  const [search, setSearch] = useState("");
  const [uploading, setUploading] = useState(false);
  const [importing, setImporting] = useState(false);

  const files = useLoad(() => dataLabApi.files(), "files", (data) => isBusy(data.items));
  // The summary changes exactly when a file leaves the queue.
  const settled = files.data ? files.data.items.filter((file) => file.status === "ready" || file.status === "failed").length : -1;
  const coverage = useLoad<Coverage>(() => dataLabApi.coverage(), `coverage:${settled}`);
  const companies = useLoad(() => dataLabApi.companies(), "companies");

  const go = (next: Record<string, string | null>) => {
    const query = new URLSearchParams(params.toString());
    for (const [key, value] of Object.entries(next)) {
      if (value === null) query.delete(key);
      else query.set(key, value);
    }
    router.replace(`/data-lab?${query.toString()}`, { scroll: false });
  };
  const refresh = () => {
    files.reload();
    coverage.reload();
    companies.reload();
  };

  async function importReports() {
    setImporting(true);
    try {
      const result = await dataLabApi.importVolumeReports();
      message.success(`${formatInt(result.queued)} فایل به صف رفت؛ ${formatInt(result.existing)} از قبل بود${result.skipped ? `؛ ${formatInt(result.skipped)} رد شد` : ""}.`);
      refresh();
    } catch (error) {
      message.error(friendlyErrorMessage(error, "وارد کردن ناموفق بود."));
    } finally {
      setImporting(false);
    }
  }

  const items = files.data?.items ?? [];
  const periods = coverage.data?.periods ?? [];
  const problems = coverage.data?.problems ?? [];
  const totals = periods.reduce(
    (sum, period) => ({
      sheets: sum.sheets + period.sheets, cells: sum.cells + period.cells, extracted: sum.extracted + period.extracted,
      ignored: sum.ignored + period.ignored, reconciled: sum.reconciled + period.reconciled,
      checked: sum.checked + period.reconciled + period.explained + period.mismatch + period.no_total,
    }),
    { sheets: 0, cells: 0, extracted: 0, ignored: 0, reconciled: 0, checked: 0 },
  );
  const pending = items.filter((file) => file.status === "queued" || file.status === "processing").length;
  const failed = items.filter((file) => file.status === "failed").length;

  const visibleFiles = items.filter(
    (file) =>
      (!week || (file.week ?? NO_WEEK) === week) &&
      (!company || (file.company ?? NO_COMPANY) === company) &&
      (!search.trim() || file.filename.includes(search.trim())),
  );

  const fileColumns: ColumnsType<LabFile> = [
    { title: "فایل", render: (_, file) => <Link className="lab-link" href={`/data-lab/files/${file.id}`}><bdi>{file.filename}</bdi></Link> },
    { title: "شرکت", width: 150, render: (_, file) => file.company ?? <span className="lab-muted">{NO_COMPANY}</span> },
    { title: "دوره", width: 190, render: (_, file) => formatPeriod(file.period_start, file.period_end) },
    { title: "وضعیت", width: 120, render: (_, file) => <span title={file.error ?? undefined}><Pill value={FILE_STATUS[file.status]} /></span> },
    { title: "شیت", width: 60, render: (_, file) => (file.stats.sheets === undefined ? "—" : formatInt(file.stats.sheets)) },
    { title: "پوشش", width: 140, render: (_, file) => <CoverageBar value={coverageRatio(file.stats.cells ?? {})} /> },
    { title: "منبع", width: 100, render: (_, file) => (file.source === "upload" ? "بارگذاری" : "گزارش حجم") },
  ];

  const problemColumns: ColumnsType<CoverageProblem> = [
    { title: "شیت", render: (_, row) => <Link className="lab-link" href={`/data-lab/sheets/${row.sheet_id}`}><bdi>{row.sheet}</bdi></Link> },
    { title: "فایل", render: (_, row) => <Link className="lab-link" href={`/data-lab/files/${row.file_id}`}><bdi>{row.filename}</bdi></Link> },
    { title: "شرکت / پروژه", width: 180, render: (_, row) => [row.company, row.project].filter(Boolean).join(" — ") || "—" },
    { title: "هفته", width: 150, render: (_, row) => (row.period_start ? formatWeekLabel(row.period_start) : "—") },
    { title: "نوع", width: 100, render: (_, row) => SHEET_KIND[row.kind] ?? row.kind },
    { title: "مسئله", width: 130, render: (_, row) => <Pill value={row.check && row.status === "extracted" ? CHECK_STATUS[row.check] : BLOCK_STATUS[row.status]} /> },
    { title: "دلیل", render: (_, row) => <bdi>{row.reason ?? "—"}</bdi> },
  ];

  return (
    <div className="lab-page">
      <PageHeader
        title="آزمایشگاه آنالیز داده"
        description="همه‌ی شیت‌های فایل‌های هفتگی، آنچه از هرکدام خوانده شد و آنچه هنوز نیاز به بررسی دارد."
        actions={canAnalyze ? (
          <>
            <Button variant="secondary" onClick={importReports} isLoading={importing}>وارد کردن از گزارشات حجم</Button>
            <Button onClick={() => setUploading(true)}>بارگذاری فایل</Button>
          </>
        ) : undefined}
      />

      {files.error && <ErrorNote message={files.error} onRetry={refresh} />}
      {coverage.error && <ErrorNote message={coverage.error} onRetry={refresh} />}

      <div className="lab-tiles">
        <StatTile label="فایل‌ها" value={files.data ? formatInt(files.data.total) : "…"}
          detail={[pending ? `${formatInt(pending)} در صف` : "", failed ? `${formatInt(failed)} ناموفق` : ""].filter(Boolean).join("، ") || undefined} />
        <StatTile label="شیت‌ها" value={coverage.data ? formatInt(totals.sheets) : "…"} />
        <StatTile label="پوشش خانه‌ها" value={coverage.data ? formatPercent(coverageRatio(totals)) : "…"} detail="خوانده‌شده یا آگاهانه کنارگذاشته‌شده" />
        <StatTile label="تطبیق جمع هزینه" value={coverage.data ? formatPercent(percent(totals.reconciled, totals.checked)) : "…"}
          detail={coverage.data ? `${formatInt(totals.reconciled)} از ${formatInt(totals.checked)} شیت` : undefined} />
      </div>

      {files.data && files.data.total === 0 ? (
        <EmptyState
          title="هنوز فایلی وارد آزمایشگاه نشده"
          description={canAnalyze ? "فایل‌های گزارشات حجم را وارد کنید یا فایل تازه بارگذاری کنید." : "تحلیلگر هنوز داده‌ای وارد نکرده است."}
        />
      ) : (
        <Tabs
          activeKey={tab}
          onChange={(key) => go({ tab: key })}
          items={[
            {
              key: "coverage",
              label: "پوشش هفتگی",
              children: (
                <PageCard title="شرکت × هفته" description="روی هر خانه بزنید تا فایل‌های همان هفته را ببینید.">
                  <CoverageMatrix periods={periods} onPick={(pickedWeek, pickedCompany) => go({ tab: "files", week: pickedWeek, company: pickedCompany })} />
                </PageCard>
              ),
            },
            {
              key: "files",
              label: "فایل‌ها",
              children: (
                <PageCard
                  title={`${formatInt(visibleFiles.length)} فایل`}
                  description={[week ? (week === NO_WEEK ? "بدون دوره" : formatWeekLabel(week)) : "", company ?? ""].filter(Boolean).join(" — ") || undefined}
                  actions={
                    <>
                      <input className="lab-search" placeholder="نام فایل" value={search} onChange={(event) => setSearch(event.target.value)} />
                      {(week || company) && <Button variant="ghost" size="sm" onClick={() => go({ week: null, company: null })}>حذف فیلتر</Button>}
                    </>
                  }
                >
                  <DataTable<LabFile> rowKey="id" columns={fileColumns} dataSource={visibleFiles} loading={!files.data}
                    scroll={{ x: 900 }} pagination={{ pageSize: 50, hideOnSinglePage: true, showSizeChanger: false }} />
                </PageCard>
              ),
            },
            {
              key: "problems",
              label: `نیازمند بررسی${problems.length ? ` (${formatInt(problems.length)})` : ""}`,
              children: (
                <PageCard title="شیت‌های ناخوانده یا ناسازگار" description="شیت ناشناخته، خطای خواندن، یا شیت هزینه‌ای که جمعش با جمع اعلامی نمی‌خواند.">
                  <DataTable<CoverageProblem> rowKey="sheet_id" columns={problemColumns} dataSource={problems} loading={!coverage.data}
                    scroll={{ x: 1000 }} pagination={{ pageSize: 50, hideOnSinglePage: true, showSizeChanger: false }} />
                </PageCard>
              ),
            },
          ]}
        />
      )}

      {uploading && (
        <UploadDialog companies={(companies.data ?? []).map((item) => item.name)} onClose={() => setUploading(false)} onDone={refresh} />
      )}
    </div>
  );
}
