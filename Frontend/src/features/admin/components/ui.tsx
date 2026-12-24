"use client";

import type { ReactNode } from "react";
import { cn } from "@/shared/lib/utils";

/** Accessible on/off switch (role="switch"); the whole row is the click target in `SwitchRow`. */
export function Switch({ checked, onChange, disabled, label }: { checked: boolean; onChange: (next: boolean) => void; disabled?: boolean; label: string }) {
  return <button type="button" role="switch" aria-checked={checked} aria-label={label} disabled={disabled} onClick={() => onChange(!checked)} className="ad-switch"><span className="ad-switch__thumb" /></button>;
}

export function SwitchRow({ label, description, note, checked, onChange, disabled }: { label: string; description: string; note?: string; checked: boolean; onChange: (next: boolean) => void; disabled?: boolean }) {
  return <div className={cn("ad-switch-row", checked && "is-on", disabled && "is-disabled")} onClick={() => { if (!disabled) onChange(!checked); }}>
    <div className="min-w-0">
      <p className="ad-switch-row__label">{label}</p>
      <p className="ad-switch-row__desc">{description}</p>
      {note && <p className="ad-switch-row__note">{note}</p>}
    </div>
    <span onClick={(event) => event.stopPropagation()}><Switch checked={checked} onChange={onChange} disabled={disabled} label={label} /></span>
  </div>;
}

/** Segmented single-choice control: replaces small dropdowns for 2–4 options. */
export function Segmented<T extends string>({ value, options, onChange, label, disabled, size = "md", className }: {
  value: T; options: readonly { value: T; label: string; count?: number }[]; onChange: (value: T) => void; label: string; disabled?: boolean; size?: "sm" | "md"; className?: string;
}) {
  return <div role="radiogroup" aria-label={label} className={cn("ad-seg", size === "sm" && "ad-seg--sm", className)}>
    {options.map((option) => <button key={option.value} type="button" role="radio" aria-checked={value === option.value} disabled={disabled} onClick={() => onChange(option.value)} className="ad-seg__btn">
      {option.label}{option.count !== undefined && <span className="ad-seg__count">{option.count.toLocaleString("fa-IR")}</span>}
    </button>)}
  </div>;
}

export function Avatar({ text, tone = "mint" }: { text: string; tone?: "mint" | "violet" | "neutral" }) {
  return <span className={cn("ad-avatar", `ad-avatar--${tone}`)} aria-hidden="true">{text}</span>;
}

/** A field with a visible label above a native input; numeric inputs stay LTR. */
export function Field({ label, children, hint, className }: { label: string; children: ReactNode; hint?: string; className?: string }) {
  return <label className={cn("ad-field", className)}><span className="ad-field__label">{label}</span>{children}{hint && <span className="ad-field__hint">{hint}</span>}</label>;
}

export function Notice({ tone = "danger", children }: { tone?: "danger" | "ok" | "warn"; children: ReactNode }) {
  return <p role={tone === "ok" ? "status" : "alert"} className={cn("ad-notice", `ad-notice--${tone}`)}>{children}</p>;
}

/** Collapsible block for rarely-needed detail; keeps screens short. */
export function Disclosure({ title, children, defaultOpen = false, meta }: { title: string; children: ReactNode; defaultOpen?: boolean; meta?: ReactNode }) {
  return <details className="ad-disclosure" open={defaultOpen}><summary><span>{title}</span>{meta && <span className="ad-disclosure__meta">{meta}</span>}</summary><div className="ad-disclosure__body">{children}</div></details>;
}

export function PanelHeading({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return <div className="ad-panel-heading">
    <div className="min-w-0"><h2 className="ad-panel-heading__title">{title}</h2>{description && <p className="ad-panel-heading__desc">{description}</p>}</div>
    {actions && <div className="ad-panel-heading__actions">{actions}</div>}
  </div>;
}

export function EmptyHint({ children }: { children: ReactNode }) {
  return <div className="ad-empty">{children}</div>;
}
