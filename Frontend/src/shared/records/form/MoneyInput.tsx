"use client";

import { Input } from "antd";
import { useId } from "react";

import { formatRialSummary, fromFa } from "@/shared/records/lib/format";

/** Normalise typed text to a plain numeric string: digits (Persian accepted) and at most one decimal point. */
export function cleanMoney(raw: string): string {
  const ascii = fromFa(raw).replace(/[,٬\s]/g, "").replace(/[^\d.]/g, "");
  const [integer = "", ...rest] = ascii.split(".");
  return rest.length ? `${integer}.${rest.join("").slice(0, 2)}` : integer;
}

function group(value: string): string {
  if (!value) return "";
  const [integer = "", fraction] = value.split(".");
  const grouped = integer.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return fraction !== undefined ? `${grouped}.${fraction}` : grouped;
}

/** Amount input with thousands separators; `value` / `onChange` carry the raw numeric string the API expects. */
export function MoneyInput({
  value,
  onChange,
  id,
  placeholder,
  disabled,
  invalid,
  showWords = true,
  "aria-label": ariaLabel,
}: {
  value: string | null | undefined;
  onChange: (value: string) => void;
  id?: string;
  placeholder?: string;
  disabled?: boolean;
  invalid?: boolean;
  /** Show the complete grouped Rial amount under the field to help catch zero-entry mistakes. */
  showWords?: boolean;
  "aria-label"?: string;
}) {
  const generated = useId();
  const raw = value ? String(value).replace(/\.00$/, "") : "";
  const numeric = Number(raw);
  const echo = showWords && raw && !Number.isNaN(numeric) && Math.abs(numeric) >= 1e6 ? formatRialSummary(numeric).display : null;
  return (
    <div className="to-money">
      <Input
        id={id ?? generated}
        className="to-money__input"
        dir="ltr"
        inputMode="decimal"
        value={group(raw)}
        status={invalid ? "error" : undefined}
        disabled={disabled}
        placeholder={placeholder}
        aria-label={ariaLabel}
        onChange={(event) => onChange(cleanMoney(event.target.value))}
        suffix={<span className="to-money__unit">ریال</span>}
      />
      {echo && <span className="to-money__echo" aria-live="polite">≈ {echo}</span>}
    </div>
  );
}
