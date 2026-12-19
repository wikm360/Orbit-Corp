"use client";

import { X } from "lucide-react";

import { FISCAL_MONTHS, formatMilliard, formatSharePct, toFa } from "@/features/budget-dashboard/lib/format";
import { cn } from "@/shared/lib/utils";

import type { ProjectDetail as ProjectDetailData } from "../types";
import { formatMargin, signClass } from "./ProjectList";
import { ProjectMonthlyChart } from "./ProjectCharts";

function Figure({ label, value, tone, hint }: { label: string; value: string; tone?: string; hint?: string }) {
  return (
    <div className="pd-figure" title={hint}>
      <dt>{label}</dt>
      <dd className={cn("tabular-nums", tone)}>{value}</dd>
    </div>
  );
}

/** Detail of one project: period figures, the year's monthly trend, what the cost consists of and its history. */
export function ProjectDetailPanel({ detail, stale, onClose }: { detail: ProjectDetailData; stale: boolean; onClose: () => void }) {
  const { period, lifetime } = detail;
  const rangeLabel = detail.from_month === detail.to_month
    ? FISCAL_MONTHS[detail.from_month - 1]
    : `${FISCAL_MONTHS[detail.from_month - 1]} تا ${FISCAL_MONTHS[detail.to_month - 1]}`;
  const maxNature = Math.max(1, ...detail.natures.map((nature) => nature.amount));
  return (
    <section className={cn("bd-panel", "pd-detail", stale && "pd-detail--stale")} aria-labelledby="pd-detail-title" aria-live="polite">
      <div className="bd-panel__head">
        <div className="min-w-0">
          <h2 id="pd-detail-title" className="bd-panel__title pd-detail__title">{detail.name}</h2>
          <p className="bd-panel__sub">کد <span className="tabular-nums">{toFa(detail.code)}</span> · {rangeLabel} · میلیارد ریال</p>
        </div>
        <button type="button" className="pd-close" onClick={onClose} aria-label="بستن جزئیات پروژه"><X size={16} aria-hidden="true" /></button>
      </div>

      <dl className="pd-figures">
        <Figure label="درآمد عملیاتی" value={formatMilliard(period.revenue)} hint="کد ۴۱۱۰" />
        <Figure label="هزینهٔ عملیاتی" value={formatMilliard(period.cost)} hint="جمع کدهای ۱۱۱۷، ۵۱۱۲، ۶۱۱۳ و ۶۱۱۲" />
        <Figure label="سود ناخالص" value={formatMilliard(period.gross_profit)} tone={signClass(period.gross_profit)} />
        <Figure label="حاشیه سود" value={formatMargin(period.margin)} tone={signClass(period.gross_profit)} />
      </dl>
      <p className="pd-share">
        سهم این پروژه از درآمد عملیاتی شرکت در این بازه: <b className="tabular-nums">{formatSharePct(detail.revenue_share)}</b>
      </p>

      <h3 className="pd-sub">روند ماهانهٔ سال مالی {toFa(detail.fiscal_year)}</h3>
      <p className="bd-panel__sub">ماه‌های خارج از بازهٔ انتخابی کم‌رنگ‌اند. درآمد پروژه‌ها با صورت‌وضعیت‌ها ثبت می‌شود و ماه‌به‌ماه یکنواخت نیست؛ خط، سود ناخالص تجمعی از ابتدای سال مالی است.</p>
      <ProjectMonthlyChart months={detail.months} from={detail.from_month} to={detail.to_month} />

      <h3 className="pd-sub">هزینه از چه چیزی تشکیل شده؟</h3>
      {detail.natures.length === 0 ? (
        <p className="bd-empty">در این بازه هزینه‌ای برای این پروژه ثبت نشده است.</p>
      ) : (
        <ul className="pd-natures">
          {detail.natures.map((nature) => (
            <li key={nature.key}>
              <span className="pd-natures__name">{nature.title}</span>
              <span className="pd-natures__amount tabular-nums">{formatMilliard(nature.amount)}</span>
              <span className="pd-natures__pct tabular-nums">{formatSharePct(nature.share)}</span>
              <span className="pd-natures__bar" aria-hidden="true"><i style={{ inlineSize: `${Math.max(0, (nature.amount / maxNature) * 100)}%` }} /></span>
            </li>
          ))}
        </ul>
      )}

      <h3 className="pd-sub">سابقهٔ پروژه در سال‌های مالی</h3>
      <div className="bd-table-wrap">
        <table className="bd-table">
          <caption className="bd-sr">درآمد و هزینهٔ پروژه به تفکیک سال مالی</caption>
          <thead>
            <tr><th scope="col">سال مالی</th><th scope="col">درآمد</th><th scope="col">هزینه</th><th scope="col">سود ناخالص</th><th scope="col">حاشیه</th></tr>
          </thead>
          <tbody>
            {detail.years.map((year) => (
              <tr key={year.fiscal_year} className={year.fiscal_year === detail.fiscal_year ? "pd-year--current" : undefined}>
                <th scope="row">{toFa(year.fiscal_year)}</th>
                <td className="bd-num">{formatMilliard(year.revenue)}</td>
                <td className="bd-num">{formatMilliard(year.cost)}</td>
                <td className={cn("bd-num", signClass(year.gross_profit))}>{formatMilliard(year.gross_profit)}</td>
                <td className={cn("bd-num", signClass(year.gross_profit))}>{formatMargin(year.margin)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">از آغاز</th>
              <td className="bd-num">{formatMilliard(lifetime.revenue)}</td>
              <td className="bd-num">{formatMilliard(lifetime.cost)}</td>
              <td className={cn("bd-num", signClass(lifetime.gross_profit))}>{formatMilliard(lifetime.gross_profit)}</td>
              <td className={cn("bd-num", signClass(lifetime.gross_profit))}>{formatMargin(lifetime.margin)}</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </section>
  );
}
