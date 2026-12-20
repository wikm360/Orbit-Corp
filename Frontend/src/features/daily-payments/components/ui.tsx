"use client";

/** پوسته‌ی دیالوگ و چند تکه‌ی مشترک صفحه‌ی پرداختی‌های روزانه — استایل‌ها با توکن‌های تم در daily-payments.css. */

import { ReactNode, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";

import { StatusPill } from "@/shared/ui";

import { ATTENTION_FLAGS, BATCH_STATUS_LABEL, FLAG_LABEL, MATCH_SOURCE_LABEL, visibleFlags } from "../lib/format";

export function Dialog({ title, onClose, children, wide }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  // Portal روی body: اگر داخل canvas بماند، stacking context پوسته (z-[1]) زیر سایدبار (z-20) می‌ماند
  // و اسکریم تیره هرگز روی سایدبار نمی‌افتد. mounted = false روی سرور و تا بعد از hydration.
  const mounted = useSyncExternalStore(
    () => () => {},
    () => true,
    () => false
  );
  if (!mounted) return null;
  return createPortal(
    <div className="dp-dialog" role="dialog" aria-modal="true" aria-label={title}>
      <div className={wide ? "dp-dialog__panel dp-dialog__panel--wide" : "dp-dialog__panel"}>
        <div className="dp-dialog__head">
          <h2 className="dp-dialog__title">{title}</h2>
          <button type="button" onClick={onClose} className="dp-dialog__close" aria-label="بستن">
            ✕
          </button>
        </div>
        {children}
      </div>
    </div>,
    document.body
  );
}

export function StatusChip({ status }: { status: string }) {
  const tone = status === "ready" ? "mint" : status === "failed" ? "danger" : status === "processing" ? "violet" : "neutral";
  return <StatusPill tone={tone}>{BATCH_STATUS_LABEL[status] ?? status}</StatusPill>;
}

export function MatchChip({ source, confirmed }: { source: string | null; confirmed?: boolean }) {
  if (!source) {
    // هنوز پیش‌نمایشی اجرا نشده — نه «ناشناس»، فقط خالی
    return <span className="dp-empty-cell">—</span>;
  }
  if (source === "unmatched") {
    return <StatusPill tone="danger">ناشناس</StatusPill>;
  }
  const tone = source === "manual" || source === "alias" || source === "exact" ? "mint" : "violet";
  return (
    <StatusPill tone={tone}>
      {MATCH_SOURCE_LABEL[source] ?? source}
      {confirmed ? " ✓" : source === "llm" ? " ⏳" : ""}
    </StatusPill>
  );
}

/** پرچم‌های «نیازمند اقدام» پررنگ (danger)، پرچم‌های اطلاعاتی کم‌رنگ. */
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

export const inputClass = "dp-input";
export const labelClass = "dp-label";
