"use client";

import { Skeleton } from "antd";

export function ListSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="orbit-skeleton-list" aria-label="در حال بارگذاری">
      {Array.from({ length: rows }, (_, index) => (
        <div className="orbit-skeleton-list__row" key={index}>
          <Skeleton.Avatar active size="small" shape="circle" />
          <div className="min-w-0 flex-1">
            <Skeleton active title={{ width: "38%" }} paragraph={{ rows: 1, width: ["72%"] }} />
          </div>
        </div>
      ))}
    </div>
  );
}

export function TableSkeleton({ rows = 5, columns = 4 }: { rows?: number; columns?: number }) {
  return (
    <div className="orbit-skeleton-table" aria-label="در حال بارگذاری">
      <div className="orbit-skeleton-table__row">
        {Array.from({ length: columns }, (_, index) => <Skeleton.Input key={index} active size="small" block />)}
      </div>
      {Array.from({ length: rows }, (_, row) => (
        <div className="orbit-skeleton-table__row" key={row}>
          {Array.from({ length: columns }, (_, column) => <Skeleton.Input key={column} active size="small" block />)}
        </div>
      ))}
    </div>
  );
}

export function ChartSkeleton() {
  return (
    <div className="orbit-chart-skeleton" aria-label="در حال بارگذاری">
      <Skeleton active title={false} paragraph={{ rows: 5 }} />
    </div>
  );
}
