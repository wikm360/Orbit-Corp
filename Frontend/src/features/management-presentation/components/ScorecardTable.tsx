import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { unitLabel } from "@/features/volume-reports/lib/format";
import { runSoon } from "@/features/volume-reports/lib/defer";
import type { CatalogItem, ResultRow } from "@/features/volume-reports/types";
import { estimateScorecardTypography, formatPresentationQuantity, type ScorecardTypography } from "../lib/presentation";
import type { ScorecardRow } from "../lib/presentationGroups";
import { CompanyMark } from "./HoldingRadialOverview";
import { fitTextMaxPx } from "./SummarySlideViews";

export function ScorecardTable({
  entityType,
  groups,
  metrics,
  holdingMap,
  plannedHoldingMap,
  plannedGroupMap,
  showTotal,
}: {
  entityType: "company" | "project";
  groups: ScorecardRow[];
  metrics: CatalogItem[];
  holdingMap: Map<string, ResultRow>;
  plannedHoldingMap?: Map<string, ResultRow>;
  plannedGroupMap?: Map<string, Map<string, ResultRow>>;
  showTotal: boolean;
}) {
  const isCompany = entityType === "company";
  const metricTitles = useMemo(
    () => metrics.map((item) => (item.key === "asphalt_total" ? "آسفالت" : item.title_fa)),
    [metrics],
  );
  const metricUnits = useMemo(() => metrics.map((item) => unitLabel(item.output_unit)), [metrics]);
  const entityNames = useMemo(() => groups.map((g) => g.name), [groups]);
  const hasSubtitles = useMemo(() => !isCompany && groups.some((g) => Boolean(g.companyName)), [groups, isCompany]);

  const itemDecimals = useCallback(
    (val: string | null | undefined, item: CatalogItem) =>
      val && Number.parseFloat(val) > 0 && Number.parseFloat(val) < 10 && item.output_unit === "t" ? 2 : 0,
    [],
  );

  const { hasPlanned, formattedValues, formattedPlanned, maxVal, maxPlan } = useMemo(() => {
    const vals: string[] = [];
    const plans: string[] = [];
    for (const group of groups) {
      const planGroup = plannedGroupMap?.get(group.id);
      for (const item of metrics) {
        const row = group.rows.get(item.key);
        if (row) vals.push(formatPresentationQuantity(row.qty, itemDecimals(row.qty, item)));
        const planRow = planGroup?.get(item.key);
        if (planRow && Number.parseFloat(planRow.qty || "0") > 0) {
          plans.push(`برنامه: ${formatPresentationQuantity(planRow.qty, itemDecimals(planRow.qty, item))}`);
        }
      }
    }
    if (showTotal) {
      for (const item of metrics) {
        const row = holdingMap.get(item.key);
        if (row) vals.push(formatPresentationQuantity(row.qty, itemDecimals(row.qty, item)));
        const planRow = plannedHoldingMap?.get(item.key);
        if (planRow && Number.parseFloat(planRow.qty || "0") > 0) {
          plans.push(`برنامه: ${formatPresentationQuantity(planRow.qty, itemDecimals(planRow.qty, item))}`);
        }
      }
    }
    const maxV = vals.reduce((a, b) => (b.length > a.length ? b : a), "۱۰٬۰۰۰");
    const maxP = plans.reduce((a, b) => (b.length > a.length ? b : a), "");
    return {
      hasPlanned: plans.length > 0,
      formattedValues: vals,
      formattedPlanned: plans,
      maxVal: maxV,
      maxPlan: maxP || undefined,
    };
  }, [groups, holdingMap, itemDecimals, metrics, plannedGroupMap, plannedHoldingMap, showTotal]);

  const fallback = useMemo(
    () =>
      estimateScorecardTypography({
        metricTitles,
        metricUnits,
        entityNames,
        entityType,
        rowCount: groups.length,
        showTotal,
        hasSubtitles,
        hasPlanned,
        maxFormattedValue: maxVal,
        maxPlannedText: maxPlan,
      }),
    [entityNames, entityType, groups.length, hasPlanned, hasSubtitles, maxPlan, maxVal, metricTitles, metricUnits, showTotal],
  );

  const measurementKey = useMemo(
    () =>
      [
        entityType,
        String(showTotal),
        metricTitles.join(","),
        entityNames.join(","),
        formattedValues.join(","),
        formattedPlanned.join(","),
      ].join("|"),
    [entityNames, entityType, formattedPlanned, formattedValues, metricTitles, showTotal],
  );

  const [measured, setMeasured] = useState<{ key: string; typography: ScorecardTypography } | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const probeRef = useRef<HTMLSpanElement | null>(null);

  useEffect(() => {
    let cancelled = false;
    const measure = () => {
      if (cancelled) return;
      const container = containerRef.current;
      const probe = probeRef.current;
      if (!container || !probe || container.clientWidth === 0 || container.clientHeight === 0) return;

      const canvasW = container.clientWidth;
      const canvasH = container.clientHeight;
      const est = estimateScorecardTypography({
        metricTitles,
        metricUnits,
        entityNames,
        entityType,
        rowCount: groups.length,
        showTotal,
        hasSubtitles,
        hasPlanned,
        maxFormattedValue: maxVal,
        maxPlannedText: maxPlan,
        canvasW,
        canvasH,
      });

      const metricColW = (canvasW - 2 - est.entityColW) / Math.max(metrics.length, 1);
      const innerMetricW = Math.max(metricColW - 8, 48);

      probe.style.fontWeight = "500";
      probe.style.fontVariantNumeric = "normal";
      let headerUnitPx = Math.min(15, Math.max(11, Math.round(est.headerHeightPx * 0.16)));
      for (const unit of metricUnits) {
        if (!unit) continue;
        headerUnitPx = Math.min(headerUnitPx, fitTextMaxPx(probe, unit, 10, headerUnitPx, innerMetricW));
      }

      probe.style.fontWeight = "700";
      const headerTitleCapH = Math.floor((est.headerHeightPx - headerUnitPx * 1.25 - 14) / (2 * 1.2));
      let headerTitlePx = Math.max(12, Math.min(21, headerTitleCapH));
      for (const title of metricTitles) {
        for (const word of title.split(/\s+/).filter(Boolean)) {
          headerTitlePx = Math.min(headerTitlePx, fitTextMaxPx(probe, word, 11, headerTitlePx, innerMetricW));
        }
        headerTitlePx = Math.min(headerTitlePx, fitTextMaxPx(probe, title, 11, headerTitlePx, innerMetricW * 1.85));
      }

      probe.style.fontWeight = "600";
      probe.style.fontVariantNumeric = "tabular-nums";
      let planTextPx = hasPlanned ? Math.max(10, Math.min(14, Math.floor(est.rowHeightPx * 0.2))) : 11;
      for (const plan of formattedPlanned) {
        planTextPx = Math.min(planTextPx, fitTextMaxPx(probe, plan, 10, planTextPx, innerMetricW));
      }

      probe.style.fontWeight = "800";
      const vertCellBudget = est.rowHeightPx - (hasPlanned ? Math.ceil(planTextPx * 1.35) + 10 : 10);
      let cellValuePx = Math.max(13, Math.min(34, Math.floor(vertCellBudget * 0.68)));
      for (const val of formattedValues) {
        if (!val || val === "—") continue;
        cellValuePx = Math.min(cellValuePx, fitTextMaxPx(probe, val, 13, cellValuePx, innerMetricW));
      }

      probe.style.fontWeight = "900";
      let totalValuePx = Math.max(cellValuePx, Math.min(cellValuePx + 1, Math.floor(vertCellBudget * 0.7)));
      for (const val of formattedValues) {
        if (!val || val === "—") continue;
        totalValuePx = Math.min(totalValuePx, fitTextMaxPx(probe, val, 13, totalValuePx, innerMetricW));
      }

      probe.style.fontWeight = "700";
      probe.style.fontVariantNumeric = "normal";
      const innerEntityW = Math.max(est.entityColW - (isCompany ? est.logoSizePx + 30 : 24), 90);
      const entityVertBudget = est.rowHeightPx - (hasSubtitles ? Math.ceil(est.entitySubPx * 1.3) + 10 : 12);
      let entityNamePx = Math.max(14, Math.min(23, Math.floor(entityVertBudget * 0.55)));
      for (const name of entityNames) {
        entityNamePx = Math.min(entityNamePx, fitTextMaxPx(probe, name, 13, entityNamePx, innerEntityW * 1.85));
      }

      const headerEntityPx = Math.max(15, Math.min(22, headerTitlePx + 3));
      const totalLabelPx = Math.max(15, Math.min(23, entityNamePx + 1));

      setMeasured({
        key: measurementKey,
        typography: {
          ...est,
          headerTitlePx,
          headerUnitPx,
          headerEntityPx,
          entityNamePx,
          cellValuePx,
          totalValuePx,
          totalLabelPx,
          planTextPx,
        },
      });
    };

    const cancelSoon = runSoon(measure);
    void document.fonts?.ready.then(measure);

    return () => {
      cancelled = true;
      cancelSoon();
    };
  }, [
    entityNames,
    entityType,
    formattedPlanned,
    formattedValues,
    groups.length,
    hasPlanned,
    hasSubtitles,
    isCompany,
    maxPlan,
    maxVal,
    measurementKey,
    metricTitles,
    metricUnits,
    metrics.length,
    showTotal,
  ]);

  const typo = measured?.key === measurementKey ? measured.typography : fallback;

  return (
    <div ref={containerRef} className="relative flex min-h-0 flex-1 flex-col">
      <span
        ref={probeRef}
        aria-hidden="true"
        className="pointer-events-none invisible absolute -top-[9999px] left-0 whitespace-nowrap"
      />
      <div
        className="overflow-hidden rounded-2xl border border-[#252850]/15 bg-white shadow-sm"
        style={{ height: `${typo.tableHeightPx}px` }}
      >
        <table className="h-full w-full table-fixed border-collapse" style={{ height: `${typo.tableHeightPx}px` }}>
          <thead className="bg-[#252850] text-white" style={{ height: `${typo.headerHeightPx}px` }}>
            <tr>
              <th
                className="text-start font-extrabold"
                style={{ width: `${typo.entityColW}px`, paddingInline: "12px", fontSize: `${typo.headerEntityPx}px` }}
              >
                {isCompany ? "شرکت" : "پروژه"}
              </th>
              {metrics.map((item, idx) => (
                <th
                  key={item.key}
                  className="border-s border-white/10 px-1 py-1.5 text-center font-bold leading-tight"
                >
                  <div className="line-clamp-2" style={{ fontSize: `${typo.headerTitlePx}px`, lineHeight: 1.2 }}>
                    {metricTitles[idx]}
                  </div>
                  <span
                    className="mt-0.5 block font-medium leading-tight text-white/75"
                    style={{ fontSize: `${typo.headerUnitPx}px` }}
                  >
                    {metricUnits[idx]}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {groups.map((group) => {
              const planGroup = plannedGroupMap?.get(group.id);
              return (
                <tr
                  key={group.id}
                  className="border-t border-slate-200/70 odd:bg-white even:bg-slate-50/75"
                  style={{ height: `${typo.rowHeightPx}px` }}
                >
                  <th
                    scope="row"
                    className="text-start align-middle font-bold text-[#252850]"
                    style={{ paddingInline: "12px" }}
                  >
                    {isCompany ? (
                      <span className="flex items-center gap-2.5">
                        <CompanyMark name={group.name} size={typo.logoSizePx} />
                        <span
                          className="line-clamp-3 font-bold leading-snug"
                          style={{ fontSize: `${typo.entityNamePx}px` }}
                        >
                          {group.name}
                        </span>
                      </span>
                    ) : (
                      <div className="flex min-w-0 flex-col">
                        <span
                          className="line-clamp-3 font-bold leading-snug text-[#252850]"
                          style={{ fontSize: `${typo.entityNamePx}px` }}
                        >
                          {group.name}
                        </span>
                        {group.companyName && (
                          <span
                            className="mt-0.5 truncate font-medium text-slate-400"
                            style={{ fontSize: `${typo.entitySubPx}px` }}
                          >
                            {group.companyName}
                          </span>
                        )}
                      </div>
                    )}
                  </th>
                  {metrics.map((item) => {
                    const row = group.rows.get(item.key);
                    const planRow = planGroup?.get(item.key);
                    const hasPlan = planRow && Number.parseFloat(planRow.qty || "0") > 0;
                    return (
                      <td key={item.key} className="border-s border-slate-100 px-1 py-1 text-center align-middle tabular-nums">
                        <div
                          className="whitespace-nowrap font-extrabold leading-none text-[#252850]"
                          style={{ fontSize: `${typo.cellValuePx}px` }}
                        >
                          {row ? formatPresentationQuantity(row.qty, itemDecimals(row.qty, item)) : <span className="font-normal text-slate-300">—</span>}
                        </div>
                        {hasPlan && (
                          <div
                            className="mt-1 whitespace-nowrap font-semibold leading-none text-slate-500"
                            style={{ fontSize: `${typo.planTextPx}px` }}
                          >
                            برنامه: {formatPresentationQuantity(planRow.qty, itemDecimals(planRow.qty, item))}
                          </div>
                        )}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
            {showTotal && (
              <tr
                className="border-t-2 border-[#252850] bg-[#fed836]/25"
                style={{ height: `${typo.rowHeightPx}px` }}
              >
                <th
                  scope="row"
                  className="text-start align-middle font-black text-[#252850]"
                  style={{ paddingInline: "12px", fontSize: `${typo.totalLabelPx}px` }}
                >
                  جمع هلدینگ
                </th>
                {metrics.map((item) => {
                  const row = holdingMap.get(item.key);
                  const planRow = plannedHoldingMap?.get(item.key);
                  const hasPlan = planRow && Number.parseFloat(planRow.qty || "0") > 0;
                  return (
                    <td
                      key={item.key}
                      className="border-s border-[#252850]/10 px-1 py-1 text-center align-middle tabular-nums"
                    >
                      <div
                        className="whitespace-nowrap font-black leading-none text-[#252850]"
                        style={{ fontSize: `${typo.totalValuePx}px` }}
                      >
                        {row ? formatPresentationQuantity(row.qty, itemDecimals(row.qty, item)) : <span className="font-normal text-slate-300">—</span>}
                      </div>
                      {hasPlan && (
                        <div
                          className="mt-1 whitespace-nowrap font-bold leading-none text-[#9b7a05]"
                          style={{ fontSize: `${typo.planTextPx}px` }}
                        >
                          برنامه: {formatPresentationQuantity(planRow.qty, itemDecimals(planRow.qty, item))}
                        </div>
                      )}
                    </td>
                  );
                })}
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
