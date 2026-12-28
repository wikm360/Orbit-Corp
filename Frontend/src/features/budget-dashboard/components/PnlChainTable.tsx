import { cn } from "@/shared/lib/utils";

import { formatMilliard, toFa } from "../lib/format";
import { computeVariance } from "../lib/variance";
import type { BudgetDashboardResponse, PnlMetrics } from "../types";
import { VariancePill } from "./VariancePill";

interface ChainRow {
  key: keyof PnlMetrics;
  label: string;
  codes?: string;
  sign?: "+" | "−";
  total?: boolean;
  /** true: spending above budget is unfavourable. */
  lowerIsBetter?: boolean;
}

const ROWS: ChainRow[] = [
  { key: "revenue_operating", label: "درآمد عملیاتی", codes: "4110", sign: "+" },
  { key: "expense_operating", label: "هزینهٔ عملیاتی", codes: "1117 · 5111 · 5112 · 6113 · 6112", sign: "−", lowerIsBetter: true },
  { key: "gross_profit", label: "سود عملیاتی ناخالص", total: true },
  { key: "expense_admin", label: "هزینه‌های اداری و تشکیلاتی", codes: "6213", sign: "−", lowerIsBetter: true },
  { key: "revenue_other_operating", label: "سایر درآمدهای عملیاتی", codes: "4113", sign: "+" },
  { key: "expense_other_operating", label: "سایر هزینه‌های عملیاتی", codes: "5110", sign: "−", lowerIsBetter: true },
  { key: "operating_profit", label: "سود عملیاتی", total: true },
  { key: "expense_financial", label: "هزینه‌های مالی", codes: "6211", sign: "−", lowerIsBetter: true },
  { key: "revenue_non_operating", label: "سایر درآمدهای غیرعملیاتی", codes: "4114", sign: "+" },
  { key: "profit_before_tax", label: "سود قبل از کسر مالیات", total: true },
];

/** The finance team's profit chain step by step, each line with the GL codes it is read from. */
export function PnlChainTable({ data }: { data: BudgetDashboardResponse }) {
  const budget = data.budget;
  const fromSchedule = data.budget_revenue_source === "schedule";
  // An older backend (not restarted yet) has no such field.
  const excluded = data.excluded_accounts ?? [];
  const manual = data.manual_inputs;
  return (
    <section className="bd-panel" aria-labelledby="bd-chain-title">
      <h2 id="bd-chain-title" className="bd-panel__title">صورت سود و زیان دوره</h2>
      <p className="bd-panel__sub">طبق کدهای حسابداری · میلیارد ریال</p>
      <div className="bd-table-wrap">
        <table className="bd-table bd-chain">
          <thead>
            <tr>
              <th scope="col">شرح</th>
              <th scope="col">کد</th>
              <th scope="col" className="bd-num">عملکرد</th>
              {budget && <th scope="col" className="bd-num">بودجه</th>}
              {budget && <th scope="col" className="bd-num">انحراف</th>}
            </tr>
          </thead>
          <tbody>
            {ROWS.map((row) => {
              const actual = data.current[row.key] as number;
              const planned = budget ? (budget[row.key] as number) : null;
              const variance = computeVariance(actual, planned, row.lowerIsBetter ?? false);
              return (
                <tr key={row.key} className={cn(row.total && "bd-chain__total")}>
                  <th scope="row">
                    {row.sign && <span className="bd-chain__sign" aria-hidden="true">{row.sign}</span>}
                    {row.label}
                    {row.key === "revenue_operating" && fromSchedule && <span className="bd-chain__tag">برنامهٔ ماهانه</span>}
                  </th>
                  <td className="bd-chain__codes" dir="ltr">{row.codes ? toFa(row.codes) : ""}</td>
                  <td className="bd-num tabular-nums">{formatMilliard(actual)}</td>
                  {budget && <td className="bd-num tabular-nums bd-muted">{formatMilliard(planned)}</td>}
                  {budget && <td className="bd-num"><VariancePill variance={variance} /></td>}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {budget && (
        <p className="bd-note">
          {fromSchedule ? "بودجهٔ درآمد عملیاتی از برنامهٔ ماهانهٔ فایل (شیت ۹) برای ماه‌های انتخاب‌شده است؛ " : ""}
          بودجهٔ هزینهٔ عملیاتی جمع ستون‌های ماهانهٔ مواد، دستمزد و سربار × ضریب تحقق است.{" "}
          بودجهٔ بقیهٔ ردیف‌ها، از جمله سودها، مبلغ سالانهٔ فایل × ضریب تحقق است و از جمع و تفریق ردیف‌های همین جدول به‌دست نمی‌آید.
        </p>
      )}
      {manual && (manual.unrecorded_operating_revenue > 0 || manual.unrecorded_operating_expense > 0) && (
        <p className="bd-note">
          شامل ورودی دستی (ثبت‌نشده):
          {manual.unrecorded_operating_revenue > 0 && <> درآمد عملیاتی {formatMilliard(manual.unrecorded_operating_revenue)}</>}
          {manual.unrecorded_operating_revenue > 0 && manual.unrecorded_operating_expense > 0 && " ·"}
          {manual.unrecorded_operating_expense > 0 && <> هزینهٔ عملیاتی {formatMilliard(manual.unrecorded_operating_expense)}</>}
        </p>
      )}
      {excluded.length > 0 && (
        <p className="bd-note">
          خارج از فرمول مالی و در هیچ ردیفی لحاظ نشده:{" "}
          {excluded.map((account, index) => (
            <span key={account.code}>{index > 0 && "، "}{toFa(account.code)} {account.title} ({formatMilliard(Math.abs(account.amount))})</span>
          ))}
        </p>
      )}
    </section>
  );
}
