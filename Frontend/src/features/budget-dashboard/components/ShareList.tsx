import { formatMilliard, formatSharePct } from "../lib/format";
import type { DonutItem } from "./DashboardCharts";

/** Legend of a donut: colour dot, name, amount and share. Colours come from the same list as the chart. */
export function ShareList({ items, colors }: { items: DonutItem[]; colors: string[] }) {
  const visible = items.filter((item) => item.value > 0);
  const total = visible.reduce((sum, item) => sum + item.value, 0);
  if (!visible.length) return <p className="bd-empty">در این بازه مبلغی ثبت نشده است.</p>;
  return (
    <ul className="bd-share">
      {visible.map((item, index) => (
        <li key={item.title}>
          <span className="bd-share__dot" style={{ background: colors[index % colors.length] }} aria-hidden="true" />
          <span className="bd-share__name">{item.title}</span>
          <span className="bd-share__amount tabular-nums">{formatMilliard(item.value)}</span>
          <span className="bd-share__pct tabular-nums">{formatSharePct(total ? item.value / total : null)}</span>
        </li>
      ))}
    </ul>
  );
}
