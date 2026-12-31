"use client";

/** AntD table wired to a `ListQuery`: sort, pagination and the empty/error states are server-driven. */

import { Table } from "antd";
import type { TableProps } from "antd";
import type { ColumnsType } from "antd/es/table";
import type { ReactNode } from "react";

import { Button } from "@/shared/components/ui/Button";

import type { ListQuery } from "@/shared/records/hooks/useListQuery";
import { toFa } from "@/shared/records/lib/format";

const INTERACTIVE = "a, button, input, label, .ant-checkbox-wrapper, .ant-dropdown, .ant-select, .ant-picker";

interface ServerTableProps<T extends object> {
  columns: ColumnsType<T>;
  rows: T[];
  total: number;
  loading: boolean;
  error?: string | null;
  onRetry?: () => void;
  query: ListQuery;
  rowKey: (row: T) => string;
  onRowClick?: (row: T) => void;
  rowSelection?: TableProps<T>["rowSelection"];
  expandable?: TableProps<T>["expandable"];
  /** Shown when the table is empty and no filter is active. */
  empty: ReactNode;
  /** Minimum table width before it scrolls horizontally. */
  minWidth?: number;
  rowClassName?: (row: T) => string;
}

export function ServerTable<T extends object>({ columns, rows, total, loading, error, onRetry, query, rowKey, onRowClick, rowSelection, expandable, empty, minWidth = 960, rowClassName }: ServerTableProps<T>) {
  // While the very first page is loading the table body stays blank; the spinner overlay says «loading».
  const emptyText = loading && rows.length === 0 && !error ? (
    <div className="to-empty to-empty--loading" aria-hidden="true" />
  ) : error ? (
    <div className="to-empty">
      <p className="to-empty__title" data-tone="error">{error}</p>
      {onRetry && <Button variant="secondary" size="sm" onClick={onRetry}>تلاش دوباره</Button>}
    </div>
  ) : query.activeFilterCount > 0 ? (
    <div className="to-empty">
      <p className="to-empty__title">نتیجه‌ای با این فیلترها پیدا نشد.</p>
      <Button variant="secondary" size="sm" onClick={() => query.clearFilters()}>پاک کردن فیلترها</Button>
    </div>
  ) : (
    empty
  );

  return (
    <div className="to-table" data-loading={loading || undefined}>
      <Table<T>
        size="middle"
        rowKey={rowKey}
        columns={columns}
        dataSource={rows}
        loading={loading}
        rowSelection={rowSelection}
        expandable={expandable}
        locale={{ emptyText }}
        scroll={{ x: minWidth }}
        sticky={{ getContainer: () => (document.querySelector(".app-shell-scroll") as HTMLElement | null) ?? window }}
        pagination={{
          current: query.page,
          pageSize: query.pageSize,
          total,
          showSizeChanger: true,
          pageSizeOptions: [25, 50, 100],
          showTotal: (count) => `${toFa(count.toLocaleString("en-US"))} رکورد`,
          hideOnSinglePage: total <= 25,
          size: "small",
        }}
        rowClassName={(row) => `${onRowClick ? "to-row-click" : ""} ${rowClassName?.(row) ?? ""}`.trim()}
        onRow={onRowClick ? (row) => ({
          onClick: (event) => {
            if ((event.target as HTMLElement).closest(INTERACTIVE)) return;
            onRowClick(row);
          },
        }) : undefined}
        onChange={(pagination, _filters, sorter, extra) => {
          if (extra.action === "paginate") query.setPage(pagination.current ?? 1, pagination.pageSize);
          if (extra.action === "sort") {
            // AntD hands back every sorted column in priority order; clicking cycles a column ascending → descending → off.
            const list = (Array.isArray(sorter) ? sorter : [sorter]).filter((item) => item?.order && (item.columnKey ?? item.field));
            query.setSort(list.map((item) => ({ orderBy: String(item.columnKey ?? item.field), order: item.order === "ascend" ? ("asc" as const) : ("desc" as const) })));
          }
        }}
      />
    </div>
  );
}

/** Column props for a server-sorted column: `key` is the API's `order_by` value. */
export function sortable(query: ListQuery, key: string) {
  const index = query.sort.findIndex((item) => item.orderBy === key);
  const active = index >= 0 ? query.sort[index] : undefined;
  return {
    key,
    // Several columns can be sorted at once: sorted ones keep their click order, a newly sorted column goes last.
    sorter: { multiple: active ? 100 - index : 1 },
    sortOrder: active ? ((active.order === "asc" ? "ascend" : "descend") as "ascend" | "descend") : null,
  };
}
