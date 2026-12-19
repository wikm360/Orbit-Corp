"use client";

import { Search } from "lucide-react";
import { useMemo, useState } from "react";

import { formatMilliard, formatSharePct, toFa } from "@/features/budget-dashboard/lib/format";
import { cn } from "@/shared/lib/utils";

import type { ProjectOverview, ProjectSummary } from "../types";
import { Sparkline } from "./ProjectCharts";

type SortKey = "revenue" | "cost" | "gross_profit" | "margin" | "name";
type Filter = "all" | "profit" | "loss";

const FILTERS: { key: Filter; label: string }[] = [
  { key: "all", label: "همه" },
  { key: "profit", label: "سودده" },
  { key: "loss", label: "زیان‌ده" },
];

const toLatinDigits = (text: string) => text.replace(/[۰-۹]/g, (digit) => String(digit.charCodeAt(0) - 0x06f0)).replace(/[٠-٩]/g, (digit) => String(digit.charCodeAt(0) - 0x0660));

export const signClass = (value: number) => (value > 0 ? "pd-pos" : value < 0 ? "pd-neg" : "");
export const formatMargin = (margin: number | null) => (margin === null ? "—" : formatSharePct(margin));

function SortHeader({ label, k, sort, dir, onSort }: { label: string; k: SortKey; sort: SortKey; dir: 1 | -1; onSort: (key: SortKey) => void }) {
  const active = sort === k;
  return (
    <th scope="col" aria-sort={active ? (dir === 1 ? "ascending" : "descending") : "none"}>
      <button type="button" className={cn("pd-sort", active && "pd-sort--active")} onClick={() => onSort(k)}>
        {label}
        <span aria-hidden="true">{active ? (dir === 1 ? "▲" : "▼") : ""}</span>
      </button>
    </th>
  );
}

/** Master list: every project of the period with its revenue, cost and gross profit. Click a row to open it. */
export function ProjectList({
  overview,
  selected,
  onSelect,
}: {
  overview: ProjectOverview;
  selected: string | null;
  onSelect: (code: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const [sort, setSort] = useState<SortKey>("revenue");
  const [dir, setDir] = useState<1 | -1>(-1);

  const onSort = (key: SortKey) => {
    if (key === sort) setDir((current) => (current === 1 ? -1 : 1));
    else {
      setSort(key);
      setDir(key === "name" ? 1 : -1);
    }
  };

  const rows = useMemo(() => {
    const normalized = toLatinDigits(query).trim().toLocaleLowerCase("fa-IR");
    const list = overview.projects.filter((project) => {
      if (filter === "profit" && !(project.gross_profit > 0)) return false;
      if (filter === "loss" && !(project.gross_profit < 0)) return false;
      return !normalized || project.name.toLocaleLowerCase("fa-IR").includes(normalized) || project.code.includes(normalized);
    });
    const value = (project: ProjectSummary) => (sort === "name" ? project.name : sort === "margin" ? project.margin ?? Number.NEGATIVE_INFINITY : project[sort]);
    return [...list].sort((a, b) => {
      const left = value(a);
      const right = value(b);
      if (typeof left === "string" && typeof right === "string") return dir * left.localeCompare(right, "fa");
      return dir * ((left as number) - (right as number));
    });
  }, [overview.projects, query, filter, sort, dir]);

  const maxRevenue = Math.max(1, ...overview.projects.map((project) => project.revenue));
  const { totals } = overview;

  return (
    <section className="bd-panel" aria-labelledby="pd-list-title">
      <div className="bd-panel__head">
        <div>
          <h2 id="pd-list-title" className="bd-panel__title">پروژه‌ها</h2>
          <p className="bd-panel__sub">{toFa(rows.length)} از {toFa(overview.projects.length)} پروژه · میلیارد ریال · برای دیدن جزئیات روی پروژه کلیک کنید</p>
        </div>
        <div className="pd-tools">
          <label className="pd-search">
            <Search size={14} aria-hidden="true" />
            <input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="جست‌وجوی نام یا کد پروژه" aria-label="جست‌وجوی پروژه" />
          </label>
          <div className="bd-seg" role="group" aria-label="فیلتر وضعیت سود">
            {FILTERS.map((item) => (
              <button key={item.key} type="button" aria-pressed={filter === item.key} className={cn("bd-seg__btn", filter === item.key && "is-active")} onClick={() => setFilter(item.key)}>{item.label}</button>
            ))}
          </div>
        </div>
      </div>

      <div className="bd-table-wrap">
        <table className="bd-table pd-table">
          <caption className="bd-sr">درآمد، هزینه و سود ناخالص هر پروژه در بازهٔ انتخاب‌شده</caption>
          <thead>
            <tr>
              <SortHeader label="پروژه" k="name" sort={sort} dir={dir} onSort={onSort} />
              <SortHeader label="درآمد" k="revenue" sort={sort} dir={dir} onSort={onSort} />
              <SortHeader label="هزینه" k="cost" sort={sort} dir={dir} onSort={onSort} />
              <SortHeader label="سود ناخالص" k="gross_profit" sort={sort} dir={dir} onSort={onSort} />
              <SortHeader label="حاشیه سود" k="margin" sort={sort} dir={dir} onSort={onSort} />
              <th scope="col" className="pd-col-trend">روند سود تجمعی</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((project) => (
              <tr key={project.code} className={cn("pd-row", selected === project.code && "pd-row--active")} onClick={() => onSelect(project.code)}>
                <th scope="row">
                  <button type="button" className="pd-row__btn" aria-pressed={selected === project.code} onClick={(event) => { event.stopPropagation(); onSelect(project.code); }}>
                    <span className="pd-row__name">{project.name}</span>
                    <span className="pd-row__meta">
                      <span className="tabular-nums">{toFa(project.code)}</span>
                      <span className="pd-row__share" aria-label={`سهم از درآمد ${formatSharePct(project.revenue_share)}`}><i style={{ inlineSize: `${Math.max(0, (project.revenue / maxRevenue) * 100)}%` }} /></span>
                    </span>
                  </button>
                </th>
                <td className="bd-num">{formatMilliard(project.revenue)}</td>
                <td className="bd-num">{formatMilliard(project.cost)}</td>
                <td className={cn("bd-num", "pd-strong", signClass(project.gross_profit))}>{formatMilliard(project.gross_profit)}</td>
                <td className={cn("bd-num", signClass(project.gross_profit))}>{formatMargin(project.margin)}</td>
                <td className="pd-col-trend"><Sparkline months={project.months} label={`روند سود تجمعی ${project.name}`} /></td>
              </tr>
            ))}
            {rows.length === 0 && (
              <tr><td colSpan={6}><p className="bd-empty">پروژه‌ای با این فیلتر در بازهٔ انتخاب‌شده پیدا نشد.</p></td></tr>
            )}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">جمع پروژه‌ها</th>
              <td className="bd-num">{formatMilliard(overview.projects.reduce((sum, project) => sum + project.revenue, 0))}</td>
              <td className="bd-num">{formatMilliard(overview.projects.reduce((sum, project) => sum + project.cost, 0))}</td>
              <td className="bd-num">{formatMilliard(overview.projects.reduce((sum, project) => sum + project.gross_profit, 0))}</td>
              <td colSpan={2} />
            </tr>
            {overview.reconciliation.map((line) => (
              <tr key={line.key} className="pd-recon">
                <th scope="row">{line.title}</th>
                <td className="bd-num">{formatMilliard(line.revenue)}</td>
                <td className="bd-num">{formatMilliard(line.cost)}</td>
                <td className="bd-num">{formatMilliard(line.revenue - line.cost)}</td>
                <td colSpan={2} />
              </tr>
            ))}
            <tr className="pd-total">
              <th scope="row">جمع کل (برابر داشبورد بودجه)</th>
              <td className="bd-num">{formatMilliard(totals.revenue)}</td>
              <td className="bd-num">{formatMilliard(totals.cost)}</td>
              <td className={cn("bd-num", signClass(totals.gross_profit))}>{formatMilliard(totals.gross_profit)}</td>
              <td className={cn("bd-num", signClass(totals.gross_profit))}>{formatMargin(totals.margin)}</td>
              <td />
            </tr>
          </tfoot>
        </table>
      </div>
      <p className="bd-note">{overview.note} هزینهٔ اداری دوره (دفتر مرکزی): <b className="tabular-nums">{formatMilliard(overview.admin_expense)}</b> میلیارد ریال.</p>
    </section>
  );
}
