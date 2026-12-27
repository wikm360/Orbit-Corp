"use client";

import { formatInt } from "../../volume-reports/lib/format";
import { formatWeekLabel } from "../../volume-reports/lib/jalali";
import { coverageRatio, formatPercent, percent } from "../lib/labels";
import type { CoveragePeriod } from "../types";

export const NO_COMPANY = "بدون شرکت";
export const NO_WEEK = "none";

/** «شرکت × هفته»: which weekly files arrived and how much of each could be read. */
export function CoverageMatrix({ periods, onPick }: { periods: CoveragePeriod[]; onPick: (week: string, company: string) => void }) {
  const companies = [...new Set(periods.map((period) => period.company ?? NO_COMPANY))].sort((a, b) =>
    a === NO_COMPANY ? 1 : b === NO_COMPANY ? -1 : a.localeCompare(b, "fa"),
  );
  const weeks = [...new Set(periods.map((period) => period.week ?? NO_WEEK))].sort((a, b) =>
    a === NO_WEEK ? 1 : b === NO_WEEK ? -1 : b.localeCompare(a),
  );
  const cells = new Map(periods.map((period) => [`${period.week ?? NO_WEEK}|${period.company ?? NO_COMPANY}`, period]));

  return (
    <div className="lab-scroll">
      <table className="lab-matrix">
        <thead>
          <tr>
            <th scope="col">هفته</th>
            {companies.map((company) => <th scope="col" key={company}>{company}</th>)}
          </tr>
        </thead>
        <tbody>
          {weeks.map((week) => (
            <tr key={week}>
              <th scope="row">{week === NO_WEEK ? "بدون دوره" : formatWeekLabel(week)}</th>
              {companies.map((company) => {
                const cell = cells.get(`${week}|${company}`);
                if (!cell) return <td key={company} className="lab-matrix__missing">—</td>;
                const checked = cell.reconciled + cell.explained + cell.mismatch + cell.no_total;
                const tone = cell.failed_files || cell.mismatch ? "bad" : cell.no_total || cell.explained ? "warn" : "good";
                return (
                  <td key={company}>
                    <button type="button" className="lab-matrix__cell" data-tone={tone} onClick={() => onPick(week, company)}>
                      <strong>{formatInt(cell.files)} فایل</strong>
                      <span>پوشش {formatPercent(coverageRatio(cell))}</span>
                      {checked > 0 && <span>جمع هزینه {formatPercent(percent(cell.reconciled, checked))}</span>}
                      {cell.failed_files > 0 && <span>{formatInt(cell.failed_files)} ناموفق</span>}
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
