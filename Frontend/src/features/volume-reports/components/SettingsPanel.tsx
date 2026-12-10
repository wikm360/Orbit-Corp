"use client";

import { useEffect, useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";

import { volumeReportApi } from "../api/volumeReportApi";
import { runSoon } from "../lib/defer";
import { formatJalaliDateTime, toFa } from "../lib/jalali";
import { ROLE_LABELS, SITE_KIND_LABELS } from "../lib/status";
import { UNIT_LABELS } from "../lib/format";
import { getCompanyColor } from "../lib/presentation";
import type { Company, Conversion, DecisionRow, InsightThresholds, ItemRule, LexiconEntry, SettingsItem, Site, SiteKind } from "../types";
import { Card, EmptyState, ErrorBox, fieldClass, LoadingBlock, Tabs } from "./common";

type Section = "items" | "lexicon" | "conversions" | "rules" | "sites" | "thresholds" | "decisions";

function useLoad<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    const cancel = runSoon(() => {
      setError(null);
      fn().then((d) => { if (live) setData(d); }).catch((e) => { if (live) setError(e); });
    });
    return () => { live = false; cancel(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { data, error, reload: () => setTick((t) => t + 1) };
}

function omit<T>(record: Record<string, T>, key: string): Record<string, T> {
  return Object.fromEntries(Object.entries(record).filter(([k]) => k !== key));
}

function Notice({ message }: { message: string | null }) {
  return message ? <p role="status" className="rounded-xl bg-slate-100 px-3 py-2 text-xs text-slate-700">{message}</p> : null;
}

const UNIT_OPTIONS = Object.keys(UNIT_LABELS).filter((u) => !["lump", "series", "pct", "ea", "other", "hr"].includes(u));
const DIMENSION_BY_UNIT: Record<string, string> = { m3: "volume", m2: "area", m: "length", kg: "mass", t: "mass", m2cm: "area_thickness", m3km: "volume_distance" };

function ItemsSection({ editable }: { editable: boolean }) {
  const { data, error, reload } = useLoad(() => volumeReportApi.settings.items(), []);
  const [notice, setNotice] = useState<string | null>(null);
  const [draft, setDraft] = useState<Record<string, Partial<SettingsItem>>>({});
  const [adding, setAdding] = useState({ key: "", title_fa: "", output_unit: "m3", decimals: 2 });

  async function save(item: SettingsItem) {
    const patch = { ...item, ...draft[item.key] };
    try {
      await volumeReportApi.settings.updateItem({ ...patch, dimension: DIMENSION_BY_UNIT[patch.output_unit] ?? patch.dimension });
      setDraft((d) => omit(d, item.key));
      setNotice("ذخیره شد؛ در اجرای بعدی اعمال می‌شود."); reload();
    } catch (e) { setNotice(friendlyErrorMessage(e, "ذخیره ناموفق بود.")); }
  }
  async function create() {
    try {
      await volumeReportApi.settings.createItem({
        key: adding.key, title_fa: adding.title_fa, description_fa: "", dimension: DIMENSION_BY_UNIT[adding.output_unit]!, output_unit: adding.output_unit,
        decimals: adding.decimals, sort_order: (data?.length ?? 0) + 1, is_rollup: false, rollup_of: [], mining_only: false, is_active: true,
      } as never);
      setAdding({ key: "", title_fa: "", output_unit: "m3", decimals: 2 }); setNotice("آیتم افزوده شد."); reload();
    } catch (e) { setNotice(friendlyErrorMessage(e, "افزودن ناموفق بود.")); }
  }

  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!data) return <LoadingBlock />;
  return (
    <div className="space-y-3">
      <Notice message={notice} />
      <div className="overflow-x-auto rounded-2xl border border-black/[0.06] bg-white">
        <table className="w-full min-w-[720px] text-xs">
          <thead className="bg-slate-50 text-slate-600"><tr>{["کلید", "عنوان", "واحد خروجی", "اعشار", "فعال", ""].map((h) => <th key={h} className="px-2 py-2 text-start font-medium">{h}</th>)}</tr></thead>
          <tbody>
            {data.map((item) => {
              const d = { ...item, ...draft[item.key] };
              const locked = !editable || item.is_rollup;
              return (
                <tr key={item.key} className="border-t border-slate-100">
                  <td className="px-2 py-2 font-mono text-[11px]" dir="ltr">{item.key}</td>
                  <td className="px-2 py-2"><input aria-label="عنوان" disabled={!editable} value={d.title_fa} onChange={(e) => setDraft((x) => ({ ...x, [item.key]: { ...x[item.key], title_fa: e.target.value } }))} className={fieldClass} /></td>
                  <td className="px-2 py-2">
                    <select aria-label="واحد خروجی" disabled={locked} value={d.output_unit} onChange={(e) => setDraft((x) => ({ ...x, [item.key]: { ...x[item.key], output_unit: e.target.value } }))} className={fieldClass}>
                      {UNIT_OPTIONS.filter((u) => DIMENSION_BY_UNIT[u] === item.dimension).map((u) => <option key={u} value={u}>{UNIT_LABELS[u]}</option>)}
                    </select>
                  </td>
                  <td className="px-2 py-2"><input aria-label="اعشار" type="number" min={0} max={6} disabled={!editable} value={d.decimals} onChange={(e) => setDraft((x) => ({ ...x, [item.key]: { ...x[item.key], decimals: Number(e.target.value) } }))} className={`${fieldClass} w-20`} /></td>
                  <td className="px-2 py-2"><input aria-label="فعال" type="checkbox" disabled={!editable} checked={d.is_active} onChange={(e) => setDraft((x) => ({ ...x, [item.key]: { ...x[item.key], is_active: e.target.checked } }))} className="accent-teal-600" /></td>
                  <td className="px-2 py-2">{editable && draft[item.key] && <Button size="sm" onClick={() => void save(item)}>ذخیره</Button>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {editable && (
        <Card title="افزودن آیتم">
          <div className="grid gap-2 md:grid-cols-5">
            <input aria-label="کلید انگلیسی" dir="ltr" placeholder="gabion" value={adding.key} onChange={(e) => setAdding({ ...adding, key: e.target.value })} className={fieldClass} />
            <input aria-label="عنوان فارسی" placeholder="گابیون" value={adding.title_fa} onChange={(e) => setAdding({ ...adding, title_fa: e.target.value })} className={fieldClass} />
            <select aria-label="واحد" value={adding.output_unit} onChange={(e) => setAdding({ ...adding, output_unit: e.target.value })} className={fieldClass}>{UNIT_OPTIONS.map((u) => <option key={u} value={u}>{UNIT_LABELS[u]}</option>)}</select>
            <input aria-label="اعشار" type="number" min={0} max={6} value={adding.decimals} onChange={(e) => setAdding({ ...adding, decimals: Number(e.target.value) })} className={fieldClass} />
            <Button onClick={() => void create()} disabled={!adding.key || !adding.title_fa}>افزودن</Button>
          </div>
        </Card>
      )}
    </div>
  );
}

function LexiconSection({ editable }: { editable: boolean }) {
  const { data, error, reload } = useLoad(() => volumeReportApi.settings.lexicon(), []);
  const [notice, setNotice] = useState<string | null>(null);
  const [phrases, setPhrases] = useState<Record<string, string>>({});
  const [adding, setAdding] = useState({ token: "", kind: "item_hint" as LexiconEntry["kind"], phrases: "" });
  const split = (text: string) => text.split(/[،,\n]/).map((p) => p.trim()).filter(Boolean);

  async function save(entry: LexiconEntry) {
    try { await volumeReportApi.settings.updateLexicon({ token: entry.token, kind: entry.kind, is_active: entry.is_active, phrases: split(phrases[entry.token] ?? entry.phrases.join("، ")) }); setNotice("ذخیره شد."); setPhrases((p) => omit(p, entry.token)); reload(); }
    catch (e) { setNotice(friendlyErrorMessage(e, "ذخیره ناموفق بود.")); }
  }
  async function add() {
    try { await volumeReportApi.settings.createLexicon({ token: adding.token, kind: adding.kind, is_active: true, phrases: split(adding.phrases) }); setAdding({ token: "", kind: "item_hint", phrases: "" }); setNotice("توکن افزوده شد."); reload(); }
    catch (e) { setNotice(friendlyErrorMessage(e, "افزودن ناموفق بود.")); }
  }
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!data) return <LoadingBlock />;
  const KINDS: Record<LexiconEntry["kind"], string> = { item_hint: "نشانه‌ی آیتم", role: "نقش", hard_exclusion: "حذف قطعی", noise: "نویز" };
  return (
    <div className="space-y-3">
      <Notice message={notice} />
      <p className="text-xs text-slate-500">عبارت‌ها را با «،» جدا کنید. «حذف قطعی» ردیف را بدون پرسش از جمع آیتم‌ها خارج می‌کند (در کارت «سایر» همچنان دیده می‌شود)؛ تغییرات از اجرای بعدی اعمال می‌شود.</p>
      <div className="overflow-x-auto rounded-2xl border border-black/[0.06] bg-white">
        <table className="w-full min-w-[640px] text-xs">
          <thead className="bg-slate-50 text-slate-600"><tr>{["توکن", "نوع", "عبارت‌ها", ""].map((h) => <th key={h} className="px-2 py-2 text-start font-medium">{h}</th>)}</tr></thead>
          <tbody>
            {data.map((e) => (
              <tr key={e.token} className="border-t border-slate-100">
                <td className="px-2 py-2 font-mono text-[11px]" dir="ltr">{e.token}</td>
                <td className="px-2 py-2 whitespace-nowrap">{KINDS[e.kind]}</td>
                <td className="px-2 py-2"><textarea aria-label={`عبارت‌های ${e.token}`} rows={2} disabled={!editable} value={phrases[e.token] ?? e.phrases.join("، ")} onChange={(ev) => setPhrases((p) => ({ ...p, [e.token]: ev.target.value }))} className={fieldClass} /></td>
                <td className="px-2 py-2">{editable && phrases[e.token] !== undefined && <Button size="sm" onClick={() => void save(e)}>ذخیره</Button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editable && (
        <Card title="افزودن توکن">
          <div className="grid gap-2 md:grid-cols-4">
            <input aria-label="توکن" dir="ltr" placeholder="GABION" value={adding.token} onChange={(e) => setAdding({ ...adding, token: e.target.value.toUpperCase() })} className={fieldClass} />
            <select aria-label="نوع" value={adding.kind} onChange={(e) => setAdding({ ...adding, kind: e.target.value as LexiconEntry["kind"] })} className={fieldClass}>{Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            <input aria-label="عبارت‌ها" placeholder="گابیون، سبد سنگی" value={adding.phrases} onChange={(e) => setAdding({ ...adding, phrases: e.target.value })} className={fieldClass} />
            <Button onClick={() => void add()} disabled={!adding.token || !adding.phrases.trim()}>افزودن</Button>
          </div>
        </Card>
      )}
    </div>
  );
}

const PARAMS = [
  { key: "density_t_per_m3", label: "چگالی", unit: "t/m3" },
  { key: "thickness_m", label: "ضخامت", unit: "m" },
  { key: "cross_section_m2", label: "سطح مقطع", unit: "m2" },
] as const;

function ConversionsSection({ editable }: { editable: boolean }) {
  const { data, error, reload } = useLoad(async () => ({ conversions: await volumeReportApi.settings.conversions(), items: await volumeReportApi.settings.items() }), []);
  const [notice, setNotice] = useState<string | null>(null);
  const [form, setForm] = useState({ key: "density_t_per_m3", item_key: "", value: "" });

  async function save() {
    const param = PARAMS.find((p) => p.key === form.key)!;
    const value = Number(form.value.replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d))).replace("٫", "."));
    if (!Number.isFinite(value) || value <= 0) { setNotice("مقدار باید عددی بزرگ‌تر از صفر باشد."); return; }
    try { await volumeReportApi.settings.saveConversion({ key: form.key, item_key: form.item_key || null, value, unit: param.unit }); setForm({ ...form, value: "" }); setNotice("ذخیره شد؛ با «محاسبه‌ی مجدد» در گزارش‌ها اعمال می‌شود."); reload(); }
    catch (e) { setNotice(friendlyErrorMessage(e, "ذخیره ناموفق بود.")); }
  }

  async function remove(c: Conversion) {
    if (!window.confirm("این پارامتر تبدیل حذف شود؟")) return;
    try {
      await volumeReportApi.settings.deleteConversion(c.id);
      setNotice("پارامتر تبدیل حذف شد؛ با «محاسبه‌ی مجدد» در گزارش‌ها اعمال می‌شود.");
      reload();
    } catch (e) {
      setNotice(friendlyErrorMessage(e, "حذف ناموفق بود."));
    }
  }

  function edit(c: Conversion) {
    setForm({ key: c.key, item_key: c.item_key ?? "", value: String(c.value) });
  }

  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!data) return <LoadingBlock />;
  const title = (key: string | null) => (key ? data.items.find((i) => i.key === key)?.title_fa ?? key : "سراسری");
  return (
    <div className="space-y-3">
      <Notice message={notice} />
      <div className="overflow-x-auto rounded-2xl border border-black/[0.06] bg-white">
        <table className="w-full min-w-[480px] text-xs">
          <thead className="bg-slate-50 text-slate-600"><tr>{["پارامتر", "آیتم", "مقدار", "واحد", ...(editable ? ["عملیات"] : [])].map((h, i) => <th key={i} className="px-2 py-2 text-start font-medium">{h}</th>)}</tr></thead>
          <tbody>
            {data.conversions.length === 0 && <tr><td colSpan={editable ? 5 : 4} className="px-2 py-6 text-center text-slate-400">پارامتری ثبت نشده است.</td></tr>}
            {data.conversions.map((c: Conversion) => (
              <tr key={c.id} className="border-t border-slate-100">
                <td className="px-2 py-2">{PARAMS.find((p) => p.key === c.key)?.label ?? c.key}</td>
                <td className="px-2 py-2">{title(c.item_key)}{c.site_id ? " (کارگاه خاص)" : ""}</td>
                <td className="px-2 py-2" dir="ltr">{toFa(Number(c.value))}</td>
                <td className="px-2 py-2" dir="ltr">{c.unit}</td>
                {editable && (
                  <td className="px-2 py-2">
                    <div className="flex items-center gap-1">
                      <Button size="sm" variant="ghost" onClick={() => edit(c)}>ویرایش</Button>
                      <Button size="sm" variant="ghost" className="text-red-600 hover:text-red-700" onClick={() => void remove(c)}>حذف</Button>
                    </div>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editable && (
        <Card title="ثبت یا ویرایش پارامتر">
          <div className="grid gap-2 md:grid-cols-4">
            <select aria-label="پارامتر" value={form.key} onChange={(e) => setForm({ ...form, key: e.target.value })} className={fieldClass}>{PARAMS.map((p) => <option key={p.key} value={p.key}>{p.label} ({p.unit})</option>)}</select>
            <select aria-label="آیتم" value={form.item_key} onChange={(e) => setForm({ ...form, item_key: e.target.value })} className={fieldClass}>
              <option value="">سراسری</option>{data.items.filter((i) => !i.is_rollup).map((i) => <option key={i.key} value={i.key}>{i.title_fa}</option>)}
            </select>
            <input aria-label="مقدار" dir="ltr" inputMode="decimal" placeholder="2.35" value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} className={fieldClass} />
            <Button onClick={() => void save()} disabled={!form.value}>ذخیره</Button>
          </div>
        </Card>
      )}
    </div>
  );
}

const RULE_UNITS = ["m2", "m", "m3", "kg", "t"] as const;
const EMPTY_RULE = { id: "", item_key: "", site_id: "", name: "", phrases: "", source_unit: "m2", factor: "", priority: "0", is_active: true };

function toLatinNumber(text: string): number {
  return Number(text.replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d))).replace("٫", ".").replace("،", "."));
}

function RulesSection({ editable }: { editable: boolean }) {
  const { data, error, reload } = useLoad(async () => ({
    rules: await volumeReportApi.settings.itemRules(), items: await volumeReportApi.settings.items(), sites: await volumeReportApi.settings.sites(),
  }), []);
  const [notice, setNotice] = useState<string | null>(null);
  const [form, setForm] = useState(EMPTY_RULE);
  const split = (text: string) => text.split(/[،,\n]/).map((p) => p.trim()).filter(Boolean);

  async function save() {
    const factor = toLatinNumber(form.factor);
    if (!Number.isFinite(factor) || factor <= 0) { setNotice("ضریب باید عددی بزرگ‌تر از صفر باشد."); return; }
    const payload = {
      item_key: form.item_key, site_id: form.site_id || null, name: form.name.trim(), phrases: split(form.phrases), source_unit: form.source_unit,
      factor, priority: Number.isFinite(toLatinNumber(form.priority)) ? Math.trunc(toLatinNumber(form.priority)) : 0, is_active: form.is_active,
    };
    try {
      if (form.id) await volumeReportApi.settings.updateItemRule(form.id, payload); else await volumeReportApi.settings.createItemRule(payload);
      setForm(EMPTY_RULE); setNotice("ذخیره شد؛ با «محاسبه‌ی مجدد» در گزارش‌ها اعمال می‌شود."); reload();
    } catch (e) { setNotice(friendlyErrorMessage(e, "ذخیره ناموفق بود.")); }
  }
  async function remove(r: ItemRule) {
    if (!window.confirm("این قانون حذف شود؟")) return;
    try { await volumeReportApi.settings.deleteItemRule(r.id); setNotice("قانون حذف شد؛ با «محاسبه‌ی مجدد» در گزارش‌ها اعمال می‌شود."); reload(); }
    catch (e) { setNotice(friendlyErrorMessage(e, "حذف ناموفق بود.")); }
  }
  function edit(r: ItemRule) {
    setForm({ id: r.id, item_key: r.item_key ?? "", site_id: r.site_id ?? "", name: r.name, phrases: r.phrases.join("، "), source_unit: r.source_unit,
      factor: String(Number(r.factor)), priority: String(r.priority), is_active: r.is_active });
  }

  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!data) return <LoadingBlock />;
  const title = (key: string | null) => data.items.find((i) => i.key === key)?.title_fa ?? key ?? "—";
  const outUnit = (key: string) => data.items.find((i) => i.key === key)?.output_unit;
  const canSave = form.item_key && form.name.trim() && split(form.phrases).length > 0 && form.factor;
  return (
    <div className="space-y-3">
      <Notice message={notice} />
      <p className="text-xs text-slate-500">
        اگر شرح ردیفِ یک آیتم شامل یکی از عبارت‌ها باشد و واحدش با «واحد ردیف» برابر باشد، مقدار در ضریب ضرب و مستقیم به واحد خروجی آیتم تبدیل می‌شود
        (مثلاً هر ۱ مترمربع آبرو دالی = ۲ مترمکعب بتن). ردیف‌هایی که با هیچ قانونی جور نشوند مثل قبل محاسبه می‌شوند.
      </p>
      <div className="overflow-x-auto rounded-2xl border border-black/[0.06] bg-white">
        <table className="w-full min-w-[720px] text-xs">
          <thead className="bg-slate-50 text-slate-600"><tr>{["نام", "آیتم", "عبارت‌ها", "واحد ردیف", "ضریب", "اولویت", "وضعیت", ...(editable ? ["عملیات"] : [])].map((h, i) => <th key={i} className="px-2 py-2 text-start font-medium">{h}</th>)}</tr></thead>
          <tbody>
            {data.rules.length === 0 && <tr><td colSpan={editable ? 8 : 7} className="px-2 py-6 text-center text-slate-400">قانونی ثبت نشده است.</td></tr>}
            {data.rules.map((r) => (
              <tr key={r.id} className={`border-t border-slate-100 ${r.is_active ? "" : "opacity-50"}`}>
                <td className="px-2 py-2">{r.name}{r.site_id ? ` (${data.sites.find((s) => s.id === r.site_id)?.name ?? "کارگاه خاص"})` : ""}</td>
                <td className="px-2 py-2">{title(r.item_key)}</td>
                <td className="px-2 py-2">{r.phrases.join("، ")}</td>
                <td className="px-2 py-2">{UNIT_LABELS[r.source_unit] ?? r.source_unit}</td>
                <td className="px-2 py-2" dir="ltr">× {toFa(Number(r.factor))} → {r.item_key ? UNIT_LABELS[outUnit(r.item_key) ?? ""] ?? outUnit(r.item_key) : ""}</td>
                <td className="px-2 py-2">{toFa(r.priority)}</td>
                <td className="px-2 py-2">{r.is_active ? "فعال" : "غیرفعال"}</td>
                {editable && (
                  <td className="px-2 py-2">
                    <div className="flex items-center gap-1">
                      <Button size="sm" variant="ghost" onClick={() => edit(r)}>ویرایش</Button>
                      <Button size="sm" variant="ghost" className="text-red-600 hover:text-red-700" onClick={() => void remove(r)}>حذف</Button>
                    </div>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editable && (
        <Card title={form.id ? "ویرایش قانون" : "افزودن قانون"}>
          <div className="grid gap-2 md:grid-cols-4">
            <input aria-label="نام قانون" placeholder="آبرو دالی" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className={fieldClass} />
            <select aria-label="آیتم" value={form.item_key} onChange={(e) => setForm({ ...form, item_key: e.target.value })} className={fieldClass}>
              <option value="">آیتم…</option>{data.items.filter((i) => !i.is_rollup).map((i) => <option key={i.key} value={i.key}>{i.title_fa}</option>)}
            </select>
            <select aria-label="واحد ردیف" value={form.source_unit} onChange={(e) => setForm({ ...form, source_unit: e.target.value })} className={fieldClass}>
              {RULE_UNITS.map((u) => <option key={u} value={u}>{UNIT_LABELS[u]}</option>)}
            </select>
            <input aria-label="ضریب" dir="ltr" inputMode="decimal" placeholder="2" value={form.factor} onChange={(e) => setForm({ ...form, factor: e.target.value })} className={fieldClass} />
            <input aria-label="عبارت‌ها" className={`${fieldClass} md:col-span-2`} placeholder="آبرو دالی، آبرو از نوع دالی" value={form.phrases} onChange={(e) => setForm({ ...form, phrases: e.target.value })} />
            <select aria-label="کارگاه" value={form.site_id} onChange={(e) => setForm({ ...form, site_id: e.target.value })} className={fieldClass}>
              <option value="">همه‌ی کارگاه‌ها</option>{data.sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
            <input aria-label="اولویت" dir="ltr" inputMode="numeric" placeholder="0" value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })} className={fieldClass} />
            <label className="flex items-center gap-1.5 text-xs text-slate-600"><input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} className="accent-teal-600" /> فعال</label>
            <div className="flex gap-2 md:col-span-3 md:justify-end">
              {form.id && <Button variant="ghost" onClick={() => setForm(EMPTY_RULE)}>انصراف</Button>}
              <Button onClick={() => void save()} disabled={!canSave}>ذخیره</Button>
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}

function SitesSection({ editable }: { editable: boolean }) {
  const { data, error, reload } = useLoad(async () => ({ companies: await volumeReportApi.settings.companies(), sites: await volumeReportApi.settings.sites() }), []);
  const [notice, setNotice] = useState<string | null>(null);
  const [newCompany, setNewCompany] = useState("");
  const [editingCompany, setEditingCompany] = useState<string | null>(null);
  const [companyDraft, setCompanyDraft] = useState<{ color: string; logo_url: string }>({ color: "", logo_url: "" });
  const [codeDrafts, setCodeDrafts] = useState<Record<string, string>>({});

  async function setKind(site: Site, kind: SiteKind) {
    try { await volumeReportApi.settings.updateSite(site.id, { kind }); setNotice("نوع کارگاه تأیید شد؛ گزارش‌های قبلی را دوباره اجرا کنید."); reload(); }
    catch (e) { setNotice(friendlyErrorMessage(e, "ذخیره ناموفق بود.")); }
  }
  async function saveSiteCode(site: Site) {
    const raw = codeDrafts[site.id] ?? site.project_code ?? "";
    try {
      await volumeReportApi.settings.updateSite(site.id, { project_code: raw.trim() });
      setNotice(raw.trim() ? `کد پروژه واحد «${raw.trim()}» ذخیره شد.` : "کد پروژه پاک شد.");
      setCodeDrafts((prev) => omit(prev, site.id));
      reload();
    } catch (e) { setNotice(friendlyErrorMessage(e, "ذخیره‌ی کد پروژه ناموفق بود.")); }
  }
  async function addCompany() {
    try { await volumeReportApi.settings.createCompany(newCompany.trim()); setNewCompany(""); reload(); }
    catch (e) { setNotice(friendlyErrorMessage(e, "افزودن ناموفق بود.")); }
  }
  async function toggleCompany(c: Company) {
    try { await volumeReportApi.settings.updateCompany(c.id, { name: c.name, aliases: c.aliases, color: c.color ?? null, logo_url: c.logo_url ?? null, is_active: !c.is_active }); reload(); }
    catch (e) { setNotice(friendlyErrorMessage(e, "ذخیره ناموفق بود.")); }
  }
  async function saveCompanyVisual(c: Company) {
    try {
      await volumeReportApi.settings.updateCompany(c.id, {
        name: c.name, aliases: c.aliases, is_active: c.is_active,
        color: companyDraft.color.trim() || null,
        logo_url: companyDraft.logo_url.trim() || null,
      });
      setEditingCompany(null);
      setNotice(`مشخصات نمایشی «${c.name}» ذخیره شد.`);
      reload();
    } catch (e) { setNotice(friendlyErrorMessage(e, "ذخیره‌ی رنگ/لوگو ناموفق بود.")); }
  }
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!data) return <LoadingBlock />;
  return (
    <div className="space-y-4">
      <Notice message={notice} />
      <Card title="شرکت‌ها (رنگ و لوگو)">
        <ul className="divide-y divide-slate-100 text-sm">
          {data.companies.map((c, idx) => {
            const swatch = getCompanyColor(c.name, idx, c.color);
            const isEditing = editingCompany === c.id;
            return (
              <li key={c.id} className="space-y-2 py-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="flex items-center gap-2">
                    <span className="inline-block h-3.5 w-3.5 rounded-sm border border-black/10" style={{ backgroundColor: swatch }} title={c.color ? `رنگ تنظیم‌شده: ${c.color}` : "رنگ پیش‌فرض"} />
                    <span className={c.is_active ? "" : "text-slate-400 line-through"}>{c.name}</span>
                    {c.logo_url && <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500" dir="ltr">{c.logo_url}</span>}
                  </span>
                  {editable && (
                    <span className="flex items-center gap-1">
                      <Button size="sm" variant="ghost" onClick={() => {
                        if (isEditing) { setEditingCompany(null); return; }
                        setEditingCompany(c.id);
                        setCompanyDraft({ color: c.color ?? swatch, logo_url: c.logo_url ?? "" });
                      }}>{isEditing ? "انصراف" : "رنگ و لوگو"}</Button>
                      <Button size="sm" variant="ghost" onClick={() => void toggleCompany(c)}>{c.is_active ? "غیرفعال" : "فعال‌سازی"}</Button>
                    </span>
                  )}
                </div>
                {editable && isEditing && (
                  <div className="flex flex-wrap items-center gap-2 rounded-xl bg-slate-50 p-2.5 text-xs">
                    <label className="flex items-center gap-1.5 text-slate-600">
                      رنگ برند:
                      <input type="color" aria-label={`انتخاب رنگ ${c.name}`} value={/^#[0-9a-fA-F]{6}$/.test(companyDraft.color) ? companyDraft.color : swatch}
                        onChange={(e) => setCompanyDraft((d) => ({ ...d, color: e.target.value }))} className="h-7 w-9 cursor-pointer rounded border border-slate-200 bg-white" />
                      <input aria-label={`کد رنگ ${c.name}`} dir="ltr" value={companyDraft.color} placeholder="#d97706"
                        onChange={(e) => setCompanyDraft((d) => ({ ...d, color: e.target.value }))} className={`${fieldClass} w-24`} />
                    </label>
                    <label className="flex flex-1 items-center gap-1.5 text-slate-600">
                      مسیر لوگو:
                      <input aria-label={`مسیر لوگوی ${c.name}`} dir="ltr" value={companyDraft.logo_url} placeholder="/volume-reports/logo_abadgaran.png"
                        onChange={(e) => setCompanyDraft((d) => ({ ...d, logo_url: e.target.value }))} className={`${fieldClass} min-w-[200px]`} />
                    </label>
                    <Button size="sm" onClick={() => void saveCompanyVisual(c)}>ذخیره</Button>
                  </div>
                )}
              </li>
            );
          })}
          {data.companies.length === 0 && <li className="py-3 text-center text-xs text-slate-400">شرکتی ثبت نشده است.</li>}
        </ul>
        {editable && <div className="mt-3 flex gap-2"><input aria-label="نام شرکت" value={newCompany} onChange={(e) => setNewCompany(e.target.value)} placeholder="نام شرکت جدید" className={fieldClass} /><Button disabled={!newCompany.trim()} onClick={() => void addCompany()}>افزودن</Button></div>}
      </Card>
      <Card title="کارگاه‌ها، نوع و کد پروژه واحد">
        {data.sites.length === 0 ? <EmptyState title="کارگاهی هنوز شناسایی نشده است" hint="پس از اولین اجرا، کارگاه‌ها از روی عنوان شیت‌ها ساخته می‌شوند." /> : (
          <ul className="divide-y divide-slate-100 text-sm">
            {data.sites.map((s) => {
              const draftCode = codeDrafts[s.id] ?? s.project_code ?? "";
              const codeDirty = draftCode.trim() !== (s.project_code ?? "");
              return (
                <li key={s.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <span>
                    {s.name}
                    <span className="ms-2 text-xs text-slate-400">{data.companies.find((c) => c.id === s.company_id)?.name}</span>
                    {!editable && s.project_code && <span className="ms-2 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600" dir="ltr">{s.project_code}</span>}
                  </span>
                  <span className="flex flex-wrap items-center gap-2">
                    {editable && (
                      <span className="flex items-center gap-1">
                        <input aria-label={`کد پروژه ${s.name}`} dir="ltr" value={draftCode} placeholder="کد پروژه (مثلاً PRJ-01)"
                          onChange={(e) => setCodeDrafts((prev) => ({ ...prev, [s.id]: e.target.value }))} className={`${fieldClass} w-36 text-xs`} />
                        {codeDirty && <Button size="sm" variant="secondary" onClick={() => void saveSiteCode(s)}>ثبت کد</Button>}
                      </span>
                    )}
                    {!s.kind_confirmed && <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] text-amber-800">تأییدنشده</span>}
                    <select aria-label={`نوع ${s.name}`} disabled={!editable} value={s.kind} onChange={(e) => void setKind(s, e.target.value as SiteKind)} className={`${fieldClass} w-32`}>
                      {(Object.keys(SITE_KIND_LABELS) as SiteKind[]).map((k) => <option key={k} value={k}>{SITE_KIND_LABELS[k]}</option>)}
                    </select>
                    {editable && !s.kind_confirmed && <Button size="sm" variant="secondary" onClick={() => void setKind(s, s.kind)}>تأیید</Button>}
                  </span>
                </li>
              );
            })}
          </ul>
        )}
      </Card>
    </div>
  );
}

const THRESHOLD_FIELDS: { key: keyof InsightThresholds; label: string; hint: string; step: string; min: number; max: number }[] = [
  { key: "spi_red_below", label: "آستانه‌ی قرمز SPI (کمتر از)", hint: "مقدار پیش‌فرض: ۰٫۹", step: "0.05", min: 0.05, max: 1.95 },
  { key: "spi_yellow_below", label: "آستانه‌ی زرد SPI (کمتر از)", hint: "بین قرمز و این عدد زرد، بالاتر سبز (پیش‌فرض: ۱٫۱)", step: "0.05", min: 0.05, max: 1.95 },
  { key: "cpi_red_below", label: "آستانه‌ی قرمز CPI (کمتر از)", hint: "مقدار پیش‌فرض: ۰٫۹", step: "0.05", min: 0.05, max: 1.95 },
  { key: "cpi_yellow_below", label: "آستانه‌ی زرد CPI (کمتر از)", hint: "بین قرمز و این عدد زرد، بالاتر سبز (پیش‌فرض: ۱٫۱)", step: "0.05", min: 0.05, max: 1.95 },
  { key: "bias_alert_pct", label: "آستانه‌ی هشدار بایاس پیش‌بینی (%)", hint: "عبور قدر مطلق خطا از این درصد (پیش‌فرض: ۱۵٪)", step: "1", min: 1, max: 100 },
  { key: "bias_streak_weeks", label: "تعداد هفته‌ی پیاپی برای هشدار بایاس", hint: "تعداد هفته‌های متوالی فراتر از آستانه (پیش‌فرض: ۳)", step: "1", min: 1, max: 12 },
  { key: "forecast_vs_realization_pct", label: "اختلاف مجاز پیش‌بینی با تحقق ۴ هفته (%)", hint: "برای قواعد هشدار زودهنگام (پیش‌فرض: ۳۰٪)", step: "1", min: 1, max: 200 },
  { key: "machine_broken_share_pct", label: "آستانه‌ی سهم ساعت خرابی ماشین‌آلات (%)", hint: "برای هشدار نگهداری (پیش‌فرض: ۲۰٪)", step: "1", min: 1, max: 100 },
  { key: "ev_weekly_drop_pct", label: "آستانه‌ی سقوط هفتگی EV (%)", hint: "کاهش نسبت به هفته‌ی قبل (پیش‌فرض: ۳۰٪)", step: "1", min: 1, max: 100 },
];

function ThresholdsSection({ editable }: { editable: boolean }) {
  const { data, error, reload } = useLoad(() => volumeReportApi.settings.thresholds(), []);
  const [draft, setDraft] = useState<Partial<Record<keyof InsightThresholds, string>>>({});
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  async function save() {
    if (!data) return;
    setSaving(true);
    setNotice(null);
    try {
      const patch: Partial<InsightThresholds> = {};
      for (const f of THRESHOLD_FIELDS) {
        const text = draft[f.key];
        if (text === undefined) continue;
        const n = toLatinNumber(text);
        if (!Number.isFinite(n)) throw new Error(`مقدار «${f.label}» معتبر نیست.`);
        patch[f.key] = (f.key === "bias_streak_weeks" ? Math.round(n) : n) as never;
      }
      await volumeReportApi.settings.updateThresholds(patch);
      setDraft({});
      setNotice("آستانه‌های مدیریتی ذخیره شد؛ داشبورد، گزارش هفتگی و هشدارها بلافاصله از مقادیر جدید استفاده می‌کنند.");
      reload();
    } catch (e) {
      setNotice(friendlyErrorMessage(e, "ذخیره‌ی آستانه‌ها ناموفق بود."));
    } finally {
      setSaving(false);
    }
  }

  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!data) return <LoadingBlock />;
  const hasChanges = Object.keys(draft).length > 0;
  return (
    <div className="space-y-4">
      <Notice message={notice} />
      <Card title="آستانه‌های چراغ‌راهنما و هشدارهای مدیریتی" actions={editable ? <Button size="sm" disabled={!hasChanges} isLoading={saving} onClick={() => void save()}>ذخیره‌ی تغییرات</Button> : undefined}>
        <p className="mb-3 text-xs text-slate-500">این مقادیر در کل سیستم (داشبورد پایش، گزارش هفتگی خودکار و قواعد هشدار) به‌عنوان پارامتر مرکزی اعمال می‌شوند.</p>
        <div className="grid gap-3 md:grid-cols-2">
          {THRESHOLD_FIELDS.map((f) => {
            const val = draft[f.key] ?? String(data[f.key]);
            return (
              <label key={f.key} className="block rounded-xl border border-slate-100 bg-slate-50/60 p-3 text-xs">
                <span className="font-medium text-slate-800">{f.label}</span>
                <span className="mt-0.5 block text-[10px] text-slate-500">{f.hint}</span>
                <input
                  type="number"
                  step={f.step}
                  min={f.min}
                  max={f.max}
                  dir="ltr"
                  disabled={!editable}
                  value={val}
                  onChange={(e) => setDraft((prev) => ({ ...prev, [f.key]: e.target.value }))}
                  className={`${fieldClass} mt-1.5`}
                />
              </label>
            );
          })}
        </div>
      </Card>
    </div>
  );
}

function DecisionsSection() {
  const [query, setQuery] = useState("");
  const [includeRevoked, setIncludeRevoked] = useState(false);
  const { data, error, reload } = useLoad(() => volumeReportApi.settings.decisions(query || undefined, includeRevoked), [query, includeRevoked]);
  const [notice, setNotice] = useState<string | null>(null);
  const { data: items } = useLoad(() => volumeReportApi.catalog(), []);

  async function revoke(d: DecisionRow) {
    if (!window.confirm("این تصمیم لغو شود؟ از اجرای بعدی دیگر خودکار اعمال نمی‌شود.")) return;
    try { await volumeReportApi.settings.revokeDecision(d.id); setNotice("تصمیم لغو شد."); reload(); }
    catch (e) { setNotice(friendlyErrorMessage(e, "لغو ناموفق بود.")); }
  }
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  return (
    <div className="space-y-3">
      <Notice message={notice} />
      <div className="flex flex-wrap items-center gap-3">
        <input aria-label="جست‌وجو" placeholder="جست‌وجو در شرح…" value={query} onChange={(e) => setQuery(e.target.value)} className={`${fieldClass} max-w-xs`} />
        <label className="flex items-center gap-1.5 text-xs text-slate-600"><input type="checkbox" checked={includeRevoked} onChange={(e) => setIncludeRevoked(e.target.checked)} className="accent-teal-600" /> نمایش لغوشده‌ها</label>
      </div>
      {!data ? <LoadingBlock /> : data.length === 0 ? <EmptyState title="تصمیمی در حافظه نیست" hint="با تأیید «سراسری» در بازبینی، تصمیم‌ها اینجا جمع می‌شوند." /> : (
        <div className="overflow-x-auto rounded-2xl border border-black/[0.06] bg-white">
          <table className="w-full min-w-[760px] text-xs">
            <thead className="bg-slate-50 text-slate-600"><tr>{["شرح", "واحد", "کارگاه", "تصمیم", "نقش", "استفاده", "تأیید", ""].map((h) => <th key={h} className="px-2 py-2 text-start font-medium">{h}</th>)}</tr></thead>
            <tbody>
              {data.map((d) => (
                <tr key={d.id} className={`border-t border-slate-100 ${d.revoked_at ? "opacity-50" : ""}`}>
                  <td className="px-2 py-2">{d.description}</td>
                  <td className="px-2 py-2" dir="ltr">{d.unit}</td>
                  <td className="px-2 py-2">{SITE_KIND_LABELS[d.site_kind]}</td>
                  <td className="px-2 py-2">{d.item_key ? (items?.find((i) => i.key === d.item_key)?.title_fa ?? d.item_key) : d.disposition === "excluded" ? "حذف" : d.disposition}</td>
                  <td className="px-2 py-2">{ROLE_LABELS[d.role]}</td>
                  <td className="px-2 py-2">{toFa(d.hits)}</td>
                  <td className="px-2 py-2 whitespace-nowrap">{formatJalaliDateTime(d.confirmed_at)}</td>
                  <td className="px-2 py-2">{d.revoked_at ? <span className="text-slate-500">لغو شده</span> : <Button size="sm" variant="ghost" className="text-red-600" onClick={() => void revoke(d)}>لغو</Button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

/** Global settings. Everyone may read the catalog/parameters/sites; writing (and the decision memory) is for admins and team leaders. */
export function SettingsPanel({ canEdit }: { canEdit: boolean }) {
  const [section, setSection] = useState<Section>("items");
  const tabs: { id: Section; label: string }[] = [
    { id: "items", label: "کاتالوگ آیتم‌ها" }, { id: "lexicon", label: "واژگان" }, { id: "conversions", label: "پارامترهای تبدیل" }, { id: "rules", label: "قوانین آیتم" }, { id: "sites", label: "کارگاه‌ها و شرکت‌ها" },
    { id: "thresholds", label: "آستانه‌های مدیریتی" },
    ...(canEdit ? [{ id: "decisions" as const, label: "حافظه‌ی تصمیم‌ها" }] : []),
  ];
  return (
    <div className="space-y-4">
      {!canEdit && <p className="rounded-xl bg-slate-100 px-4 py-2 text-xs text-slate-600">ویرایش تنظیمات فقط برای مدیر یا سرپرست تیم ممکن است؛ شما فقط می‌توانید آن‌ها را ببینید.</p>}
      <Tabs<Section> tabs={tabs} value={section} onChange={setSection} />
      {section === "items" && <ItemsSection editable={canEdit} />}
      {section === "lexicon" && <LexiconSection editable={canEdit} />}
      {section === "conversions" && <ConversionsSection editable={canEdit} />}
      {section === "rules" && <RulesSection editable={canEdit} />}
      {section === "sites" && <SitesSection editable={canEdit} />}
      {section === "thresholds" && <ThresholdsSection editable={canEdit} />}
      {section === "decisions" && canEdit && <DecisionsSection />}
    </div>
  );
}
