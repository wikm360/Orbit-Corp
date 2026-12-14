"use client";

import { Select as AntSelect } from "antd";
import type { SelectProps as AntSelectProps } from "antd";

import { cn } from "@/shared/lib/utils";

export interface SelectOption {
  value: string;
  label: string;
  description?: string | null;
  disabled?: boolean;
}

interface SelectProps extends Pick<
  AntSelectProps,
  "autoFocus" | "aria-label" | "aria-labelledby" | "aria-describedby"
> {
  id?: string;
  value: string;
  options: readonly SelectOption[];
  onValueChange: (value: string) => void;
  className?: string;
  disabled?: boolean;
  required?: boolean;
  name?: string;
  placeholder?: string;
  emptyLabel?: string;
  searchPlaceholder?: string;
  searchable?: boolean;
  size?: "sm" | "md";
}

function normalize(value: string) {
  return value.trim().toLocaleLowerCase("fa-IR");
}

export function Select({
  id,
  value,
  options,
  onValueChange,
  className,
  disabled = false,
  required = false,
  name,
  placeholder = "انتخاب کنید",
  emptyLabel = "گزینه‌ای پیدا نشد",
  searchPlaceholder = "جست‌وجو…",
  searchable: searchableProp,
  size = "md",
  ...ariaProps
}: SelectProps) {
  const searchable = searchableProp ?? options.length > 7;
  const antOptions = options.map((option) => ({
    ...option,
    title: option.description ?? option.label,
  }));

  return (
    <div className="min-w-0">
      {name && <input type="hidden" name={name} value={value} />}
      <AntSelect
      id={id}
      value={value || undefined}
      options={antOptions}
      onChange={(nextValue: string) => onValueChange(nextValue)}
      disabled={disabled}
      aria-required={required || undefined}
      placeholder={placeholder}
      notFoundContent={emptyLabel}
      title={searchable ? searchPlaceholder : undefined}
      showSearch={searchable}
      virtual={false}
      getPopupContainer={(trigger) => trigger.parentElement?.parentElement ?? document.body}
      filterOption={(input, option) => normalize(String(option?.label ?? "") + " " + String(option?.description ?? "")).includes(normalize(input))}
      optionRender={(option) => {
        const data = option.data as SelectOption;
        return (
          <div className="orbit-select-option">
            <span>{data.label}</span>
            {data.description && <span className="orbit-select-option__description">{data.description}</span>}
          </div>
        );
      }}
      size={size === "sm" ? "small" : "middle"}
      className={cn("orbit-select", className)}
      aria-label={ariaProps["aria-label"]}
      aria-labelledby={ariaProps["aria-labelledby"]}
      aria-describedby={ariaProps["aria-describedby"]}
      autoFocus={ariaProps.autoFocus}
      style={{ width: "100%" }}
    />
    </div>
  );
}
