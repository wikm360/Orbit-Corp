import { formatBillionRial, formatRatio } from "@/features/volume-reports/lib/format";
import { toFa } from "@/features/volume-reports/lib/jalali";
import type { EvmCompany, EvmTotal } from "@/features/volume-reports/types";

export const COMPANY_COMPARISON_MODES = ["overview", "table", "bars", "map", "portfolio"] as const;
export type CompanyComparisonMode = (typeof COMPANY_COMPARISON_MODES)[number];

export const COMPANY_COMPARISON_MODE_LABEL: Record<CompanyComparisonMode, string> = {
  overview: "خلاصه هلدینگ",
  table: "جدول مقایسه",
  bars: "میله‌ای",
  map: "نقشه شاخص‌ها",
  portfolio: "سبد مدیریتی",
};

type ComparisonRow = { id: string; name: string; pv: string | null; ev: string | null; ac: string | null; spi: string | null; cpi: string | null; projects: number };

const NAVY = "#252850";
const GOLD = "#fed836";
const GOOD = "#2f7d5b";
const WATCH = "#b7791f";
const BAD = "#b4443c";

function number(value: string | null): number | null {
  if (value === null) return null;
  const parsed = Number.parseFloat(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function ratioTone(value: string | null): string {
  const parsed = number(value);
  return parsed === null ? "#94a3b8" : parsed >= 1 ? GOOD : parsed >= 0.9 ? WATCH : BAD;
}

function compactName(name: string): string {
  return name.length > 24 ? `${name.slice(0, 22)}…` : name;
}

function Metric({ title, value, accent = NAVY }: { title: string; value: string | null; accent?: string }) {
  return <div className="rounded-xl border border-slate-100 bg-slate-50 px-3 py-2">
    <p className="text-[11px] font-medium text-slate-500">{title}</p>
    <p className="mt-1 text-[17px] font-black tabular-nums" style={{ color: accent }}>{value === null ? "—" : formatBillionRial(value)}</p>
  </div>;
}

function HoldingStrip({ holding }: { holding: EvmTotal | null }) {
  return <section className="grid grid-cols-5 gap-3 rounded-2xl border border-[#252850]/10 bg-white p-3 shadow-sm">
    <div className="flex flex-col justify-center rounded-xl bg-[#252850] px-4 text-white">
      <p className="text-[12px] text-white/65">کل هلدینگ</p>
      <p className="mt-1 text-[16px] font-black">جمع شرکت‌ها</p>
    </div>
    <Metric title="PV · برنامه" value={holding?.pv ?? null} />
    <Metric title="EV · کارکرد" value={holding?.ev ?? null} accent={NAVY} />
    <Metric title="AC · هزینه" value={holding?.ac ?? null} accent="#9b7a05" />
    <div className="grid grid-cols-2 gap-2 rounded-xl border border-slate-100 bg-slate-50 px-3 py-2">
      <div><p className="text-[10px] text-slate-500">SPI</p><p className="mt-1 text-[18px] font-black" style={{ color: ratioTone(holding?.spi ?? null) }}>{formatRatio(holding?.spi ?? null)}</p></div>
      <div><p className="text-[10px] text-slate-500">CPI</p><p className="mt-1 text-[18px] font-black" style={{ color: ratioTone(holding?.cpi ?? null) }}>{formatRatio(holding?.cpi ?? null)}</p></div>
    </div>
  </section>;
}

function Overview({ rows, holding }: { rows: ComparisonRow[]; holding: EvmTotal | null }) {
  return <div className="flex min-h-0 flex-1 flex-col gap-4"><HoldingStrip holding={holding} /><div className="grid min-h-0 flex-1 grid-cols-2 gap-4">
    {rows.map((row) => <section key={row.id} className="rounded-2xl border border-[#252850]/10 bg-white p-4 shadow-sm"><div className="flex items-start justify-between gap-3"><h3 className="text-[18px] font-black text-[#252850]">{row.name}</h3><span className="rounded-full bg-slate-100 px-2 py-1 text-[11px] text-slate-500">{toFa(row.projects)} پروژه</span></div><div className="mt-3 grid grid-cols-3 gap-2"><Metric title="برنامه" value={row.pv}/><Metric title="کارکرد" value={row.ev}/><Metric title="هزینه" value={row.ac} accent="#9b7a05"/></div><div className="mt-3 flex gap-5 text-[14px] font-bold"><span>SPI <b style={{ color: ratioTone(row.spi) }}>{formatRatio(row.spi)}</b></span><span>CPI <b style={{ color: ratioTone(row.cpi) }}>{formatRatio(row.cpi)}</b></span></div></section>)}
  </div></div>;
}

function Table({ rows, holding }: { rows: ComparisonRow[]; holding: EvmTotal | null }) {
  const max = Math.max(1, ...rows.flatMap((r) => [number(r.pv) ?? 0, number(r.ev) ?? 0, number(r.ac) ?? 0]));
  const bar = (value: string | null, color: string) => <span className="block h-2.5 overflow-hidden rounded-full bg-slate-100"><span className="block h-full rounded-full" style={{ width: `${((number(value) ?? 0) / max) * 100}%`, backgroundColor: color }}/></span>;
  return <div className="flex min-h-0 flex-1 flex-col gap-4"><HoldingStrip holding={holding}/><div className="overflow-hidden rounded-2xl border border-[#252850]/10 bg-white"><table className="w-full table-fixed text-right"><thead className="bg-slate-50 text-[12px] text-slate-500"><tr><th className="w-[22%] px-4 py-3">شرکت</th><th className="px-3 py-3">برنامه / کارکرد</th><th className="px-3 py-3">هزینه</th><th className="w-[10%] px-3 py-3">SPI</th><th className="w-[10%] px-3 py-3">CPI</th></tr></thead><tbody>{rows.map((row) => <tr key={row.id} className="border-t border-slate-100"><td className="px-4 py-3 text-[15px] font-bold text-[#252850]">{row.name}</td><td className="px-3 py-3"><div className="mb-1 flex justify-between text-[11px]"><span>PV {formatBillionRial(row.pv)}</span><span className="font-bold">EV {formatBillionRial(row.ev)}</span></div>{bar(row.pv, "#c9ccdf")}<span className="-mt-2.5 block">{bar(row.ev, NAVY)}</span></td><td className="px-3 py-3"><div className="mb-1 text-[11px]">{formatBillionRial(row.ac)}</div>{bar(row.ac, GOLD)}</td><td className="px-3 py-3 text-[17px] font-black" style={{ color: ratioTone(row.spi) }}>{formatRatio(row.spi)}</td><td className="px-3 py-3 text-[17px] font-black" style={{ color: ratioTone(row.cpi) }}>{formatRatio(row.cpi)}</td></tr>)}</tbody></table></div></div>;
}

function Bars({ rows, holding }: { rows: ComparisonRow[]; holding: EvmTotal | null }) {
  const max = Math.max(1, ...rows.flatMap((r) => [number(r.pv) ?? 0, number(r.ev) ?? 0, number(r.ac) ?? 0]));
  const series = [{ key: "pv", label: "PV · برنامه", color: "#c9ccdf" }, { key: "ev", label: "EV · کارکرد", color: NAVY }, { key: "ac", label: "AC · هزینه", color: GOLD }] as const;
  return <div className="flex min-h-0 flex-1 flex-col gap-4"><HoldingStrip holding={holding}/><section className="min-h-0 flex-1 rounded-2xl border border-[#252850]/10 bg-white p-5"><div className="mb-4 flex gap-5 text-[12px] font-bold">{series.map((s) => <span key={s.key} className="flex items-center gap-2"><i className="h-3 w-3 rounded-sm" style={{ backgroundColor: s.color }}/>{s.label}</span>)}</div><div className="space-y-4">{rows.map((row) => <div key={row.id} className="grid grid-cols-[170px_1fr] items-center gap-4"><b className="truncate text-[14px] text-[#252850]">{row.name}</b><div className="space-y-1.5">{series.map((s) => { const value = row[s.key]; return <div key={s.key} className="flex items-center gap-2"><span className="h-5 rounded-r-sm" style={{ width: `${((number(value) ?? 0) / max) * 100}%`, minWidth: value === null ? 0 : 4, backgroundColor: s.color }}/><span className="text-[11px] font-bold text-slate-500">{formatBillionRial(value)}</span></div>; })}</div></div>)}</div></section></div>;
}

function Map({ rows, holding }: { rows: ComparisonRow[]; holding: EvmTotal | null }) {
  const W = 1120, H = 450, L = 84, R = 38, T = 40, B = 56, max = 2;
  const x = (value: number) => L + Math.min(Math.max(value, 0), max) / max * (W - L - R);
  const y = (value: number) => H - B - Math.min(Math.max(value, 0), max) / max * (H - T - B);
  return <div className="flex min-h-0 flex-1 flex-col gap-4"><HoldingStrip holding={holding}/><section className="min-h-0 flex-1 rounded-2xl border border-[#252850]/10 bg-white p-4"><svg viewBox={`0 0 ${W} ${H}`} className="h-full w-full" role="img" aria-label="نقشه SPI و CPI شرکت‌ها"><rect x={L} y={T} width={W-L-R} height={H-T-B} fill="#f8fafc"/><line x1={x(1)} x2={x(1)} y1={T} y2={H-B} stroke={NAVY} strokeDasharray="7 7"/><line x1={L} x2={W-R} y1={y(1)} y2={y(1)} stroke={NAVY} strokeDasharray="7 7"/>{[0,1,2].map((tick) => <g key={tick}><text x={x(tick)} y={H-24} textAnchor="middle" fontSize="15" fill="#64748b">{toFa(tick)}</text><text x={L-14} y={y(tick)+5} textAnchor="end" fontSize="15" fill="#64748b">{toFa(tick)}</text></g>)}<text x={(L+W-R)/2} y={H-4} textAnchor="middle" fontSize="16" fontWeight="700" fill={NAVY}>SPI · برنامه زمانی</text><text transform={`translate(22 ${(T+H-B)/2}) rotate(-90)`} textAnchor="middle" fontSize="16" fontWeight="700" fill={NAVY}>CPI · هزینه</text>{rows.map((row) => { const spi = number(row.spi), cpi = number(row.cpi); if (spi === null || cpi === null) return null; const color = ratioTone(Math.min(spi,cpi).toString()); return <g key={row.id}><circle cx={x(spi)} cy={y(cpi)} r="18" fill={color}/><text x={x(spi)} y={y(cpi)+5} textAnchor="middle" fontSize="12" fontWeight="800" fill="white">{compactName(row.name)}</text></g>; })}</svg></section></div>;
}

function Portfolio({ rows, holding }: { rows: ComparisonRow[]; holding: EvmTotal | null }) {
  const ranked = [...rows].sort((a, b) => (number(a.spi) ?? -1) - (number(b.spi) ?? -1) || (number(a.cpi) ?? -1) - (number(b.cpi) ?? -1));
  return <div className="flex min-h-0 flex-1 flex-col gap-4"><HoldingStrip holding={holding}/><div className="grid min-h-0 flex-1 grid-cols-2 gap-4">{ranked.map((row, index) => { const attention = (number(row.spi) ?? 1) < .9 || (number(row.cpi) ?? 1) < .9; return <section key={row.id} className="rounded-2xl border border-[#252850]/10 bg-white p-4 shadow-sm"><div className="flex items-center justify-between"><div><span className="text-[11px] text-slate-400">اولویت {toFa(index+1)}</span><h3 className="text-[18px] font-black text-[#252850]">{row.name}</h3></div><span className={`rounded-full px-3 py-1 text-[12px] font-bold ${attention ? "bg-rose-50 text-rose-700" : "bg-emerald-50 text-emerald-700"}`}>{attention ? "نیازمند توجه" : "پایدار"}</span></div><div className="mt-4 grid grid-cols-2 gap-3"><div className="rounded-xl bg-slate-50 p-3"><p className="text-[11px] text-slate-500">SPI · زمان</p><p className="text-[24px] font-black" style={{ color: ratioTone(row.spi) }}>{formatRatio(row.spi)}</p></div><div className="rounded-xl bg-slate-50 p-3"><p className="text-[11px] text-slate-500">CPI · هزینه</p><p className="text-[24px] font-black" style={{ color: ratioTone(row.cpi) }}>{formatRatio(row.cpi)}</p></div></div></section>; })}</div></div>;
}

export function CompanyComparisonSlide({ mode, companies, holding }: { mode: CompanyComparisonMode; companies: EvmCompany[]; holding: EvmTotal | null }) {
  const rows = companies.map((company) => ({ id: company.company_id, name: company.company, ...company.total }));
  if (rows.length === 0) return <div className="flex flex-1 items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white text-slate-500">شاخص EVM شرکت‌ها برای این گزارش موجود نیست.</div>;
  if (mode === "table") return <Table rows={rows} holding={holding}/>;
  if (mode === "bars") return <Bars rows={rows} holding={holding}/>;
  if (mode === "map") return <Map rows={rows} holding={holding}/>;
  if (mode === "portfolio") return <Portfolio rows={rows} holding={holding}/>;
  return <Overview rows={rows} holding={holding}/>;
}
