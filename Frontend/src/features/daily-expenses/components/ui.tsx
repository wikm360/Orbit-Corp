"use client";

/** تکه‌های مشترک صفحه‌ی هزینه‌های روزانه. پوستهٔ دیالوگ و استایل‌های `dp-*` از ماژول پرداختی‌های روزانه بازاستفاده می‌شود
 *  (همان زبان بصری)؛ فقط چیزهای مخصوص این صفحه کلاس `de-*` دارند. */

import { StatusPill } from "@/shared/ui";

import { ATTENTION_FLAGS, BATCH_STATUS_LABEL, EXPENSE_SOURCE_LABEL, FLAG_LABEL, NEEDS_CONFIRMATION, PERSON_SOURCE_LABEL, visibleFlags } from "../lib/format";

export { Dialog, inputClass, labelClass } from "@/features/daily-payments/components/ui";

export function StatusChip({ status }: { status: string }) {
  const tone = status === "ready" ? "mint" : status === "failed" ? "danger" : status === "analyzing" || status === "processing" ? "violet" : "neutral";
  return <StatusPill tone={tone}>{BATCH_STATUS_LABEL[status] ?? status}</StatusPill>;
}

export function PersonChip({ source, confirmed }: { source: string | null; confirmed: boolean }) {
  if (!source) return <span className="dp-empty-cell">—</span>;
  if (source === "unmatched") return <StatusPill tone="danger">ناشناس</StatusPill>;
  const pending = NEEDS_CONFIRMATION.has(source) && !confirmed;
  return (
    <StatusPill tone={pending ? "violet" : "mint"}>
      {PERSON_SOURCE_LABEL[source] ?? source}
      {pending ? " ⏳" : confirmed ? " ✓" : ""}
    </StatusPill>
  );
}

export function ExpenseSourceChip({ source }: { source: string | null }) {
  if (!source) return null;
  return <span className="de-source">{EXPENSE_SOURCE_LABEL[source] ?? source}</span>;
}

export function FlagChips({ flags }: { flags: string[] }) {
  const shown = visibleFlags(flags);
  if (!shown.length) return null;
  return (
    <span className="dp-flags">
      {shown.map((flag) => (
        <span key={flag} className={ATTENTION_FLAGS.has(flag) ? "dp-flag dp-flag--attention" : "dp-flag"}>
          {FLAG_LABEL[flag] ?? flag}
        </span>
      ))}
    </span>
  );
}
