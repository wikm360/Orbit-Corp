"use client";

import { Select } from "antd";
import { useState } from "react";

import { useToast } from "@/shared/records/hooks/useToast";

const NEW = "__new__";

/** Pick from the list, or type a name that is not there and add it on the spot. */
export function CreatableSelect({ id, value, options, onChange, onCreate, placeholder, disabled, invalid }: { id?: string; value: string | undefined; options: { value: string; label: string }[]; onChange: (value: string | undefined) => void; onCreate?: (name: string) => Promise<string>; placeholder: string; disabled?: boolean; invalid?: boolean }) {
  const toast = useToast();
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const name = search.trim();
  const needle = name.toLocaleLowerCase("fa-IR");
  const matches = options.filter((option) => !needle || option.label.toLocaleLowerCase("fa-IR").includes(needle));
  const creatable = onCreate && name && !options.some((option) => option.label.trim() === name);

  async function pick(next: string | undefined) {
    setSearch("");
    if (next !== NEW) return onChange(next);
    setBusy(true);
    try {
      onChange(await onCreate!(name));
    } catch (caught) {
      toast.error(caught, "ثبت نشد");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Select
      id={id}
      showSearch
      allowClear
      filterOption={false}
      searchValue={search}
      onSearch={setSearch}
      value={value ?? null} // `undefined` would make AntD keep the «add» entry selected on failure
      loading={busy}
      disabled={disabled}
      status={invalid ? "error" : undefined}
      placeholder={placeholder}
      options={creatable ? [...matches, { value: NEW, label: `＋ افزودن «${name}»` }] : matches}
      notFoundContent="موردی پیدا نشد"
      onChange={(next) => void pick(next)}
      style={{ width: "100%" }}
    />
  );
}
