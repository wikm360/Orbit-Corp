"use client";

// TEMPORARY dev-only probe (no auth, outside the (main) shell): renders the real BentoSummaryView
// at real slide dimensions inside the real CSS cascade so the summary-card layout can be measured.
// Delete this directory after debugging.

import { SummarySlideContent } from "@/features/management-presentation/components/SummarySlideViews";
import { Slide } from "@/features/management-presentation/components/PresentationSlide";
import type { CatalogItem, ResultRow } from "@/features/volume-reports/types";

const ITEMS: CatalogItem[] = [
  ["khak_bardari", "خاکبرداری", "m3", "75078", "84882"],
  ["khak_rizi", "خاکریزی", "m3", "65791", "70400"],
  ["zirassas", "زیراساس", "m3", "4704", "9302"],
  ["asphalt_total", "آسفالت", "t", "2409", "3920"],
  ["asas", "اساس", "m3", "3066", "3550"],
  ["beton", "بتن", "t", "797", "1577"],
  ["armatur", "آرماتور بندی", "t", "2", "37"],
  ["ghab", "قاب بندی", "m2", "677", "1030"],
  ["primkot", "پریمکت و تککت", "kg", "52818", "16878"],
  ["parking", "پارکینگ ماده معدنی و باطله", "m3", "135180", "138139"],
  ["lakegozari", "لکه‌گزاری", "m2", "99", "1015"],
].map(([key, title_fa, output_unit, qty, plan]) => ({
  key: key as string,
  title_fa: title_fa as string,
  description_fa: "",
  dimension: "",
  output_unit: output_unit as string,
  decimals: 0,
  is_rollup: false,
  rollup_of: [],
  mining_only: false,
  __qty: qty,
  __plan: plan,
})) as unknown as CatalogItem[];

function mockRow(qty: string, key: string): ResultRow {
  return {
    scope: "holding",
    company_id: null,
    company: null,
    site_id: null,
    site: null,
    item_key: key,
    item: key,
    decimals: 0,
    sort: 0,
    qty,
    unit: "",
    n_lines: 0,
    has_unconfirmed: false,
  };
}

const holdingMap = new Map(
  ITEMS.map((item) => [item.key, mockRow(String((item as unknown as { __qty: string }).__qty), item.key)]),
);
const plannedHoldingMap = new Map(
  ITEMS.map((item) => [item.key, mockRow(String((item as unknown as { __plan: string }).__plan), item.key)]),
);

export default function DevSummaryProbePage() {
  return (
    <div className="orbit-canvas relative">
      <div className="presentation-page min-h-full bg-[#edf0f3] p-3" dir="rtl" lang="fa">
        <div
          className="print-only-container mx-auto flex max-w-[1600px] flex-col gap-5"
          style={{ ["--slide-scale" as string]: 1 }}
        >
          <Slide title="خلاصه عملکرد هلدینگ" subtitle="هفته اول آذر ۱۴۰۵" page="۲" period="هفته اول آذر ۱۴۰۵">
            <SummarySlideContent items={ITEMS} holdingMap={holdingMap} plannedHoldingMap={plannedHoldingMap} />
          </Slide>
          <div className="rounded-xl bg-white p-3 text-xs leading-6 text-slate-700" dir="ltr">
            dev probe — delete src/app/dev-summary-probe after use
          </div>
        </div>
      </div>
    </div>
  );
}
