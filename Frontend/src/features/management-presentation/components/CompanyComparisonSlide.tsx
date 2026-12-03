import { formatBillionRial, formatRatio } from "@/features/volume-reports/lib/format";
import type { EvmCompany, EvmTotal } from "@/features/volume-reports/types";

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

function IndexGauge({ label, value, large = false }: { label: "SPI" | "CPI"; value: string | null; large?: boolean }) {
  const parsed = number(value);
  const tone = ratioTone(value);
  // The half-circle is an explicit 0 → 1 → 2 scale. 1.0 is always the apex.
  const ratio = parsed === null ? 0 : Math.min(Math.max(parsed / 2, 0), 1);
  const cx = 70, cy = 63, radius = 47;
  const point = (progress: number): [number, number] => {
    const angle = Math.PI * (1 - progress);
    return [cx + radius * Math.cos(angle), cy - radius * Math.sin(angle)];
  };
  const [startX, startY] = point(0);
  const [endX, endY] = point(ratio);
  const [thresholdX, thresholdY] = point(.5);
  return <div className="flex min-w-0 flex-col items-center" dir="ltr">
    <svg viewBox="0 0 140 82" className={large ? "h-[124px] w-[204px]" : "h-[82px] w-[140px]"} role="img" aria-label={`${label} ${value ?? "unknown"}`}>
      <path d={`M ${startX} ${startY} A ${radius} ${radius} 0 0 1 ${point(1)[0]} ${point(1)[1]}`} fill="none" stroke="#e8e6df" strokeWidth="10" strokeLinecap="round" />
      {parsed !== null && <path d={`M ${startX} ${startY} A ${radius} ${radius} 0 0 1 ${endX} ${endY}`} fill="none" stroke={tone} strokeWidth="10" strokeLinecap="round" />}
      <line x1={thresholdX} y1={thresholdY - 6} x2={thresholdX} y2={thresholdY + 5} stroke={NAVY} strokeWidth="2" />
      <text x={cx} y="54" textAnchor="middle" fontSize="22" fontWeight="800" fill={parsed === null ? "#94a3b8" : tone}>{formatRatio(value)}</text>
      <text x={cx} y="78" textAnchor="middle" fontSize="12" fontWeight="800" fill={NAVY}>{label}</text>
    </svg>
  </div>;
}

function HoldingStrip({ holding }: { holding: EvmTotal | null }) {
  const values = [
    { label: "PV", value: holding?.pv ?? null, color: "#4f7cac" },
    { label: "EV", value: holding?.ev ?? null, color: GOOD },
    { label: "AC", value: holding?.ac ?? null, color: BAD },
  ];
  const max = Math.max(1, ...values.map((item) => number(item.value) ?? 0));
  return <section className="grid shrink-0 grid-cols-[210px_1fr_440px] items-center gap-8 rounded-2xl border border-[#252850]/15 bg-white px-8 py-6 text-[#252850] shadow-md">
    <div><p className="text-[32px] font-black leading-tight">عملکرد هلدینگ عمرانی</p><span className="mt-3 block h-1.5 w-20 rounded-full bg-[#fed836]" /></div>
    <div className="space-y-4">{values.map((item) => <div key={item.label} className="grid grid-cols-[48px_1fr_132px] items-center gap-4"><b className="text-[20px]">{item.label}</b><span className="h-4 overflow-hidden rounded-full bg-slate-100"><span className="block h-full rounded-full" style={{ width: `${((number(item.value) ?? 0) / max) * 100}%`, backgroundColor: item.color }}/></span><span className="text-left text-[24px] font-black tabular-nums">{item.value === null ? "—" : formatBillionRial(item.value)}</span></div>)}</div>
    <div className="grid grid-cols-2 justify-self-start border-r border-[#252850]/10 pr-5"><IndexGauge label="SPI" value={holding?.spi ?? null} large/><IndexGauge label="CPI" value={holding?.cpi ?? null} large/></div>
  </section>;
}

function Overview({ rows, holding }: { rows: ComparisonRow[]; holding: EvmTotal | null }) {
  const max = Math.max(1, ...rows.flatMap((row) => [number(row.pv) ?? 0, number(row.ev) ?? 0, number(row.ac) ?? 0]));
  const metrics = [{ key: "pv", label: "PV", color: "#c9ccdf" }, { key: "ev", label: "EV", color: NAVY }, { key: "ac", label: "AC", color: GOLD }] as const;
  const rowCount = Math.max(1, Math.ceil(rows.length / 3));
  const finalRowHasTwo = rows.length % 3 === 2;
  return <div className="flex min-h-0 flex-1 flex-col gap-5"><HoldingStrip holding={holding}/><div className="grid min-h-0 flex-1 grid-cols-6 gap-4" style={{ gridTemplateRows: `repeat(${rowCount}, minmax(0, 1fr))` }}>
    {rows.map((row, index) => { const isFirstInFinalPair = finalRowHasTwo && index === rows.length - 2; return <section key={row.id} className={`col-span-2 min-h-0 rounded-2xl border border-[#252850]/10 bg-white px-6 py-5 shadow-sm ${isFirstInFinalPair ? "col-start-2" : ""}`}><div className="min-h-[30px]"><h3 className="text-[22px] font-black leading-tight text-[#252850]">{row.name}</h3></div><div className="mt-4 grid grid-cols-[1fr_285px] items-center gap-5"><div className="space-y-4">{metrics.map((metric) => { const value = row[metric.key]; return <div key={metric.key} className="grid grid-cols-[36px_92px_1fr] items-center gap-3"><span className="text-[16px] font-black text-[#252850]">{metric.label}</span><span className="text-left text-[20px] font-black tabular-nums text-[#252850]">{value === null ? "—" : formatBillionRial(value)}</span><span className={`h-3.5 overflow-hidden rounded-full ${value === null ? "bg-[repeating-linear-gradient(135deg,#f1f5f9_0,#f1f5f9_3px,#e2e8f0_3px,#e2e8f0_5px)]" : "bg-slate-100"}`}><span className="block h-full rounded-full" style={{ width: `${((number(value) ?? 0) / max) * 100}%`, backgroundColor: metric.color }}/></span></div>; })}</div><div className="grid grid-cols-2 border-r border-[#252850]/10 pr-4"><IndexGauge label="SPI" value={row.spi}/><IndexGauge label="CPI" value={row.cpi}/></div></div></section>; })}
  </div></div>;
}

export function CompanyComparisonSlide({ companies, holding }: { companies: EvmCompany[]; holding: EvmTotal | null }) {
  const rows = companies.map((company) => ({ id: company.company_id, name: company.company, ...company.total }));
  if (rows.length === 0) return <div className="flex flex-1 items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white text-slate-500">شاخص EVM شرکت‌ها برای این گزارش موجود نیست.</div>;
  return <Overview rows={rows} holding={holding}/>;
}
