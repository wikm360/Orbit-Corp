import { CompanyMark } from "./HoldingRadialOverview";
import { toFa } from "@/features/volume-reports/lib/jalali";
import type { CompanyNarrative } from "@/features/volume-reports/types";
import { getCompanyColor } from "../lib/presentation";
import type { ScorecardRow } from "../lib/presentationGroups";

export function getCompanyNarrativeItems(narrative?: CompanyNarrative): string[] {
  if (!narrative) return [];
  if (Array.isArray(narrative.items) && narrative.items.length > 0) {
    const cleaned = narrative.items
      .map((item) => (typeof item === "string" ? item.trim() : ""))
      .filter(Boolean);
    if (cleaned.length > 0) return cleaned;
  }
  if (typeof narrative.raw_text === "string" && narrative.raw_text.trim()) {
    const blocks = narrative.raw_text.split(/\n\s*\n/).map((b) => b.trim()).filter(Boolean);
    if (blocks.length > 0) return blocks;
    return [narrative.raw_text.trim()];
  }
  return [];
}

export interface NarrativeCompanyData {
  comp: ScorecardRow;
  items: string[];
}

export function NarrativeSlideView({
  companies,
}: {
  companies: NarrativeCompanyData[];
}) {
  const isCompact = companies.length >= 3;

  return (
    <div
      className={`flex min-h-0 flex-1 flex-col overflow-y-auto rounded-2xl border border-[#252850]/15 bg-white shadow-sm ${
        isCompact ? "p-6" : "p-8"
      }`}
    >
      <div className="divide-y divide-slate-100">
        {companies.map(({ comp, items }, companyIdx) => {
          const accentColor = getCompanyColor(comp.name, companyIdx);

          return (
            <div
              key={comp.id}
              className={companyIdx === 0 ? (isCompact ? "pb-5" : "pb-6") : isCompact ? "py-5" : "py-6"}
            >
              {/* Company Header Row */}
              <div className="mb-4 flex items-center justify-between gap-4">
                <div className="flex items-center gap-3.5">
                  <div
                    className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl text-[13px] font-black text-white shadow-xs"
                    style={{ backgroundColor: accentColor }}
                  >
                    {toFa(String(companyIdx + 1).padStart(2, "0"))}
                  </div>
                  <CompanyMark name={comp.name} size={isCompact ? 30 : 36} />
                  <h3
                    className={`font-bold leading-tight text-[#252850] ${
                      isCompact ? "text-[18px]" : "text-[21px]"
                    }`}
                  >
                    {comp.name}
                  </h3>
                </div>
              </div>

              {/* Items List */}
              <div className="space-y-4 ps-11">
                {items.map((item, itemIdx) => {
                  const lines = item.split("\n").map((l) => l.trim()).filter(Boolean);
                  const mainTitle = lines[0] ?? "";
                  const subLines = lines.slice(1);

                  const gridCols =
                    subLines.length === 1
                      ? "grid-cols-1"
                      : subLines.length === 2
                      ? "grid-cols-1 md:grid-cols-2"
                      : "grid-cols-1 md:grid-cols-2 lg:grid-cols-3";

                  return (
                    <div key={itemIdx} className="space-y-2.5">
                      <div className="flex items-start gap-2.5 text-slate-800">
                        <span
                          className="mt-2 h-2.5 w-2.5 shrink-0 rounded-full"
                          style={{ backgroundColor: accentColor }}
                        />
                        <span
                          className={`leading-snug text-slate-800 ${
                            subLines.length > 0 ? "font-bold" : "font-semibold"
                          } ${isCompact ? "text-[15px]" : "text-[16px]"}`}
                        >
                          {mainTitle}
                        </span>
                      </div>

                      {subLines.length > 0 && (
                        <div className={`grid gap-2.5 ps-5 ${gridCols}`}>
                          {subLines.map((sub, sIdx) => (
                            <div
                              key={sIdx}
                              className="flex items-start gap-2.5 rounded-xl border border-slate-200/70 bg-slate-50/80 px-4 py-2.5 text-slate-700 shadow-2xs"
                            >
                              <span
                                className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full"
                                style={{ backgroundColor: accentColor }}
                              />
                              <span
                                className={`font-medium leading-relaxed ${
                                  isCompact ? "text-[13.5px]" : "text-[14.5px]"
                                }`}
                              >
                                {sub}
                              </span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
