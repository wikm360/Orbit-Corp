"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";

import { JALALI_MONTHS, JALALI_WEEKDAYS, formatJalali, monthLength, parseJalali, todayJalali, weekdayIndex } from "@/shared/records/lib/jalali";
import { toFa } from "@/shared/records/lib/format";

/** Month grid for the shamsi date input (weeks start on Saturday; Friday is highlighted). */
export function JalaliCalendar({ value, onPick, onClear }: { value: string; onPick: (value: string) => void; onClear: () => void }) {
  const today = todayJalali();
  const selected = parseJalali(value);
  const [view, setView] = useState(() => ({ year: (selected ?? today).year, month: (selected ?? today).month }));

  function shift(months: number) {
    setView((current) => {
      const index = current.year * 12 + (current.month - 1) + months;
      return { year: Math.floor(index / 12), month: (index % 12) + 1 };
    });
  }

  const leading = weekdayIndex(view.year, view.month, 1);
  const days = monthLength(view.year, view.month);
  const cells: (number | null)[] = [...Array<null>(leading).fill(null), ...Array.from({ length: days }, (_, i) => i + 1)];

  return (
    <div className="to-cal" role="dialog" aria-label="انتخاب تاریخ">
      <div className="to-cal__head">
        <button type="button" className="to-cal__nav" onClick={() => shift(-12)} aria-label="سال قبل" title="سال قبل">«</button>
        <button type="button" className="to-cal__nav" onClick={() => shift(-1)} aria-label="ماه قبل"><ChevronRight className="h-4 w-4" aria-hidden="true" /></button>
        <strong className="to-cal__title">{JALALI_MONTHS[view.month - 1]} {toFa(String(view.year))}</strong>
        <button type="button" className="to-cal__nav" onClick={() => shift(1)} aria-label="ماه بعد"><ChevronLeft className="h-4 w-4" aria-hidden="true" /></button>
        <button type="button" className="to-cal__nav" onClick={() => shift(12)} aria-label="سال بعد" title="سال بعد">»</button>
      </div>
      <div className="to-cal__grid" role="grid">
        {JALALI_WEEKDAYS.map((day, index) => (
          <span key={day} className="to-cal__weekday" data-holiday={index === 6}>{day}</span>
        ))}
        {cells.map((day, index) => {
          if (day === null) return <span key={`gap-${index}`} />;
          const isSelected = selected?.year === view.year && selected.month === view.month && selected.day === day;
          const isToday = today.year === view.year && today.month === view.month && today.day === day;
          return (
            <button
              key={day}
              type="button"
              className="to-cal__day"
              data-selected={isSelected || undefined}
              data-today={isToday || undefined}
              data-holiday={(leading + day - 1) % 7 === 6 || undefined}
              aria-pressed={isSelected}
              onClick={() => onPick(formatJalali(view.year, view.month, day))}
            >
              {toFa(String(day))}
            </button>
          );
        })}
      </div>
      <div className="to-cal__foot">
        <button type="button" className="to-cal__link" onClick={() => onPick(formatJalali(today.year, today.month, today.day))}>امروز</button>
        <button type="button" className="to-cal__link" onClick={onClear}>پاک کردن</button>
      </div>
    </div>
  );
}
