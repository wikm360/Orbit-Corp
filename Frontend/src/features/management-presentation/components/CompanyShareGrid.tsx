import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { runSoon } from "@/features/volume-reports/lib/defer";
import { unitLabel } from "@/features/volume-reports/lib/format";
import type { CatalogItem } from "@/features/volume-reports/types";
import { computePieSlices, estimateShareCardGeometry, formatPresentationQuantity, type ShareCardGeometry } from "../lib/presentation";

export interface CompanyContribution {
  companyId: string;
  companyName: string;
  qty: number;
  pct: number;
  color: string;
}

export interface ItemShareData {
  item: CatalogItem;
  totalQty: number;
  totalQtyStr: string;
  contributions: CompanyContribution[];
}

function PieChart({
  contributions,
  size,
}: {
  contributions: CompanyContribution[];
  size: number;
}) {
  if (contributions.length === 0) {
    const emptyR = Math.max(40, size / 2 - 4);
    return (
      <div className="relative flex items-center justify-center" style={{ width: size, height: size }}>
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`}>
          <circle cx={size / 2} cy={size / 2} r={emptyR} fill="#f8fafc" stroke="#e2e8f0" strokeWidth={2} />
        </svg>
        <span className="pointer-events-none absolute text-center text-[13px] font-semibold text-slate-400">
          فاقد تفکیک شرکتی
        </span>
      </div>
    );
  }

  const slices = computePieSlices(contributions, size);
  const center = size / 2;
  const radius = size / 2 - 3;

  return (
    <div className="relative flex items-center justify-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="overflow-visible">
        {slices.map((s) =>
          s.isFullCircle ? (
            <circle key={s.companyId} cx={center} cy={center} r={radius} fill={s.color}>
              <title>{`${s.companyName}: ${s.labelText}`}</title>
            </circle>
          ) : (
            <path
              key={s.companyId}
              d={s.pathD}
              fill={s.color}
              stroke="#ffffff"
              strokeWidth={2.5}
              strokeLinejoin="round"
            >
              <title>{`${s.companyName}: ${s.labelText}`}</title>
            </path>
          ),
        )}
      </svg>

      {slices.map((s) =>
        s.isOutside ? (
          <span
            key={s.companyId}
            className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 whitespace-nowrap rounded-full border bg-white/95 px-1.5 py-0.5 font-black leading-none shadow-sm tabular-nums"
            style={{
              left: `${s.labelX}px`,
              top: `${s.labelY}px`,
              color: s.color,
              borderColor: `${s.color}40`,
              fontSize: `${s.labelFontPx}px`,
            }}
          >
            {s.labelText}
          </span>
        ) : (
          <span
            key={s.companyId}
            className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 whitespace-nowrap font-black leading-none text-white tabular-nums"
            style={{
              left: `${s.labelX}px`,
              top: `${s.labelY}px`,
              fontSize: `${s.labelFontPx}px`,
              textShadow: "0 1px 3px rgba(15, 23, 42, 0.45)",
            }}
          >
            {s.labelText}
          </span>
        ),
      )}
    </div>
  );
}

function ShareCard({
  data,
  geo,
  chartBoxRef,
}: {
  data: ItemShareData;
  geo: ShareCardGeometry;
  chartBoxRef?: (el: HTMLDivElement | null) => void;
}) {
  const { item, totalQtyStr, contributions } = data;
  const title = item.key === "asphalt_total" ? "آسفالت" : item.title_fa;
  const unit = unitLabel(item.output_unit);
  const formattedTotal = formatPresentationQuantity(totalQtyStr);

  return (
    <div
      className="flex min-h-0 flex-col overflow-hidden rounded-3xl border border-[#252850]/15 bg-white shadow-sm"
      style={{ paddingInline: "14px", paddingBlock: "10px" }}
    >
      <div className="flex shrink-0 items-center justify-between gap-2 border-b border-slate-100 pb-2">
        <div className="flex min-w-0 items-center gap-1.5">
          <span
            className="truncate font-black leading-tight text-[#252850]"
            style={{ fontSize: `${geo.titlePx}px` }}
          >
            {title}
          </span>
          {item.key === "asphalt_total" && (
            <span className="shrink-0 rounded-md border border-[#252850]/15 bg-[#252850]/[0.05] px-1.5 py-0.5 text-[10.5px] font-semibold text-[#252850]/80">
              بیندر + توپکا
            </span>
          )}
        </div>
        <div className="flex shrink-0 items-baseline gap-1 rounded-xl border border-[#252850]/12 bg-[#252850]/[0.05] px-2.5 py-0.5">
          <span
            className="font-black leading-none text-[#252850] tabular-nums"
            style={{ fontSize: `${geo.totalPx}px` }}
          >
            {formattedTotal}
          </span>
          <span
            className="font-bold leading-none text-[#252850]/75"
            style={{ fontSize: `${geo.unitPx}px` }}
          >
            {unit}
          </span>
        </div>
      </div>

      <div ref={chartBoxRef} className="flex min-h-0 min-w-0 flex-1 items-center justify-center pt-1">
        <PieChart contributions={contributions} size={geo.pieSizePx} />
      </div>
    </div>
  );
}

export function CompanyShareGrid({ items }: { items: ItemShareData[] }) {
  const fallback = useMemo(() => estimateShareCardGeometry(items.length), [items.length]);
  const measurementKey = useMemo(
    () => `${items.length}:${items.map((i) => i.item.key).join(",")}`,
    [items],
  );
  const [measured, setMeasured] = useState<{ key: string; geo: ShareCardGeometry } | null>(null);
  const chartBoxRef = useRef<HTMLDivElement | null>(null);

  const setFirstChartBoxRef = useCallback((el: HTMLDivElement | null) => {
    chartBoxRef.current = el;
  }, []);

  useEffect(() => {
    let cancelled = false;
    const measure = () => {
      if (cancelled) return;
      const box = chartBoxRef.current;
      if (!box || box.clientWidth === 0 || box.clientHeight === 0) return;
      const pieSizePx = Math.max(160, Math.min(460, Math.floor(Math.min(box.clientWidth, box.clientHeight) - 6)));
      setMeasured({
        key: measurementKey,
        geo: {
          ...fallback,
          pieSizePx,
        },
      });
    };

    const cancelSoon = runSoon(measure);
    void document.fonts?.ready.then(measure);

    return () => {
      cancelled = true;
      cancelSoon();
    };
  }, [fallback, measurementKey]);

  const geo = measured?.key === measurementKey ? measured.geo : fallback;

  return (
    <div
      className="grid min-h-0 flex-1 gap-4"
      style={{
        gridTemplateColumns: `repeat(${geo.cols}, minmax(0, 1fr))`,
        gridTemplateRows: `repeat(${geo.rows}, minmax(0, 1fr))`,
      }}
    >
      {items.map((data, index) => (
        <ShareCard
          key={data.item.key}
          data={data}
          geo={geo}
          chartBoxRef={index === 0 ? setFirstChartBoxRef : undefined}
        />
      ))}
    </div>
  );
}
