"use client";

/** «دیدن منبع»: خانه‌های شیت با بلوک‌ها، و ردیف‌هایی که از آن استخراج شده؛ هر ردیف به جای خودش برمی‌گردد. */

import { Tabs } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useState } from "react";

import { DataTable } from "@/shared/components/DataTable";
import { PageCard } from "@/shared/components/PageCard";
import { PageHeader } from "@/shared/components/PageHeader";
import { StatTile } from "@/shared/components/StatTile";
import { Button } from "@/shared/components/ui/Button";

import { formatInt, formatQuantity } from "../../volume-reports/lib/format";
import { toFa } from "../../volume-reports/lib/jalali";
import { dataLabApi } from "../api/dataLabApi";
import { Crumbs, ErrorNote, LabGate, Pill } from "../components/LabFrame";
import { SheetGridView, type Highlight } from "../components/SheetGridView";
import { useLoad } from "../hooks/useLoad";
import {
  BLOCK_KIND, BLOCK_STATUS, CHECK_STATUS, coverageRatio, DATASETS, FLAG, formatPercent, formatRecordValue,
  SHEET_KIND, visibleColumns, WARNING,
} from "../lib/labels";
import type { LabBlock, LabRecord, SheetSource } from "../types";

export function LabSheetScreen({ sheetId }: { sheetId: string }) {
  return <LabGate>{() => <SheetView key={sheetId} sheetId={sheetId} />}</LabGate>;
}

function SheetView({ sheetId }: { sheetId: string }) {
  const source = useLoad(() => dataLabApi.source(sheetId), `source:${sheetId}`);
  const records = useLoad(() => dataLabApi.records(sheetId), `records:${sheetId}`);
  const [tab, setTab] = useState("source");
  const [highlight, setHighlight] = useState<Highlight | null>(null);
  const [selectedBlock, setSelectedBlock] = useState<string | null>(null);
  const data = source.data;

  const selectBlock = useCallback((id: string | null) => {
    setHighlight(null);
    setSelectedBlock(id);
  }, []);
  const show = (record: LabRecord) => {
    setSelectedBlock(null);
    setHighlight({ row: record.row_no, from: record.col_from, to: record.col_to });
    setTab("source");
  };

  const datasets = Object.entries(records.data?.datasets ?? {});

  return (
    <div className="lab-page">
      <PageHeader
        breadcrumb={<Crumbs items={[{ label: "آزمایشگاه", href: "/data-lab" }, { label: data?.filename ?? "فایل", href: data ? `/data-lab/files/${data.file_id}` : undefined }, { label: data?.name ?? "شیت" }]} />}
        title={<bdi>{data?.name ?? "…"}</bdi>}
        description={data ? [SHEET_KIND[data.kind] ?? data.kind, data.project, data.basis === "planned" ? "برنامه (نه واقعی)" : "", data.visibility !== "visible" ? "شیت مخفی" : ""].filter(Boolean).join(" — ") : undefined}
        actions={data && <Pill value={BLOCK_STATUS[data.status]} />}
      />

      {source.error && <ErrorNote message={source.error} onRetry={source.reload} />}
      {records.error && <ErrorNote message={records.error} onRetry={records.reload} />}

      {data && <SheetSummary sheet={data} />}

      <Tabs
        activeKey={tab}
        onChange={setTab}
        items={[
          {
            key: "source",
            label: "منبع",
            children: data ? (
              <div className="lab-source">
                <SheetGridView grid={data.grid} hiddenRows={data.hidden_rows} blocks={data.blocks}
                  highlight={highlight} selectedBlock={selectedBlock} onSelectBlock={selectBlock} />
                <BlockList blocks={data.blocks} selected={selectedBlock} onSelect={selectBlock} />
              </div>
            ) : <p className="lab-loading">در حال بارگذاری…</p>,
          },
          ...datasets.map(([dataset, rows]) => ({
            key: dataset,
            label: `${DATASETS[dataset]?.label ?? dataset} (${formatInt(rows?.length ?? 0)})`,
            children: <RecordTable dataset={dataset} rows={rows ?? []} onShow={show} />,
          })),
        ]}
      />
    </div>
  );
}

function SheetSummary({ sheet }: { sheet: SheetSource }) {
  const check = sheet.reconciliation;
  return (
    <>
      <div className="lab-tiles">
        <StatTile label="پوشش خانه‌ها" value={formatPercent(coverageRatio(sheet.coverage))}
          detail={sheet.coverage.unknown ? `${formatInt(sheet.coverage.unknown)} خانه بدون تشخیص` : undefined} />
        {check && (
          <>
            <StatTile label="تطبیق جمع" value={<Pill value={CHECK_STATUS[check.status]} />} detail={check.reason ?? undefined} />
            <StatTile label="جمع محاسبه‌شده (ریال)" value={formatQuantity(check.computed, 0)} />
            <StatTile label="جمع اعلامی فایل (ریال)" value={formatQuantity(check.declared, 0)} />
          </>
        )}
      </div>
      {(sheet.reason || sheet.warnings.length > 0 || sheet.meta.time_scale || sheet.meta.money_scale) && (
        <ul className="lab-notes">
          {sheet.reason && <li>{sheet.reason}</li>}
          {sheet.meta.time_scale && <li>مقیاس زمان: {sheet.meta.time_scale === "month" ? "ماهانه" : "هفتگی"}{sheet.meta.max_hours ? ` (بیشینه‌ی ساعت ${formatQuantity(sheet.meta.max_hours, 0)})` : ""}</li>}
          {sheet.meta.money_scale && <li>مبالغ فایل به میلیون ریال بوده و به ریال تبدیل شده است.</li>}
          {sheet.warnings.map((item, index) => <li key={index} title={item.detail}>{WARNING[item.code] ?? item.detail}</li>)}
        </ul>
      )}
    </>
  );
}

function BlockList({ blocks, selected, onSelect }: { blocks: LabBlock[]; selected: string | null; onSelect: (id: string) => void }) {
  return (
    <PageCard title={`${formatInt(blocks.length)} بلوک`} className="lab-blocks">
      <ul>
        {blocks.map((block) => (
          <li key={block.id}>
            <button type="button" data-status={block.status} aria-pressed={selected === block.id} onClick={() => onSelect(block.id)}>
              <span>{BLOCK_KIND[block.kind] ?? block.kind}</span>
              <span className="lab-muted">ردیف {toFa(block.r0 + 1)}{block.r1 > block.r0 ? ` تا ${toFa(block.r1 + 1)}` : ""}</span>
              <Pill value={block.check !== "none" ? CHECK_STATUS[block.check] : BLOCK_STATUS[block.status]} />
              {block.declared_total !== null && <span className="lab-muted">جمع اعلامی {formatQuantity(block.declared_total, 0)}</span>}
              {block.note && <bdi className="lab-muted">{block.note}</bdi>}
            </button>
          </li>
        ))}
      </ul>
    </PageCard>
  );
}

function RecordTable({ dataset, rows, onShow }: { dataset: string; rows: LabRecord[]; onShow: (record: LabRecord) => void }) {
  const flagged = rows.some((row) => row.flags.length > 0);
  const columns: ColumnsType<LabRecord> = [
    { title: "ردیف", width: 90, render: (_, row) => <Button variant="ghost" size="sm" onClick={() => onShow(row)} title="دیدن در شیت">{toFa(row.row_no + 1)}</Button> },
    ...visibleColumns(dataset, rows).map((column) => ({
      title: column.title,
      key: column.key,
      className: column.type === "money" || column.type === "number" ? "lab-num" : undefined,
      render: (_: unknown, row: LabRecord) => <bdi>{formatRecordValue(row, column)}</bdi>,
    })),
    ...(flagged ? [{ title: "نکته", key: "flags", render: (_: unknown, row: LabRecord) => row.flags.map((flag) => FLAG[flag] ?? flag).join("، ") }] : []),
  ];
  return (
    <PageCard title={DATASETS[dataset]?.label ?? dataset} description="روی شماره‌ی ردیف بزنید تا همان خانه‌ها را در شیت ببینید.">
      <DataTable<LabRecord> rowKey="id" columns={columns} dataSource={rows} scroll={{ x: "max-content" }}
        pagination={{ pageSize: 100, hideOnSinglePage: true, showSizeChanger: false }} />
    </PageCard>
  );
}
