"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Card } from "@/features/volume-reports/components/common";
import { useWorkspaceProjects } from "@/features/volume-reports/hooks/useWorkspaceProjects";
import { volumeReportApi } from "@/features/volume-reports/api/volumeReportApi";
import { runSoon } from "@/features/volume-reports/lib/defer";
import { toFa } from "@/features/volume-reports/lib/jalali";
import { analyticsSuiteApi } from "../api/analyticsSuiteApi";
import { getSuiteModule, SUITE_BASE_HREF } from "../lib/modules";
import type { SuiteModuleKey, SuiteModuleMeta, SuiteOverviewResponse } from "../types";

const PROCESSED = new Set(["published", "ready", "needs_review", "awaiting_user"]);

/** Pure renderable blueprint view for a planned Analytics Suite page (tested directly in contract tests). */
export function PhasePlaceholderCard({
  moduleMeta,
  overview,
}: {
  moduleMeta: SuiteModuleMeta;
  overview?: SuiteOverviewResponse | null;
}) {
  return (
    <div className="space-y-4">
      <Card
        title={moduleMeta.title}
        actions={
          <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-medium text-amber-900">
            برنامه‌ریزی‌شده · فاز {toFa(moduleMeta.phase)}
          </span>
        }
      >
        <p className="text-sm text-slate-600">{moduleMeta.subtitle}</p>
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4">
            <h3 className="text-xs font-semibold text-slate-800">روش‌های آماری و تحلیلی این صفحه</h3>
            <ul className="mt-2 space-y-1.5 text-xs text-slate-600">
              {moduleMeta.methods.map((item, i) => (
                <li key={i} className="flex items-start gap-2">
                  <span className="mt-1 inline-block h-1.5 w-1.5 shrink-0 rounded-full bg-teal-600" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4">
            <h3 className="text-xs font-semibold text-slate-800">خروجی‌ها و نمودارهای تخصصی</h3>
            <ul className="mt-2 space-y-1.5 text-xs text-slate-600">
              {moduleMeta.deliverables.map((item, i) => (
                <li key={i} className="flex items-start gap-2">
                  <span className="mt-1 inline-block h-1.5 w-1.5 shrink-0 rounded-full bg-[#252850]" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </Card>

      {overview && (
        <Card title="موجودی فعلی داده‌ی ذخیره‌شده برای این ماژول">
          <p className="mb-3 text-xs text-slate-500">
            آخرین گزارش پردازش‌شده:{" "}
            <strong>{overview.selected_report ? overview.selected_report.period_label : "هنوز ثبت نشده"}</strong>
            {" · "}
            {toFa(overview.coverage.reports_processed)} هفته‌ی پردازش‌شده در تاریخچه
          </p>
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 md:grid-cols-6">
            {[
              ["فایل‌های گزارش", overview.coverage.files],
              ["ردیف‌های EVM", overview.coverage.evm_rows],
              ["ردیف‌های حجم", overview.coverage.volume_lines],
              ["ردیف‌های هزینه", overview.coverage.expense_rows],
              ["قیمت‌های واحد", overview.coverage.line_prices],
              ["شیت‌های خام آرشیوی", overview.coverage.raw_sheets],
            ].map(([label, count]) => (
              <div key={String(label)} className="rounded-xl border border-slate-100 bg-white px-3 py-2.5 text-center">
                <p className="text-[11px] text-slate-500">{label}</p>
                <p className="mt-1 text-lg font-semibold text-slate-900">{toFa(Number(count))}</p>
              </div>
            ))}
          </div>
        </Card>
      )}

      <div className="flex items-center justify-between rounded-xl border border-sky-100 bg-sky-50/80 px-4 py-3 text-xs text-sky-900">
        <span>
          مشخصات کامل ریاضی، مدل داده و نقشه‌ی اجرای این صفحه در پوشه‌ی <code dir="ltr">Analytics-Suite/phases/</code> ثبت شده است.
        </span>
        <Link href={SUITE_BASE_HREF} className="font-medium text-teal-800 hover:underline">
          بازگشت به نمای کلی
        </Link>
      </div>
    </div>
  );
}

export function PhasePlaceholderScreen({ moduleKey }: { moduleKey: SuiteModuleKey }) {
  const moduleMeta = getSuiteModule(moduleKey);
  const { projects } = useWorkspaceProjects();
  const [overview, setOverview] = useState<SuiteOverviewResponse | null>(null);

  useEffect(() => {
    if (!projects.length) return;
    let live = true;
    const cancel = runSoon(() => {
      void (async () => {
        const checks = await Promise.all(
          projects.map(async (p) => {
            try {
              const reports = await volumeReportApi.list(p.id);
              return reports.some((r) => PROCESSED.has(r.status)) ? p.id : null;
            } catch {
              return null;
            }
          }),
        );
        if (!live) return;
        const target = checks.find((id): id is string => id !== null) ?? projects[0]!.id;
        try {
          const data = await analyticsSuiteApi.overview(target);
          if (live) setOverview(data);
        } catch {
          // Overview coverage card is optional enhancement on planned pages.
        }
      })();
    });
    return () => { live = false; cancel(); };
  }, [projects]);

  return <PhasePlaceholderCard moduleMeta={moduleMeta} overview={overview} />;
}
