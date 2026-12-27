"use client";

import { memo, useEffect, useMemo, useRef } from "react";

import { toFa } from "../../volume-reports/lib/jalali";
import { blockAt, gridWidth } from "../lib/grid";
import { BLOCK_KIND, BLOCK_STATUS, columnName, formatCell } from "../lib/labels";
import type { Cell, LabBlock } from "../types";

export interface Highlight {
  row: number;
  from: number;
  to: number;
}

interface Props {
  grid: Cell[][];
  hiddenRows: number[];
  blocks: LabBlock[];
  /** A record the user asked to see in its place. */
  highlight: Highlight | null;
  selectedBlock: string | null;
  onSelectBlock: (id: string | null) => void;
}

/** The sheet as it was read: every cell, shaded by the block that claimed it; unclaimed cells stay plain. */
export const SheetGridView = memo(function SheetGridView({ grid, hiddenRows, blocks, highlight, selectedBlock, onSelectBlock }: Props) {
  const width = useMemo(() => gridWidth(grid, blocks), [grid, blocks]);
  const hidden = useMemo(() => new Set(hiddenRows), [hiddenRows]);
  const container = useRef<HTMLDivElement>(null);
  const selected = blocks.find((block) => block.id === selectedBlock) ?? null;
  const scrollRow = highlight?.row ?? selected?.r0;

  useEffect(() => {
    if (scrollRow === undefined) return;
    container.current?.querySelector(`[data-row="${scrollRow}"]`)?.scrollIntoView({ block: "center", inline: "start" });
  }, [scrollRow, highlight]);

  return (
    <div className="lab-grid" ref={container}>
      <table>
        <thead>
          <tr>
            <th aria-label="ردیف" />
            {Array.from({ length: width }, (_, col) => <th key={col} scope="col">{columnName(col)}</th>)}
          </tr>
        </thead>
        <tbody>
          {grid.map((row, r) => (
            <tr key={r} data-row={r} data-hidden={hidden.has(r) || undefined}>
              <th scope="row" title={hidden.has(r) ? "ردیف مخفی" : undefined}>{toFa(r + 1)}</th>
              {Array.from({ length: width }, (_, c) => {
                const block = blockAt(blocks, r, c);
                const value = formatCell(row[c] ?? null);
                const marked = highlight !== null && highlight.row === r && c >= highlight.from && c <= highlight.to;
                return (
                  <td
                    key={c}
                    data-status={block && value ? block.status : undefined}
                    data-selected={selected !== null && block?.id === selected.id ? true : undefined}
                    data-marked={marked || undefined}
                    title={block ? `${BLOCK_KIND[block.kind] ?? block.kind} — ${BLOCK_STATUS[block.status].label}` : undefined}
                    onClick={() => onSelectBlock(block?.id ?? null)}
                  >
                    <bdi>{value}</bdi>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
});
