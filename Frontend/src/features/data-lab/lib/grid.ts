/** Pure helpers of the source viewer. */

import type { Cell, LabBlock } from "../types";

/** Width of the grid = the last column any row or block uses. */
export function gridWidth(grid: Cell[][], blocks: LabBlock[]): number {
  let width = 0;
  for (const row of grid) {
    for (let c = row.length - 1; c >= width; c -= 1) {
      if (row[c] !== null && row[c] !== "") {
        width = c + 1;
        break;
      }
    }
  }
  return blocks.reduce((max, block) => Math.max(max, block.c1 + 1), width);
}

/** The block a cell belongs to: the smallest one that covers it, so a title inside a large region wins. */
export function blockAt(blocks: LabBlock[], row: number, col: number): LabBlock | null {
  let best: LabBlock | null = null;
  let bestArea = Number.POSITIVE_INFINITY;
  for (const block of blocks) {
    if (row < block.r0 || row > block.r1 || col < block.c0 || col > block.c1) continue;
    const area = (block.r1 - block.r0 + 1) * (block.c1 - block.c0 + 1);
    if (area < bestArea) {
      best = block;
      bestArea = area;
    }
  }
  return best;
}
