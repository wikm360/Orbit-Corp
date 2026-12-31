"use client";

import { Input, Popover } from "antd";
import { CalendarDays } from "lucide-react";
import { useId, useState } from "react";

import { fromFa } from "@/shared/records/lib/format";
import { parseJalali } from "@/shared/records/lib/jalali";
import { JalaliCalendar } from "@/shared/records/form/JalaliCalendar";

/** Keep only digits and slashes (Persian digits accepted) and add the separators while the user types. */
function mask(previous: string, typed: string): string {
  let next = fromFa(typed).replace(/[^\d/]/g, "").slice(0, 10);
  if (next.length > previous.length && (/^\d{4}$/.test(next) || /^\d{4}\/\d{1,2}$/.test(next) && next.split("/")[1]!.length === 2)) next += "/";
  return next;
}

/** Zero-pad a complete, valid date; leave anything else as typed. */
function tidy(value: string): string {
  const parsed = parseJalali(value);
  return parsed ? `${parsed.year}/${String(parsed.month).padStart(2, "0")}/${String(parsed.day).padStart(2, "0")}` : value;
}

/** Shamsi date field (`YYYY/MM/DD`): typed with auto separators, or picked from a calendar popover. */
export function JalaliDateInput({ value, onChange, id, placeholder = "1404/01/01", disabled, invalid, "aria-label": ariaLabel }: { value: string | null | undefined; onChange: (value: string) => void; id?: string; placeholder?: string; disabled?: boolean; invalid?: boolean; "aria-label"?: string }) {
  const generated = useId();
  const [open, setOpen] = useState(false);
  const text = value ?? "";
  const malformed = text !== "" && !parseJalali(text);

  return (
    <Popover
      open={open && !disabled}
      onOpenChange={setOpen}
      trigger="click"
      placement="bottom"
      arrow={false}
      destroyOnHidden
      getPopupContainer={(node) => node.parentElement ?? document.body}
      overlayClassName="to-cal-popover"
      content={<JalaliCalendar value={text} onPick={(picked) => { onChange(picked); setOpen(false); }} onClear={() => { onChange(""); setOpen(false); }} />}
    >
      <Input
        id={id ?? generated}
        dir="ltr"
        className="to-date"
        value={text}
        disabled={disabled}
        placeholder={placeholder}
        aria-label={ariaLabel}
        inputMode="numeric"
        status={invalid || malformed ? "error" : undefined}
        onChange={(event) => onChange(mask(text, event.target.value))}
        onBlur={() => onChange(tidy(text))}
        onKeyDown={(event) => event.key === "Escape" && setOpen(false)}
        suffix={<CalendarDays className="h-4 w-4 text-[var(--text-muted)]" aria-hidden="true" />}
      />
    </Popover>
  );
}
