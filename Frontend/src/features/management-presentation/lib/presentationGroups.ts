import type { ResultRow } from "@/features/volume-reports/types";
import { getCanonicalCompanyName } from "./presentation";

export function chunks<T>(items: T[], size: number): T[][] {
  const result: T[][] = [];
  for (let index = 0; index < items.length; index += size) result.push(items.slice(index, index + size));
  return result;
}

export function balancedChunks<T>(items: T[], max: number): T[][] {
  if (!items.length) return [];
  const parts = Math.ceil(items.length / max);
  return chunks(items, Math.ceil(items.length / parts));
}

export interface ScorecardRow {
  id: string;
  name: string;
  rawName?: string;
  companyName?: string;
  rows: Map<string, ResultRow>;
}

export function groupByCompany(
  rows: ResultRow[],
  extraRows: ResultRow[] = [],
  settingsCompanies: { id?: string; name: string }[] = [],
): ScorecardRow[] {
  const groups = new Map<string, ScorecardRow>();
  for (const row of [...rows, ...extraRows]) {
    if (!row.company_id) continue;
    if (!groups.has(row.company_id)) {
      const raw = row.company ?? "بدون نام";
      groups.set(row.company_id, {
        id: row.company_id,
        name: getCanonicalCompanyName(raw, settingsCompanies),
        rawName: raw,
        rows: new Map<string, ResultRow>(),
      });
    }
  }
  for (const row of rows) {
    if (!row.company_id) continue;
    groups.get(row.company_id)?.rows.set(row.item_key, row);
  }
  return Array.from(groups.values()).sort((a, b) => a.name.localeCompare(b.name, "fa"));
}

export function groupByProject(
  rows: ResultRow[],
  extraRows: ResultRow[] = [],
  settingsCompanies: { id?: string; name: string }[] = [],
): ScorecardRow[] {
  const groups = new Map<string, ScorecardRow>();
  for (const row of [...rows, ...extraRows]) {
    const id = row.site_id ?? row.site;
    if (!id) continue;
    if (!groups.has(id)) {
      const raw = row.company ?? undefined;
      groups.set(id, {
        id,
        name: row.site ?? "بدون نام",
        companyName: raw ? getCanonicalCompanyName(raw, settingsCompanies) : undefined,
        rawName: raw,
        rows: new Map<string, ResultRow>(),
      });
    }
  }
  for (const row of rows) {
    const id = row.site_id ?? row.site;
    if (!id) continue;
    const g = groups.get(id);
    if (g) {
      g.rows.set(row.item_key, row);
      if (!g.companyName && row.company) {
        g.companyName = getCanonicalCompanyName(row.company, settingsCompanies);
        g.rawName = row.company;
      }
    }
  }
  // grouped by company (the order of the company scorecard), then by project name: one company's projects, then the next company's
  return Array.from(groups.values()).sort((a, b) => (a.companyName ?? "").localeCompare(b.companyName ?? "", "fa") || a.name.localeCompare(b.name, "fa"));
}
