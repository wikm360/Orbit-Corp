import { cn } from "@/shared/lib/utils";

import { FISCAL_MONTHS, fiscalMonthYear, toFa } from "../lib/format";

const PRESETS = [
  { label: "کل سال", from: 1, to: 12, hint: "مهر تا شهریور" },
  { label: "نیمهٔ اول", from: 1, to: 6, hint: "مهر تا اسفند" },
  { label: "نیمهٔ دوم", from: 7, to: 12, hint: "فروردین تا شهریور" },
];

/**
 * Twelve fiscal months in one strip. Click a start month, then an end month; presets cover the usual
 * reporting periods. While an anchor is pending the hint tells the user to pick the end month.
 */
export function PeriodPicker({
  fiscalYear,
  from,
  to,
  pickingEnd,
  onPick,
  onPreset,
}: {
  fiscalYear: number;
  from: number;
  to: number;
  pickingEnd: boolean;
  onPick: (month: number) => void;
  onPreset: (from: number, to: number) => void;
}) {
  const group = (firstMonth: number) => {
    const months = Array.from({ length: 6 }, (_, index) => firstMonth + index);
    const year = toFa(fiscalMonthYear(fiscalYear, firstMonth));
    return (
    <div className="bd-months__group" role="group" aria-label={`ماه‌های سال ${year}`}>
      <span className="bd-months__year">{year}</span>
      <div className="bd-months__row">
        {months.map((month) => {
          const inRange = month >= from && month <= to;
          const isEdge = month === from || month === to;
          return (
            <button
              key={month}
              type="button"
              aria-pressed={inRange}
              onClick={() => onPick(month)}
              className={cn("bd-month", inRange && "bd-month--in", isEdge && "bd-month--edge")}
            >
              {FISCAL_MONTHS[month - 1]}
            </button>
          );
        })}
      </div>
    </div>
    );
  };

  return (
    <section className="bd-toolbar" aria-label="بازهٔ گزارش">
      <div className="bd-toolbar__head">
        <p className="bd-toolbar__title">بازهٔ گزارش</p>
        <p className="bd-toolbar__hint" role="status">
          {pickingEnd ? "ماه پایان را بزنید…" : "ماه شروع و ماه پایان را بزنید"}
        </p>
        <div className="bd-chips" role="group" aria-label="بازه‌های آماده">
          {PRESETS.map((preset) => (
            <button
              key={preset.label}
              type="button"
              title={preset.hint}
              onClick={() => onPreset(preset.from, preset.to)}
              className={cn("bd-chip", preset.from === from && preset.to === to && !pickingEnd && "bd-chip--active")}
            >
              {preset.label}
            </button>
          ))}
        </div>
      </div>
      <div className="bd-months">
        {group(1)}
        {group(7)}
      </div>
    </section>
  );
}
