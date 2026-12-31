"use client";

/** Small presentational pieces shared by the record screens (technical office, commerce). */

import { Dropdown } from "antd";
import type { MenuProps } from "antd";
import { Ellipsis } from "lucide-react";
import type { ReactNode } from "react";

export interface KpiItem {
  label: string;
  value: ReactNode;
  /** Exact figure shown on hover when `value` is abbreviated. */
  title?: string;
  tone?: "default" | "good" | "warn" | "bad";
  hint?: ReactNode;
  /** Small per-type rows under the figure (وضعیت / تعدیل / مابه‌التفاوت). */
  breakdown?: { label: string; value: string; title?: string }[];
}

/** One quiet bar of headline numbers instead of a row of big cards. */
export function KpiStrip({ items }: { items: KpiItem[] }) {
  return (
    <dl className="to-kpis">
      {items.map((item) => (
        <div key={item.label} className="to-kpi" data-tone={item.tone ?? "default"} title={item.title}>
          <dt className="to-kpi__label">{item.label}</dt>
          <dd className="to-kpi__value">{item.value}</dd>
          {item.hint && <dd className="to-kpi__hint">{item.hint}</dd>}
          {item.breakdown && item.breakdown.length > 0 && (
            <dd className="to-kpi__breakdown">
              {item.breakdown.map((row) => (
                <span key={row.label} title={row.title}><span>{row.label}</span><bdi>{row.value}</bdi></span>
              ))}
            </dd>
          )}
        </div>
      ))}
    </dl>
  );
}

export interface RowMenuItem {
  key: string;
  label: string;
  icon?: ReactNode;
  danger?: boolean;
  disabled?: boolean;
  onClick: () => void;
}

/** The single «⋯» menu that replaces the row of coloured text buttons. */
export function RowMenu({ items, label = "اقدامات" }: { items: (RowMenuItem | "divider")[]; label?: string }) {
  const menuItems: MenuProps["items"] = items.map((item, index) =>
    item === "divider"
      ? { type: "divider" as const, key: `divider-${index}` }
      : { key: item.key, label: item.label, icon: item.icon, danger: item.danger, disabled: item.disabled },
  );
  return (
    <Dropdown
      trigger={["click"]}
      placement="bottomLeft"
      menu={{
        items: menuItems,
        onClick: ({ key, domEvent }) => {
          domEvent.stopPropagation();
          const target = items.find((item): item is RowMenuItem => item !== "divider" && item.key === key);
          target?.onClick();
        },
      }}
    >
      <button type="button" className="to-row-menu" aria-label={label} title={label} onClick={(event) => event.stopPropagation()}>
        <Ellipsis className="h-4 w-4" aria-hidden="true" />
      </button>
    </Dropdown>
  );
}

/** Two-line cell: a primary label and a quiet secondary line. */
export function TwoLine({ primary, secondary, dirSecondary }: { primary: ReactNode; secondary?: ReactNode; dirSecondary?: "ltr" | "rtl" }) {
  return (
    <div className="to-two-line">
      <div className="to-two-line__primary">{primary}</div>
      {secondary ? <div className="to-two-line__secondary" dir={dirSecondary}>{secondary}</div> : null}
    </div>
  );
}
