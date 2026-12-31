"use client";

import { Input } from "antd";

import { fromFa } from "@/shared/records/lib/format";

/** Digits (Persian accepted, `٫` or `.` as decimal mark) with up to 3 decimals, grouped by thousands. */
export function QuantityInput({ value, onChange, unit, id, invalid, disabled, "aria-label": ariaLabel }: { value: string; onChange: (value: string) => void; unit?: string; id?: string; invalid?: boolean; disabled?: boolean; "aria-label"?: string }) {
  const [integer = "", fraction] = value.split(".");
  const shown = integer.replace(/\B(?=(\d{3})+(?!\d))/g, ",") + (fraction !== undefined ? `.${fraction}` : "");
  return (
    <Input
      id={id}
      dir="ltr"
      inputMode="decimal"
      value={shown}
      disabled={disabled}
      status={invalid ? "error" : undefined}
      aria-label={ariaLabel}
      suffix={unit ? <span className="to-money__unit">{unit}</span> : undefined}
      onChange={(event) => {
        const ascii = fromFa(event.target.value).replace(/٫/g, ".").replace(/[^\d.]/g, "");
        const [head = "", ...rest] = ascii.split(".");
        onChange(rest.length ? `${head}.${rest.join("").slice(0, 3)}` : head);
      }}
    />
  );
}
