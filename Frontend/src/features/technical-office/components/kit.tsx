"use client";

/** Small presentational pieces shared by the technical-office screens. */


import { Badge } from "@/shared/components/ui/Badge";

import { APPROVAL_STAGE_LABEL, CONTRACT_STATUS_LABEL, WORKFLOW_LABEL, formatJalaliDate } from "../lib/format";
import type { ApprovalStage } from "../types";

export { KpiStrip, RowMenu, TwoLine, type KpiItem, type RowMenuItem } from "@/shared/records/kit";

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
