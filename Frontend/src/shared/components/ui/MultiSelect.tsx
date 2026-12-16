"use client";

import { Select as AntSelect } from "antd";
import type { SelectProps as AntSelectProps } from "antd";

import { cn } from "@/shared/lib/utils";

export interface MultiSelectOption {
  value: string;
  label: string;
  description?: string | null;
  disabled?: boolean;
}

interface MultiSelectProps extends Pick<
  AntSelectProps,
  "autoFocus" | "aria-label" | "aria-labelledby" | "aria-describedby"
> {
  id?: string;
  name?: string;
  values: readonly string[];
  options: readonly MultiSelectOption[];
  onToggle: (value: string, checked: boolean) => void;
  className?: string;
  disabled?: boolean;
  placeholder?: string;
  emptyLabel?: string;
  searchPlaceholder?: string;
  searchable?: boolean;
  size?: "sm" | "md";
}

function normalize(value: string) {
  return value.trim().toLocaleLowerCase("fa-IR");
}

export function MultiSelect({
  id,
  name,
  values,
  options,
  onToggle,
  className,
  disabled = false,
  placeholder = "انتخاب گزینه‌ها",
  emptyLabel = "گزینه‌ای پیدا نشد",
  searchPlaceholder = "جست‌وجو…",
  searchable: searchableProp,
  size = "md",
  ...ariaProps
}: MultiSelectProps) {
  const searchable = searchableProp ?? options.length > 7;
  const antOptions = options.map((option) => ({
    ...option,
    title: option.description ?? option.label,
  }));

  function handleChange(nextValues: string[]) {
    const next = new Set(nextValues);
    const previous = new Set(values);
    for (const option of options) {
      const wasSelected = previous.has(option.value);
      const isSelected = next.has(option.value);
      if (wasSelected !== isSelected && !option.disabled) onToggle(option.value, isSelected);
    }
  }

  return (
    <div className="min-w-0">
      {name && values.map((value) => <input type="hidden" key={value} name={name} value={value} />)}
      <AntSelect
      id={id}
      mode="multiple"
      value={[...values]}
      options={antOptions}
      onChange={handleChange}
      disabled={disabled}
      placeholder={placeholder}
      notFoundContent={emptyLabel}
      title={searchable ? searchPlaceholder : undefined}
      showSearch={searchable}
      filterOption={(input, option) => normalize(String(option?.label ?? "") + " " + String(option?.description ?? "")).includes(normalize(input))}
      optionRender={(option) => {
        const data = option.data as MultiSelectOption;
        return (
          <div className="orbit-select-option">
            <span>{data.label}</span>
            {data.description && <span className="orbit-select-option__description">{data.description}</span>}
          </div>
        );
      }}
      maxTagCount="responsive"
      size={size === "sm" ? "small" : "middle"}
      className={cn("orbit-select orbit-multi-select", className)}
      aria-label={ariaProps["aria-label"]}
      aria-labelledby={ariaProps["aria-labelledby"]}
      aria-describedby={ariaProps["aria-describedby"]}
      autoFocus={ariaProps.autoFocus}
      style={{ width: "100%" }}
    />
    </div>
  );
}
