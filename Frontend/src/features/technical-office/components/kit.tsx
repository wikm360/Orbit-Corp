"use client";

/** Small presentational pieces shared by the technical-office screens. */

import { Dropdown } from "antd";
import type { MenuProps } from "antd";
import { Ellipsis } from "lucide-react";
import type { ReactNode } from "react";

import { Badge } from "@/shared/components/ui/Badge";

import { APPROVAL_STAGE_LABEL, CONTRACT_STATUS_LABEL, WORKFLOW_LABEL, formatJalaliDate } from "../lib/format";
import type { ApprovalStage } from "../types";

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

export function ContractStatusTag({ status }: { status: string }) {
  return <Badge tone={status === "active" ? "green" : status === "cancelled" ? "red" : "gray"}>{CONTRACT_STATUS_LABEL[status] ?? status}</Badge>;
}

export function WorkflowTag({ status }: { status: string }) {
  return <Badge tone={status === "final" ? "green" : "yellow"}>{WORKFLOW_LABEL[status] ?? status}</Badge>;
}

export function FinalTag({ isFinal }: { isFinal: boolean }) {
  return <Badge tone={isFinal ? "green" : "gray"}>{isFinal ? "قطعی" : "غیرقطعی"}</Badge>;
}

const STAGES: { key: ApprovalStage; done: "contractor_approved" | "consultant_approved" | "employer_approved"; at: "contractor_approved_at" | "consultant_approved_at" | "employer_approved_at" }[] = [
  { key: "contractor", done: "contractor_approved", at: "contractor_approved_at" },
  { key: "consultant", done: "consultant_approved", at: "consultant_approved_at" },
  { key: "employer", done: "employer_approved", at: "employer_approved_at" },
];

type ApprovalFields = Record<(typeof STAGES)[number]["done"], boolean> & Partial<Record<(typeof STAGES)[number]["at"], string | null>>;

/** پیمانکار → مشاور → کارفرما as three connected dots plus one line saying who it is waiting for. */
export function ApprovalStages({ statement }: { statement: ApprovalFields }) {
  const waiting = STAGES.find((stage) => !statement[stage.done]);
  const detail = STAGES.map((stage) => `${APPROVAL_STAGE_LABEL[stage.key]}: ${statement[stage.done] ? `تأیید شده ${formatJalaliDate(statement[stage.at])}` : "در انتظار"}`).join("\n");
  return (
    <span className="to-stages" title={detail}>
      <span className="to-stages__dots" aria-hidden="true">
        {STAGES.map((stage) => (
          <span key={stage.key} className="to-stage" data-done={statement[stage.done]} />
        ))}
      </span>
      <span className="to-stages__text" data-waiting={Boolean(waiting)}>
        {waiting ? `منتظر ${APPROVAL_STAGE_LABEL[waiting.key]}` : "تأیید کامل"}
      </span>
    </span>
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
