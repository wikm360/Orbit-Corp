"use client";

import { Table } from "antd";
import type { TableProps } from "antd";

import { cn } from "@/shared/lib/utils";

export function DataTable<RecordType extends object>({
  className,
  ...props
}: TableProps<RecordType>) {
  return (
    <div className={cn("orbit-data-table", className)}>
      <Table<RecordType> size="small" pagination={false} {...props} />
    </div>
  );
}
