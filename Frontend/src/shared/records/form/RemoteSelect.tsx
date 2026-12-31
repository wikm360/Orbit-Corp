"use client";

import { Select } from "antd";
import { useEffect, useRef, useState } from "react";

export interface RemoteOption {
  value: string;
  label: string;
}

/** Searchable select that queries the server as the user types (the old plain <select> held 500 entries). */
export function RemoteSelect({ value, onChange, search, id, placeholder, initialOptions = [], disabled, invalid, "aria-label": ariaLabel }: { value: string | undefined; onChange: (value: string | undefined, option?: RemoteOption) => void; search: (text: string) => Promise<RemoteOption[]>; id?: string; placeholder?: string; initialOptions?: RemoteOption[]; disabled?: boolean; invalid?: boolean; "aria-label"?: string }) {
  const [options, setOptions] = useState<RemoteOption[]>(initialOptions);
  const [loading, setLoading] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  const sequence = useRef(0);
  const searchRef = useRef(search);
  useEffect(() => {
    searchRef.current = search;
  });

  function run(text: string) {
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(async () => {
      const id = ++sequence.current;
      setLoading(true);
      try {
        const result = await searchRef.current(text);
        if (id === sequence.current) setOptions(result);
      } catch {
        if (id === sequence.current) setOptions([]);
      } finally {
        if (id === sequence.current) setLoading(false);
      }
    }, 250);
  }

  // First batch without typing, so the list is not empty on open.
  useEffect(() => {
    const first = window.setTimeout(() => run(""), 0);
    return () => {
      window.clearTimeout(first);
      window.clearTimeout(timer.current);
    };
  }, []);

  return (
    <Select
      id={id}
      showSearch
      allowClear
      filterOption={false}
      value={value}
      disabled={disabled}
      status={invalid ? "error" : undefined}
      placeholder={placeholder}
      aria-label={ariaLabel}
      loading={loading}
      options={options}
      notFoundContent={loading ? "در حال جست‌وجو…" : "موردی پیدا نشد"}
      onSearch={run}
      onChange={(next, option) => onChange(next, Array.isArray(option) ? undefined : (option as RemoteOption | undefined))}
      className="to-select"
      style={{ width: "100%" }}
    />
  );
}
