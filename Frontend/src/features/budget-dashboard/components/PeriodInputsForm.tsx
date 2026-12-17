"use client";

import { useEffect, useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { cn } from "@/shared/lib/utils";

import { budgetDashboardApi } from "../api/budgetDashboardApi";
import { FISCAL_MONTHS, fiscalMonthYear, formatInputNumber, parseNumberInput, toFa } from "../lib/format";
import type { PeriodInputRow } from "../types";

interface Draft {
  headcount: string;
  revenue: string; // milliard Rial, as typed
  expense: string;
}

const EMPTY: Draft = { headcount: "", revenue: "", expense: "" };
const MILLIARD = 1e9;

function toDraft(row: PeriodInputRow): Draft {
  return {
    headcount: row.headcount === null ? "" : formatInputNumber(row.headcount),
    revenue: row.unrecorded_operating_revenue ? formatInputNumber(row.unrecorded_operating_revenue / MILLIARD) : "",
    expense: row.unrecorded_operating_expense ? formatInputNumber(row.unrecorded_operating_expense / MILLIARD) : "",
  };
}

/**
 * Manual monthly inputs for the months of the range selected in the page header (e.g. مهر تا آبان → two rows):
 * paid headcount and operating revenue / cost that are not posted yet (milliard Rial). Saving sends only these
 * months; the backend upserts them, so an already-saved month is simply edited and other months stay untouched.
 */
export function PeriodInputsForm({ fiscalYear, fromMonth, toMonth, onChanged }: { fiscalYear: number; fromMonth: number; toMonth: number; onChanged: () => void }) {
  const visibleMonths = Array.from({ length: toMonth - fromMonth + 1 }, (_, offset) => fromMonth + offset);
  const [saved, setSaved] = useState<Draft[] | null>(null);
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    budgetDashboardApi
      .periodInputs(fiscalYear)
      .then((rows) => {
        if (cancelled) return;
        const loaded = Array.from({ length: 12 }, (_, index) => {
          const row = rows.find((item) => item.fiscal_month === index + 1);
          return row ? toDraft(row) : EMPTY;
        });
        setSaved(loaded);
        setDrafts(loaded);
      })
      .catch((reason: unknown) => { if (!cancelled) setError(reason instanceof Error ? reason.message : "دریافت ورودی‌ها ناموفق بود."); });
    return () => { cancelled = true; };
  }, [fiscalYear]);

  const dirty = saved !== null && visibleMonths.some((month) => JSON.stringify(saved[month - 1]) !== JSON.stringify(drafts[month - 1]));
  const invalid = (text: string) => parseNumberInput(text) === "invalid";

  const update = (index: number, field: keyof Draft, value: string) => {
    setMessage(null);
    setDrafts((current) => current.map((draft, position) => (position === index ? { ...draft, [field]: value } : draft)));
  };

  async function save() {
    const rows: PeriodInputRow[] = [];
    for (const month of visibleMonths) {
      const index = month - 1;
      const draft = drafts[index] ?? EMPTY;
      const headcount = parseNumberInput(draft.headcount);
      const revenue = parseNumberInput(draft.revenue);
      const expense = parseNumberInput(draft.expense);
      if (headcount === "invalid" || revenue === "invalid" || expense === "invalid") {
        setError(`مقدار ماه ${FISCAL_MONTHS[index]} معتبر نیست؛ فقط عدد غیرمنفی وارد کنید.`);
        return;
      }
      rows.push({
        fiscal_month: index + 1,
        headcount: headcount === null ? null : Math.round(headcount),
        unrecorded_operating_revenue: Math.round((revenue ?? 0) * MILLIARD),
        unrecorded_operating_expense: Math.round((expense ?? 0) * MILLIARD),
      });
    }
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const result = await budgetDashboardApi.savePeriodInputs(fiscalYear, rows);
      const next = Array.from({ length: 12 }, (_, index) => {
        const row = result.find((item) => item.fiscal_month === index + 1);
        return row ? toDraft(row) : EMPTY;
      });
      setSaved(next);
      setDrafts(next);
      setMessage("ذخیره شد و داشبورد به‌روز شد.");
      onChanged();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "ذخیره ناموفق بود.");
    } finally {
      setBusy(false);
    }
  }

  const cell = (index: number, field: keyof Draft, label: string) => (
    <input
      type="text"
      inputMode="decimal"
      dir="ltr"
      aria-label={`${label} ${FISCAL_MONTHS[index]}`}
      aria-invalid={invalid(drafts[index]?.[field] ?? "")}
      value={drafts[index]?.[field] ?? ""}
      onChange={(event) => update(index, field, event.target.value)}
      className={cn("bd-input", invalid(drafts[index]?.[field] ?? "") && "bd-input--bad")}
    />
  );

  return (
    <div className="bd-inputs">
      <div className="bd-panel__head">
        <div>
          <h3 className="bd-panel__title">
            ورودی‌های دستی · {FISCAL_MONTHS[fromMonth - 1]}{toMonth > fromMonth ? ` تا ${FISCAL_MONTHS[toMonth - 1]}` : ""} {toFa(fiscalMonthYear(fiscalYear, toMonth))}
          </h3>
          <p className="bd-panel__sub">ثبت‌نشده‌ها به درآمد و هزینهٔ عملیاتی همان ماه اضافه می‌شوند؛ تعداد نفرات جای عدد حقوق دیتابیس می‌نشیند · میلیارد ریال</p>
        </div>
        <Button onClick={() => void save()} disabled={!dirty || busy} isLoading={busy}>ذخیره</Button>
      </div>
      {message && <p role="status" className="bd-alert bd-alert--ok">{message}</p>}
      {error && <p role="alert" className="bd-alert bd-alert--bad">{error}</p>}
      {saved === null && !error ? (
        <div className="hp-skeleton" style={{ minHeight: 120 }} />
      ) : (
        <div className="bd-table-wrap">
          <table className="bd-table bd-inputs__table">
            <thead>
              <tr>
                <th scope="col">ماه</th>
                <th scope="col">تعداد نفرات حقوق‌گرفته</th>
                <th scope="col">درآمد عملیاتی ثبت‌نشده</th>
                <th scope="col">هزینهٔ عملیاتی ثبت‌نشده</th>
              </tr>
            </thead>
            <tbody>
              {visibleMonths.map((number) => {
                const index = number - 1;
                const month = FISCAL_MONTHS[index] ?? "";
                return (
                <tr key={number}>
                  <th scope="row">{month} <span className="bd-muted">{toFa(fiscalMonthYear(fiscalYear, number))}</span></th>
                  <td>{cell(index, "headcount", "تعداد نفرات")}</td>
                  <td>{cell(index, "revenue", "درآمد عملیاتی ثبت‌نشده")}</td>
                  <td>{cell(index, "expense", "هزینهٔ عملیاتی ثبت‌نشده")}</td>
                </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
