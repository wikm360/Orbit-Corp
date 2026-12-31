"use client";

import { Checkbox, Dropdown, Input } from "antd";
import type { MenuProps } from "antd";
import { Columns3, Download, Plus, Search, Upload, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/shared/components/ui/Button";

import type { ListQuery } from "@/shared/records/hooks/useListQuery";
import { toFa } from "@/shared/records/lib/format";

export interface ChipDef {
  /** API parameter names this chip stands for (a range uses two). */
  keys: string[];
  label: string;
  format?: (filters: Record<string, string>) => string;
}

function ChipRow({ defs, query, sortLabels }: { defs: ChipDef[]; query: ListQuery; sortLabels: Record<string, string> }) {
  const active = defs.filter((def) => def.keys.some((key) => query.filters[key]));
  if (active.length === 0 && query.sort.length === 0) return null;
  return (
    <div className="to-chips" role="list" aria-label="فیلترها و مرتب‌سازی فعال">
      {active.map((def) => (
        <span key={def.keys.join("|")} role="listitem" className="to-chip">
          <span className="to-chip__label">{def.label}:</span>
          <span className="to-chip__value">{def.format ? def.format(query.filters) : query.filters[def.keys[0]!]}</span>
          <button type="button" className="to-chip__remove" onClick={() => query.clearFilters(def.keys)} aria-label={`حذف فیلتر ${def.label}`}>
            <X className="h-3 w-3" aria-hidden="true" />
          </button>
        </span>
      ))}
      {active.length > 0 && <button type="button" className="to-chips__clear" onClick={() => query.clearFilters()}>پاک کردن همه</button>}
      {query.sort.map((item, index) => {
        const label = sortLabels[item.orderBy] ?? item.orderBy;
        return (
          <span key={`sort-${item.orderBy}`} role="listitem" className="to-chip to-chip--sort">
            <span className="to-chip__label">{query.sort.length > 1 ? `مرتب‌سازی ${toFa(String(index + 1))}:` : "مرتب‌سازی:"}</span>
            <span className="to-chip__value">{label} {item.order === "asc" ? "↑" : "↓"}</span>
            <button type="button" className="to-chip__remove" onClick={() => query.clearSort(item.orderBy)} aria-label={`حذف مرتب‌سازی ${label}`}>
              <X className="h-3 w-3" aria-hidden="true" />
            </button>
          </span>
        );
      })}
    </div>
  );
}

/** Debounced search box bound to one API parameter (default `q`). */
export function SearchBox({ query, placeholder, param = "q" }: { query: ListQuery; placeholder: string; param?: string }) {
  const external = query.filters[param] ?? "";
  const [draft, setDraft] = useState(external);
  const lastSent = useRef(external);

  // Reflect external changes (chips, «clear all», URL load) into the box.
  useEffect(() => {
    if (external !== lastSent.current) {
      lastSent.current = external;
      const timer = window.setTimeout(() => setDraft(external), 0);
      return () => window.clearTimeout(timer);
    }
  }, [external]);

  useEffect(() => {
    if (draft.trim() === lastSent.current) return;
    const timer = window.setTimeout(() => {
      lastSent.current = draft.trim();
      query.setFilter(param, draft.trim() || undefined);
    }, 350);
    return () => window.clearTimeout(timer);
  }, [draft, param, query]);

  return (
    <Input
      className="to-search"
      allowClear
      value={draft}
      onChange={(event) => setDraft(event.target.value)}
      placeholder={placeholder}
      aria-label={placeholder}
      prefix={<Search className="h-4 w-4 text-[var(--text-muted)]" aria-hidden="true" />}
    />
  );
}

export interface ColumnChoice {
  key: string;
  label: string;
}

export interface MenuAction {
  key: string;
  label: string;
  onClick: () => void;
  group?: "import" | "export";
}

interface ListToolbarProps {
  query: ListQuery;
  searchPlaceholder: string;
  chips: ChipDef[];
  /** Column titles for the active-sort chips, keyed by the API's `order_by` value. */
  sortLabels?: Record<string, string>;
  primary?: { label: string; onClick: () => void };
  /** Import / export entries of the «بیشتر» menu. */
  actions?: MenuAction[];
  columns?: { choices: ColumnChoice[]; visible: string[]; onChange: (next: string[]) => void; onReset: () => void };
  /** Extra controls placed after the search box (quick filters, …). */
  children?: React.ReactNode;
}

export function ListToolbar({ query, searchPlaceholder, chips, sortLabels = {}, primary, actions = [], columns, children }: ListToolbarProps) {
  const imports = actions.filter((action) => action.group === "import");
  const exports = actions.filter((action) => action.group === "export");
  const menu: MenuProps["items"] = [
    ...imports.map((action) => ({ key: action.key, label: action.label, icon: <Upload className="h-4 w-4" aria-hidden="true" /> })),
    ...(imports.length && exports.length ? [{ type: "divider" as const, key: "d" }] : []),
    ...exports.map((action) => ({ key: action.key, label: action.label, icon: <Download className="h-4 w-4" aria-hidden="true" /> })),
  ];

  return (
    <div className="to-toolbar">
      <div className="to-toolbar__row">
        <SearchBox query={query} placeholder={searchPlaceholder} />
        {children}
        <span className="to-toolbar__spacer" />
        {columns && (
          <Dropdown
            trigger={["click"]}
            popupRender={() => (
              <div className="to-columns-panel">
                <Checkbox.Group
                  className="to-columns-panel__list"
                  value={columns.visible}
                  onChange={(next) => columns.onChange(next as string[])}
                  options={columns.choices.map((choice) => ({ value: choice.key, label: choice.label }))}
                />
                <Button size="sm" variant="ghost" onClick={columns.onReset}>پیش‌فرض</Button>
              </div>
            )}
          >
            <Button variant="secondary" size="md" aria-label="انتخاب ستون‌ها" title="انتخاب ستون‌ها"><Columns3 className="h-4 w-4" aria-hidden="true" /><span className="to-toolbar__btn-text">ستون‌ها</span></Button>
          </Dropdown>
        )}
        {menu.length > 0 && (
          <Dropdown
            trigger={["click"]}
            menu={{ items: menu, onClick: ({ key }) => actions.find((action) => action.key === key)?.onClick() }}
          >
            <Button variant="secondary" size="md">ورود / خروجی</Button>
          </Dropdown>
        )}
        {primary && (
          <Button size="md" onClick={primary.onClick}><Plus className="h-4 w-4" aria-hidden="true" />{primary.label}</Button>
        )}
      </div>
      <ChipRow defs={chips} query={query} sortLabels={sortLabels} />
    </div>
  );
}
