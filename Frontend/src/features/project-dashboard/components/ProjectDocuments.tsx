"use client";

import { ChevronRight, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { formatCount, formatMilliard, toFa } from "@/features/budget-dashboard/lib/format";
import { cn } from "@/shared/lib/utils";

import { projectDashboardApi } from "../api/projectDashboardApi";
import type { DocumentKind, DocumentSort, ProjectDocumentLine, ProjectDocuments as ProjectDocumentsData, ProjectFigures } from "../types";

const PAGE = 50;
const KINDS: { key: DocumentKind; label: string }[] = [
  { key: "all", label: "همه" },
  { key: "revenue", label: "درآمد" },
  { key: "cost", label: "هزینه" },
];
const ERROR_TEXT = "دریافت اسناد این پروژه ناموفق بود.";

/** Full Rial amount with Persian digits; a reversal (negative) keeps its minus sign. */
export function formatRialFull(value: number): string {
  const rounded = Math.round(value);
  const text = toFa(Math.abs(rounded).toLocaleString("en-US"));
  return rounded < 0 ? `−${text}` : text;
}

const toLatinDigits = (text: string) => text.replace(/[۰-۹]/g, (digit) => String(digit.charCodeAt(0) - 0x06f0)).replace(/[٠-٩]/g, (digit) => String(digit.charCodeAt(0) - 0x0660));

function stateTone(state: string): string {
  if (state.includes("موقت")) return "pd-doc-state--draft";
  if (state.includes("قطعی")) return "pd-doc-state--final";
  return "";
}

interface Loaded {
  key: string;
  data?: ProjectDocumentsData;
  error?: string;
}

/**
 * The project's documents: every revenue and operating-cost ledger line of the period, newest first — what the finance team
 * booked for this project, on which voucher, to whom. It replaces the project list while a project is open.
 */
export function ProjectDocuments({
  code,
  name,
  fiscalYear,
  from,
  to,
  reference,
  onBack,
}: {
  code: string;
  name: string;
  fiscalYear: number;
  from: number;
  to: number;
  /** The dashboard's own figures of this project in the period — the unfiltered totals must equal them. */
  reference: ProjectFigures | null;
  onBack: () => void;
}) {
  const [kind, setKind] = useState<DocumentKind>("all");
  const [sort, setSort] = useState<DocumentSort>("date");
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  const [first, setFirst] = useState<Loaded | null>(null);
  const [more, setMore] = useState<ProjectDocumentLine[]>([]);
  const [moreState, setMoreState] = useState<{ key: string; hasMore: boolean; loading: boolean; error?: boolean } | null>(null);
  const requestId = useRef(0);

  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(toLatinDigits(text).trim()), 350);
    return () => window.clearTimeout(timer);
  }, [text]);

  const key = `${code}:${fiscalYear}:${from}:${to}:${kind}:${sort}:${query}`;
  useEffect(() => {
    let cancelled = false;
    projectDashboardApi
      .documents(code, fiscalYear, from, to, { kind, query, sort, offset: 0, limit: PAGE })
      .then((data) => { if (!cancelled) { setFirst({ key, data }); setMore([]); setMoreState({ key, hasMore: data.has_more, loading: false }); } })
      .catch(() => { if (!cancelled) setFirst({ key, error: ERROR_TEXT }); });
    return () => { cancelled = true; };
  }, [code, fiscalYear, from, to, kind, sort, query, key]);

  const loadMore = () => {
    if (!first?.data || first.key !== key || moreState?.loading) return;
    const ticket = ++requestId.current;
    setMoreState({ key, hasMore: true, loading: true });
    projectDashboardApi
      .documents(code, fiscalYear, from, to, { kind, query, sort, offset: first.data.items.length + more.length, limit: PAGE })
      .then((data) => {
        if (ticket !== requestId.current) return;
        setMore((current) => [...current, ...data.items]);
        setMoreState({ key, hasMore: data.has_more, loading: false });
      })
      .catch(() => { if (ticket === requestId.current) setMoreState({ key, hasMore: true, loading: false, error: true }); });
  };

  const current = first?.key === key ? first : null;
  const loading = !current;
  const data = (current ?? first)?.data ?? null;
  const items = useMemo(() => (data ? [...data.items, ...more] : []), [data, more]);
  const stale = loading && data !== null;

  // an unfiltered listing must add up to the dashboard's own figure of the project
  const filtered = kind !== "all" || query !== "";
  const difference = data && reference && !filtered ? Math.abs(data.total_revenue - reference.revenue) + Math.abs(data.total_cost - reference.cost) : null;
  const groupRows = sort === "date";
  const rangeLabel = from === to ? `ماه ${toFa(from)}` : `ماه ${toFa(from)} تا ${toFa(to)}`;

  return (
    <section className="bd-panel pd-docs" aria-labelledby="pd-docs-title">
      <div className="bd-panel__head">
        <div className="min-w-0">
          <button type="button" className="pd-back" onClick={onBack}>
            <ChevronRight size={14} aria-hidden="true" /> همهٔ پروژه‌ها
          </button>
          <h2 id="pd-docs-title" className="bd-panel__title pd-detail__title">اسناد پروژه: {name}</h2>
          <p className="bd-panel__sub">کد <span className="tabular-nums">{toFa(code)}</span> · سال مالی {toFa(fiscalYear)} · {rangeLabel} · مبالغ به ریال · جدیدترین بالاتر</p>
        </div>
      </div>

      <div className="pd-docs__tools">
        <div className="bd-seg" role="group" aria-label="نوع ردیف">
          {KINDS.map((item) => (
            <button key={item.key} type="button" aria-pressed={kind === item.key} className={cn("bd-seg__btn", kind === item.key && "is-active")} onClick={() => setKind(item.key)}>{item.label}</button>
          ))}
        </div>
        <label className="pd-search pd-docs__search">
          <Search size={14} aria-hidden="true" />
          <input type="search" value={text} onChange={(event) => setText(event.target.value)} placeholder="جست‌وجو در شرح، طرف‌حساب، حساب، شمارهٔ سند…" aria-label="جست‌وجو در اسناد پروژه" />
        </label>
        <label className="pd-docs__sort">
          <span className="bd-sr">ترتیب</span>
          <select className="bd-select" value={sort} onChange={(event) => setSort(event.target.value as DocumentSort)} aria-label="ترتیب نمایش">
            <option value="date">جدیدترین</option>
            <option value="amount">بیشترین مبلغ</option>
          </select>
        </label>
      </div>

      {data && (
        <p className="pd-docs__summary" aria-live="polite">
          <b className="tabular-nums">{formatCount(data.total_count)}</b> ردیف
          {data.total_revenue !== 0 && <> · درآمد <b className="tabular-nums pd-pos">{formatMilliard(data.total_revenue)}</b></>}
          {data.total_cost !== 0 && <> · هزینه <b className="tabular-nums">{formatMilliard(data.total_cost)}</b></>}
          <span className="pd-docs__unit"> میلیارد ریال</span>
          {difference !== null && (difference < 1000 ? <span className="pd-docs__ok"> · ✓ برابر ارقام داشبورد</span> : <span className="pd-docs__warn"> · با رقم داشبورد {formatRialFull(difference)} ریال اختلاف دارد</span>)}
        </p>
      )}

      {first?.error && !data && <div role="alert" className="hp-inline-alert">{first.error}</div>}
      {loading && !data && !first?.error && <div className="hp-skeleton" style={{ minHeight: 360 }} aria-hidden="true" />}

      {data && (
        <div className={cn("bd-table-wrap", stale && "pd-docs--stale")}>
          <table className="bd-table pd-doc-table">
            <caption className="bd-sr">اسناد درآمد و هزینهٔ پروژه، جدیدترین اول</caption>
            <thead>
              <tr>
                <th scope="col">سند</th>
                <th scope="col">شرح</th>
                <th scope="col" className="pd-doc-amount">مبلغ (ریال)</th>
              </tr>
            </thead>
            <tbody>
              {items.map((line, index) => {
                const previous = items[index - 1];
                const sameVoucher = groupRows && previous && previous.voucher_id !== null && previous.voucher_id === line.voucher_id;
                return (
                  <tr key={`${line.voucher_id}-${index}`} className={cn(!sameVoucher && index > 0 && groupRows && "pd-doc-row--new")}>
                    <td className="pd-doc-voucher">
                      {(!sameVoucher || !groupRows) && (
                        <>
                          <span className="pd-doc-date tabular-nums">{toFa(line.date)}</span>
                          <span className="pd-doc-num">
                            سند <span className="tabular-nums">{toFa(line.voucher_number)}</span>
                            {line.voucher_state && <span className={cn("pd-doc-state", stateTone(line.voucher_state))}>{line.voucher_state}</span>}
                          </span>
                          {line.created_by && <small className="pd-doc-by">ثبت: {line.created_by}</small>}
                        </>
                      )}
                    </td>
                    <td className="pd-doc-desc">
                      <span className="pd-doc-head">
                        <span className={cn("pd-doc-kind", line.kind === "revenue" ? "pd-doc-kind--revenue" : "pd-doc-kind--cost")}>{line.kind === "revenue" ? "درآمد" : "هزینه"}</span>
                        <span className="pd-doc-acct">{line.account_title || "—"}</span>
                        {(line.category || line.account_code) && <small>{[line.category, line.account_code && toFa(line.account_code)].filter(Boolean).join(" · ")}</small>}
                      </span>
                      {line.counterparty && <strong>{line.counterparty}</strong>}
                      {line.description && <span className="pd-doc-text">{line.description}</span>}
                      {(line.equipment || line.expense_item) && <small>{[line.equipment, line.expense_item].filter(Boolean).join(" · ")}</small>}
                    </td>
                    <td className={cn("bd-num pd-doc-amount", line.kind === "revenue" ? "pd-pos" : "", line.amount < 0 && "pd-neg")}>{formatRialFull(line.amount)}</td>
                  </tr>
                );
              })}
              {items.length === 0 && (
                <tr><td colSpan={3} className="bd-empty">{filtered ? "ردیفی با این فیلتر پیدا نشد." : "در این بازه سندی برای این پروژه ثبت نشده است."}</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {data && moreState?.key === key && moreState.hasMore && (
        <div className="pd-docs__more">
          <button type="button" className="bd-seg__btn pd-docs__morebtn" onClick={loadMore} disabled={moreState.loading}>
            {moreState.loading ? "در حال دریافت…" : `نمایش ${toFa(PAGE)} ردیف بعدی`}
          </button>
          <span className="pd-docs__count tabular-nums">{toFa(items.length)} از {toFa(data.total_count)}</span>
          {moreState.error && <span role="alert" className="pd-neg"> دریافت ناموفق بود؛ دوباره تلاش کنید.</span>}
        </div>
      )}
      {data && <p className="pd-docs__note">{data.note}</p>}
    </section>
  );
}
