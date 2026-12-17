import { formatCount, formatMilliard, formatRatio, formatSharePct } from "../lib/format";
import type { BudgetDashboardResponse, Ratios } from "../types";

type RatioKey = keyof Ratios;

interface RatioDef {
  key: RatioKey;
  label: string;
  /** true: lower is better, false: higher is better, null: informational. */
  lowerIsBetter: boolean | null;
}

const RATIO_ROWS: RatioDef[] = [
  { key: "payroll_to_operating_revenue", label: "حقوق به درآمد عملیاتی", lowerIsBetter: true },
  { key: "payroll_to_operating_revenue_with_subcontract", label: "حقوق و پیمانکار به درآمد عملیاتی", lowerIsBetter: true },
  { key: "operating_margin", label: "حاشیهٔ سود عملیاتی", lowerIsBetter: false },
  { key: "profit_margin", label: "حاشیهٔ سود قبل از مالیات", lowerIsBetter: false },
  { key: "non_operating_revenue_share", label: "سهم درآمد غیرعملیاتی از کل درآمد", lowerIsBetter: null },
  { key: "non_operating_expense_share", label: "سهم هزینهٔ غیرعملیاتی از کل هزینه", lowerIsBetter: true },
];

function PointsDelta({ actual, budget, lowerIsBetter }: { actual: number | null; budget: number | null | undefined; lowerIsBetter: boolean | null }) {
  if (actual === null || budget === null || budget === undefined) return <span className="bd-muted">—</span>;
  const points = Math.round((actual - budget) * 1000) / 10;
  if (points === 0) return <span className="bd-var bd-var--flat">برابر بودجه</span>;
  const tone = lowerIsBetter === null ? "flat" : (points < 0) === lowerIsBetter ? "good" : "bad";
  const size = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 1 }).format(Math.abs(points));
  return (
    <span className={`bd-var bd-var--${tone}`}>
      <span className="bd-var__dot" aria-hidden="true" />
      <span className="tabular-nums">{size} واحد {points > 0 ? "بیشتر" : "کمتر"}</span>
    </span>
  );
}

export function RatiosSection({ data }: { data: BudgetDashboardResponse }) {
  const budgetRatios = data.budget_ratios;
  const balances = data.balances_current;
  const receivableTotal = balances.receivables_trade + balances.receivables_other;
  return (
    <div className="bd-grid bd-grid--ratios">
      <section className="bd-panel" aria-labelledby="bd-ratios-title">
        <h2 id="bd-ratios-title" className="bd-panel__title">نسبت‌های مدیریتی</h2>
        <p className="bd-panel__sub">اختلاف بر حسب واحد درصد</p>
        <div className="bd-table-wrap">
          <table className="bd-table">
            <thead>
              <tr>
                <th scope="col">شاخص</th>
                <th scope="col" className="bd-num">عملکرد</th>
                <th scope="col" className="bd-num">بودجه</th>
                <th scope="col" className="bd-num">اختلاف</th>
              </tr>
            </thead>
            <tbody>
              {RATIO_ROWS.map((row) => (
                <tr key={row.key}>
                  <th scope="row">{row.label}</th>
                  <td className="bd-num tabular-nums">{formatSharePct(data.ratios_current[row.key])}</td>
                  <td className="bd-num tabular-nums bd-muted">{formatSharePct(budgetRatios?.[row.key])}</td>
                  <td className="bd-num"><PointsDelta actual={data.ratios_current[row.key]} budget={budgetRatios?.[row.key]} lowerIsBetter={row.lowerIsBetter} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="bd-panel" aria-labelledby="bd-balances-title">
        <div className="bd-panel__head">
          <div>
            <h2 id="bd-balances-title" className="bd-panel__title">نقدینگی، مطالبات و نیروی انسانی</h2>
            <p className="bd-panel__sub">مانده تا پایان بازه · میلیارد ریال · بدون بودجه</p>
          </div>
        </div>
        <dl className="bd-dl">
          <div><dt>موجودی نقد و بانک</dt><dd className="tabular-nums">{formatMilliard(balances.bank)}</dd></div>
          <div><dt>دریافتنی تجاری (۱۱۱۳)</dt><dd className="tabular-nums">{formatMilliard(balances.receivables_trade)}</dd></div>
          <div><dt>سایر دریافتنی‌ها (۱۱۱۴)</dt><dd className="tabular-nums">{formatMilliard(balances.receivables_other)}</dd></div>
          <div><dt>دریافتنی تجاری دارای طرف‌حساب شخص/شرکت</dt><dd className="tabular-nums">{formatMilliard(balances.receivables_party)}</dd></div>
          <div><dt>جمع پرداختنی‌ها (۲۱۱۲ تا ۲۱۱۴)</dt><dd className="tabular-nums">{formatMilliard(balances.payables)}</dd></div>
          <div><dt>کل دریافتنی‌ها ÷ پرداختنی‌ها</dt><dd className="tabular-nums" title={`جمع دریافتنی‌ها: ${formatMilliard(receivableTotal)}`}>{formatRatio(data.ratios_current.receivables_to_payables_total)}</dd></div>
          <div><dt>دریافتنی تجاری ÷ پرداختنی‌ها</dt><dd className="tabular-nums">{formatRatio(data.ratios_current.receivables_to_payables_trade)}</dd></div>
          <div><dt>میانگین ماهانهٔ نیروی انسانی</dt><dd className="tabular-nums">{formatCount(data.average_headcount_current)} {data.average_headcount_current !== null && <small className="bd-muted">نفر{data.manual_inputs?.manual_headcount_months ? " · شامل ورودی دستی" : ""}</small>}</dd></div>
        </dl>
      </section>
    </div>
  );
}
