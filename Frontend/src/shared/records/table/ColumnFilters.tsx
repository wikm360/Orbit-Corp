"use client";

/**
 * Header-filter panels for AntD table columns. Filter values live in the screen's `useListQuery`, not in AntD:
 * each helper returns the column props (`filterDropdown`, `filteredValue`) for one API parameter (or pair).
 */

import { Checkbox, Input, Radio } from "antd";
import type { ColumnType } from "antd/es/table";
import { useMemo, useState } from "react";

import { Button } from "@/shared/components/ui/Button";

import { fromFa } from "@/shared/records/lib/format";
import { JalaliDateInput } from "@/shared/records/form/JalaliDateInput";
import { MoneyInput } from "@/shared/records/form/MoneyInput";
import type { ListQuery } from "@/shared/records/hooks/useListQuery";

type FilterProps = Pick<ColumnType<never>, "filterDropdown" | "filteredValue">;

interface PanelFrameProps {
  onApply: () => void;
  onClear: () => void;
  canClear: boolean;
  children: React.ReactNode;
}

function PanelFrame({ onApply, onClear, canClear, children }: PanelFrameProps) {
  return (
    <div className="to-filter-panel" onKeyDown={(event) => event.key === "Enter" && onApply()}>
      {children}
      <div className="to-filter-panel__actions">
        <Button size="sm" onClick={onApply}>اعمال</Button>
        <Button size="sm" variant="ghost" onClick={onClear} disabled={!canClear}>پاک کردن</Button>
      </div>
    </div>
  );
}

/** Contains-text filter; when `suggestions` are given (facets) matching values are offered as quick picks. */
function TextPanel({ value, suggestions, placeholder, onApply, close }: { value: string; suggestions?: string[]; placeholder: string; onApply: (value: string | undefined) => void; close: () => void }) {
  const [draft, setDraft] = useState(value);
  const matches = useMemo(() => {
    if (!suggestions) return [];
    const needle = draft.trim().toLocaleLowerCase("fa-IR");
    return suggestions.filter((item) => !needle || item.toLocaleLowerCase("fa-IR").includes(needle)).slice(0, 40);
  }, [suggestions, draft]);
  const apply = (next: string) => {
    onApply(next.trim() || undefined);
    close();
  };
  return (
    <PanelFrame onApply={() => apply(draft)} onClear={() => apply("")} canClear={Boolean(value || draft)}>
      <Input autoFocus allowClear value={draft} onChange={(event) => setDraft(event.target.value)} placeholder={placeholder} aria-label={placeholder} />
      {matches.length > 0 && (
        <ul className="to-filter-panel__list" role="listbox" aria-label="مقدارهای موجود">
          {matches.map((item) => (
            <li key={item}>
              <button type="button" className="to-filter-panel__option" data-active={item === value} onClick={() => apply(item)}>
                {item}
              </button>
            </li>
          ))}
        </ul>
      )}
    </PanelFrame>
  );
}

function ChoicePanel({ value, options, multiple, onApply, close }: { value: string; options: { value: string; label: string }[]; multiple: boolean; onApply: (value: string | undefined) => void; close: () => void }) {
  const [draft, setDraft] = useState<string[]>(value ? value.split(",") : []);
  const apply = (next: string[]) => {
    onApply(next.length ? next.join(",") : undefined);
    close();
  };
  return (
    <PanelFrame onApply={() => apply(draft)} onClear={() => apply([])} canClear={Boolean(value || draft.length)}>
      {multiple ? (
        <Checkbox.Group className="to-filter-panel__choices" value={draft} onChange={(next) => setDraft(next as string[])} options={options} />
      ) : (
        <Radio.Group className="to-filter-panel__choices" value={draft[0] ?? ""} onChange={(event) => setDraft(event.target.value ? [event.target.value] : [])}>
          {options.map((option) => (
            <Radio key={option.value} value={option.value}>{option.label}</Radio>
          ))}
        </Radio.Group>
      )}
    </PanelFrame>
  );
}

function RangePanel({ min, max, kind, onApply, close }: { min: string; max: string; kind: "amount" | "date"; onApply: (min: string | undefined, max: string | undefined) => void; close: () => void }) {
  const [from, setFrom] = useState(min);
  const [to, setTo] = useState(max);
  const apply = (nextFrom: string, nextTo: string) => {
    onApply(nextFrom || undefined, nextTo || undefined);
    close();
  };
  return (
    <PanelFrame onApply={() => apply(from, to)} onClear={() => apply("", "")} canClear={Boolean(min || max || from || to)}>
      <div className="to-filter-panel__range">
        {kind === "amount" ? (
          <>
            <MoneyInput value={from} onChange={setFrom} placeholder="از مبلغ" aria-label="حداقل مبلغ" showWords={false} />
            <MoneyInput value={to} onChange={setTo} placeholder="تا مبلغ" aria-label="حداکثر مبلغ" showWords={false} />
          </>
        ) : (
          <>
            <JalaliDateInput value={from} onChange={setFrom} placeholder="از تاریخ" aria-label="از تاریخ" />
            <JalaliDateInput value={to} onChange={setTo} placeholder="تا تاریخ" aria-label="تا تاریخ" />
          </>
        )}
      </div>
    </PanelFrame>
  );
}

export function textFilter(query: ListQuery, key: string, label: string, suggestions?: string[]): FilterProps {
  const value = query.filters[key] ?? "";
  return {
    filteredValue: value ? [value] : null,
    filterDropdown: ({ close }) => (
      <TextPanel key={value} value={value} suggestions={suggestions} placeholder={`${label}…`} onApply={(next) => query.setFilter(key, next)} close={() => close()} />
    ),
  };
}

export function choiceFilter(query: ListQuery, key: string, options: { value: string; label: string }[], multiple = false): FilterProps {
  const value = query.filters[key] ?? "";
  return {
    filteredValue: value ? value.split(",") : null,
    filterDropdown: ({ close }) => <ChoicePanel key={value} value={value} options={options} multiple={multiple} onApply={(next) => query.setFilter(key, next)} close={() => close()} />,
  };
}

export function rangeFilter(query: ListQuery, minKey: string, maxKey: string, kind: "amount" | "date"): FilterProps {
  const min = query.filters[minKey] ?? "";
  const max = query.filters[maxKey] ?? "";
  return {
    filteredValue: min || max ? [min, max] : null,
    filterDropdown: ({ close }) => (
      <RangePanel key={`${min}|${max}`} min={min} max={max} kind={kind} onApply={(a, b) => query.setFilters({ [minKey]: a ? fromFa(a) : undefined, [maxKey]: b ? fromFa(b) : undefined })} close={() => close()} />
    ),
  };
}
