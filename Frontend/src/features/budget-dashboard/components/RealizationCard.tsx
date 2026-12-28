import { StatusPill } from "@/shared/ui";

import { formatMilliard, formatSharePct, toFa } from "../lib/format";
import type { BudgetDashboardResponse } from "../types";

const STATUS_LABEL = { approved: "مبنای مصوب", revised: "اصلاحی", draft: "پیش‌نویس" } as const;

/** Explains the rule behind every budget figure: factor = period operating revenue ÷ annual budget revenue. */
export function RealizationCard({ data }: { data: BudgetDashboardResponse }) {
  const version = data.budget_version;
  const factor = data.budget_factor;
  if (!version || factor === null) {
    return (
      <section className="bd-panel bd-realization bd-realization--empty" aria-live="polite">
        <div>
          <StatusPill tone="violet">{version ? "بودجه محاسبه نشد" : "بودجهٔ مصوب ثبت نشده"}</StatusPill>
          <p className="bd-realization__note">{data.budget_note}</p>
        </div>
      </section>
    );
  }
  return (
    <section className="bd-panel bd-realization" aria-label="ضریب تحقق درآمد عملیاتی">
      <div className="bd-realization__main">
        <p className="bd-eyebrow">ضریب تحقق درآمد عملیاتی</p>
        <p className="bd-realization__value tabular-nums">{formatSharePct(factor)}</p>
        <div className="bd-realization__track" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.min(100, Math.round(factor * 100))} aria-label="ضریب تحقق">
          <span style={{ inlineSize: `${Math.min(100, factor * 100)}%` }} />
        </div>
        <p className="bd-realization__formula tabular-nums">
          <b>{formatMilliard(data.current.revenue_operating)}</b> درآمد عملیاتی (۴۱۱۰) دوره ÷ <b>{formatMilliard(version.annual_operating_revenue)}</b> درآمد عملیاتی بودجهٔ سال
        </p>
      </div>
      <div className="bd-realization__side">
        <p className="bd-realization__rule">
          بودجهٔ هر قلم = مبلغ سالانه × {formatSharePct(factor)}
          {" · "}به‌جز هزینهٔ عملیاتی که جمع ستون‌های ماهانهٔ فایل × ضریب است
          {data.budget_revenue_source === "schedule" && data.budget && <> · به‌جز درآمد عملیاتی که از برنامهٔ ماهانهٔ فایل می‌آید: <b className="tabular-nums">{formatMilliard(data.budget.revenue_operating)}</b></>}
        </p>
        <div className="bd-realization__meta">
          <StatusPill tone="mint">نسخهٔ {toFa(version.version_number)} · {STATUS_LABEL[version.status]}</StatusPill>
          <span>تصویب: <b className="tabular-nums" dir="ltr">{version.approval_date ? toFa(version.approval_date) : "—"}</b></span>
        </div>
      </div>
    </section>
  );
}
