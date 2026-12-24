"use client";

import { useCallback, useEffect, useState } from "react";
import { Button } from "@/shared/components/ui/Button";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";
import type { CostSummary, ModelPrice, QuotaOverview } from "@/shared/types";
import { ProgressBar, StatusPill } from "@/shared/ui";
import { adminApi } from "../api/adminApi";
import { Disclosure, Field, Notice, PanelHeading, Segmented } from "./ui";
import { PURPOSE_LABEL, WINDOW_LABEL, parseAmount, usd } from "../lib/quotaFormat";

const ROLES = [{ key: "user", label: "کاربر" }, { key: "admin", label: "مدیر" }] as const;
const FIELDS = [{ key: "five_hour_usd", label: WINDOW_LABEL.five_hour }, { key: "weekly_usd", label: WINDOW_LABEL.weekly }, { key: "monthly_usd", label: WINDOW_LABEL.monthly }] as const;
type PlanKey = (typeof FIELDS)[number]["key"];

/** Cost management: plans per role, the enforcement switch, the setup pool, the organisation cap, model prices and the last 30
 *  days' cost. Everyone with the admin panel reads it; only `canEdit` (super admin) writes (the server enforces the same). */
export function QuotaAdminPanel({ canEdit }: { canEdit: boolean }) {
  const [overview, setOverview] = useState<QuotaOverview | null>(null);
  const [prices, setPrices] = useState<ModelPrice[]>([]);
  const [summary, setSummary] = useState<CostSummary | null>(null);
  const [plans, setPlans] = useState<Record<string, Record<PlanKey, string>>>({});
  const [poolBudget, setPoolBudget] = useState("");
  const [orgCap, setOrgCap] = useState("");
  const [priceDraft, setPriceDraft] = useState<Record<string, { input: string; output: string; page: string }>>({});
  const [newModel, setNewModel] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [view, setView] = useState<"overview" | "plans" | "prices">("overview");

  const apply = useCallback((data: QuotaOverview) => {
    setOverview(data);
    setPlans(Object.fromEntries(ROLES.map(({ key }) => [key, Object.fromEntries(FIELDS.map(({ key: f }) => [f, String(data.plans[key]?.[f] ?? "")]))])) as Record<string, Record<PlanKey, string>>);
    setPoolBudget(String(data.setup_pool.budget_usd));
    setOrgCap(data.org.monthly_cap_usd === null ? "" : String(data.org.monthly_cap_usd));
  }, []);

  const load = useCallback(async () => {
    try {
      const [o, p, s] = await Promise.all([adminApi.quotaOverview(), adminApi.modelPrices(), adminApi.costSummary(30)]);
      apply(o); setPrices(p); setSummary(s);
      setPriceDraft(Object.fromEntries(p.map((row) => [row.model, { input: String(row.input_per_m), output: String(row.output_per_m), page: row.per_page_usd === null ? "" : String(row.per_page_usd) }])));
      setError(null);
    } catch (err) { setError(friendlyErrorMessage(err, "دریافت اطلاعات هزینه ناموفق بود.")); }
  }, [apply]);
  useEffect(() => { const timer = window.setTimeout(() => void load(), 0); return () => window.clearTimeout(timer); }, [load]);

  async function run(action: () => Promise<QuotaOverview | unknown>, reload = false) {
    setBusy(true);
    try {
      const result = await action();
      if (reload) await load(); else if (result && typeof result === "object" && "plans" in result) apply(result as QuotaOverview);
      setError(null);
    } catch (err) { setError(friendlyErrorMessage(err, "ذخیره ناموفق بود.")); } finally { setBusy(false); }
  }

  const savePlan = (role: string) => {
    const values = FIELDS.map(({ key }) => parseAmount(plans[role]?.[key] ?? ""));
    if (values.some((v) => v === null || Number.isNaN(v) || v <= 0)) return setError("سقف‌های پلن باید عدد مثبت (دلار) باشند.");
    if (!(values[0]! <= values[1]! && values[1]! <= values[2]!)) return setError("ترتیب سقف‌ها باید ۵ ساعت ≤ هفته ≤ ماه باشد.");
    void run(() => adminApi.setQuotaPlan(role, { five_hour_usd: values[0]!, weekly_usd: values[1]!, monthly_usd: values[2]! }));
  };
  const savePrice = (model: string, draft: { input: string; output: string; page: string }) => {
    const [input, output, page] = [parseAmount(draft.input) ?? 0, parseAmount(draft.output) ?? 0, parseAmount(draft.page)];
    if ([input, output].some(Number.isNaN) || Number.isNaN(page)) return setError("قیمت‌ها باید عدد (دلار) باشند.");
    void run(() => adminApi.setModelPrice(model, { input_per_m: input, output_per_m: output, per_page_usd: page }), true);
  };

  if (!overview) return <div className="ad-card">{error ? <Notice>{error}</Notice> : <p className="text-sm text-[var(--text-muted)]">در حال بارگذاری مدیریت هزینه…</p>}</div>;
  const { setup_pool: pool, org } = overview;
  const orgPercent = org.monthly_cap_usd ? Math.min(100, Math.round((org.month_used_usd / org.monthly_cap_usd) * 100)) : 0;
  const poolPercent = pool.budget_usd ? Math.min(100, Math.round((pool.used_usd / pool.budget_usd) * 100)) : 0;
  const top = <T,>(rows: T[]) => rows.slice(0, 6);
  const bars = (rows: { label: string; cost: number }[]) => {
    const max = Math.max(...rows.map((r) => r.cost), 0.0001);
    return rows.length === 0 ? <p className="text-xs text-[var(--text-muted)]">دادهای نیست.</p> : <ul className="ad-bars">{rows.map((r) => <li key={r.label}><div className="ad-bars__head"><span className="min-w-0 truncate" dir="auto">{r.label}</span><b>{usd(r.cost)}</b></div><ProgressBar value={(r.cost / max) * 100} label={r.label} /></li>)}</ul>;
  };

  return <div className="ad-stack">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <Segmented label="بخش هزینه" value={view} onChange={setView} options={[{ value: "overview", label: "نمای کلی" }, { value: "plans", label: "پلن‌ها" }, { value: "prices", label: "قیمت مدل‌ها" }]} />
      <div className="flex items-center gap-2">
        <StatusPill tone={overview.enforced ? "mint" : "neutral"}>{overview.enforced ? "سقف اعمال می‌شود" : "فقط پایش (shadow)"}</StatusPill>
        {canEdit && <Button type="button" size="sm" variant={overview.enforced ? "ghost" : "secondary"} disabled={busy} onClick={() => { if (overview.enforced || window.confirm("با روشن‌کردن، کاربران با رسیدن به سقف مسدود می‌شوند. ادامه می‌دهید؟")) void run(() => adminApi.setQuotaEnforced(!overview.enforced)); }}>{overview.enforced ? "خاموش‌کردن اعمال سقف" : "روشن‌کردن اعمال سقف"}</Button>}
      </div>
    </div>
    {error && <Notice>{error}</Notice>}
    {!canEdit && <Notice tone="warn">فقط مدیر ارشد می‌تواند این بخش را تغییر دهد؛ شما اطلاعات را می‌بینید.</Notice>}

    {view === "overview" && <>
      <div className="ad-grid-2">
        <section className="ad-card">
          <PanelHeading title="سقف کل سازمان" description="ماه شمسی جاری؛ با رسیدن به سقف همه جز مدیر ارشد متوقف می‌شوند." />
          <p className="ad-stat__value">{usd(org.month_used_usd)}</p>
          {org.monthly_cap_usd !== null
            ? <><ProgressBar className="my-2" value={orgPercent} label="مصرف ماهانهٔ سازمان" tone={orgPercent >= 100 ? "danger" : orgPercent >= 80 ? "violet" : "mint"} /><p className="ad-stat__detail">{(org.percent ?? 0).toLocaleString("fa-IR")}٪ از سقف {usd(org.monthly_cap_usd)}</p></>
            : <p className="ad-stat__detail">سقفی تعیین نشده است.</p>}
          {org.percent !== null && org.percent >= 80 && <div className="mt-3"><Notice tone="warn">مصرف سازمان از ۸۰٪ سقف گذشته است.</Notice></div>}
          {canEdit && <div className="mt-4"><Disclosure title="ویرایش سقف"><div className="ad-form-row">
            <Field label="سقف ماهانه (دلار)" hint="خالی = بدون سقف"><input className="ad-input" aria-label="سقف ماهانه‌ی کل سازمان (دلار)" inputMode="decimal" placeholder="بدون سقف" value={orgCap} onChange={(event) => setOrgCap(event.target.value)} /></Field>
            <Button type="button" variant="secondary" disabled={busy} onClick={() => { const v = parseAmount(orgCap); if (Number.isNaN(v) || (v !== null && v <= 0)) return setError("سقف باید عدد مثبت یا خالی باشد."); void run(() => adminApi.setOrgCap(v)); }}>ذخیره</Button>
          </div></Disclosure></div>}
        </section>
        <section className="ad-card">
          <PanelHeading title="اعتبار مشترک راه‌اندازی" description="هزینهٔ OCR و embedding اسناد پروژه تا وقتی روشن است از این اعتبار کم می‌شود، نه از سهمیهٔ آپلودکننده." actions={<StatusPill tone={pool.enabled ? "mint" : "neutral"}>{pool.enabled ? "روشن" : "خاموش"}</StatusPill>} />
          <p className="ad-stat__value">{usd(pool.used_usd)}</p>
          <ProgressBar className="my-2" value={poolPercent} label="مصرف اعتبار راه‌اندازی" tone={poolPercent >= 100 ? "danger" : poolPercent >= 80 ? "violet" : "mint"} />
          <p className="ad-stat__detail">از {usd(pool.budget_usd)} · مانده {usd(pool.remaining_usd)}</p>
          {canEdit && <div className="mt-4"><Disclosure title="ویرایش اعتبار"><div className="ad-form-row">
            <Field label="بودجهٔ کل (دلار)"><input className="ad-input" aria-label="بودجه‌ی اعتبار راه‌اندازی (دلار)" inputMode="decimal" value={poolBudget} onChange={(event) => setPoolBudget(event.target.value)} /></Field>
            <Button type="button" variant="secondary" disabled={busy} onClick={() => { const v = parseAmount(poolBudget); if (v === null || Number.isNaN(v) || v <= 0) return setError("بودجه باید عدد مثبت باشد."); void run(() => adminApi.setSetupPool({ budget_usd: v })); }}>ذخیره</Button>
            <Button type="button" variant="ghost" disabled={busy} onClick={() => void run(() => adminApi.setSetupPool({ enabled: !pool.enabled }))}>{pool.enabled ? "خاموش‌کردن" : "روشن‌کردن"}</Button>
          </div></Disclosure></div>}
        </section>
      </div>

      {summary && <section className="ad-card">
        <PanelHeading title={`هزینهٔ ${summary.days.toLocaleString("fa-IR")} روز اخیر`} description={<>جمع کل: <b className="text-[var(--text-primary)]">{usd(summary.total_usd)}</b></>} />
        <div className="ad-grid-3" style={{ gap: "var(--sp-5)" }}>
          <div><p className="ad-section-title">بر اساس هدف</p>{bars(top(summary.by_purpose.map((r) => ({ label: PURPOSE_LABEL[r.purpose] ?? r.purpose, cost: r.cost_usd }))))}</div>
          <div><p className="ad-section-title">بر اساس مدل</p>{bars(top(summary.by_model.map((r) => ({ label: r.model, cost: r.cost_usd }))))}</div>
          <div><p className="ad-section-title">پرمصرف‌ترین کاربران</p>{bars(top(summary.by_user.map((r) => ({ label: r.email, cost: r.cost_usd }))))}</div>
        </div>
      </section>}
    </>}

    {view === "plans" && <section className="ad-card">
      <PanelHeading title="پلن هر نقش (دلار)" description="سقف هر کاربر در سه بازه از مجموع هزینهٔ چت، OCR و embedding او حساب می‌شود. استثنای هر کاربر را در تب «کاربران» تنظیم کنید. مدیر ارشد هرگز محدود نمی‌شود." />
      <div className="ad-table-wrap"><table className="ad-table">
        <thead><tr><th>نقش</th>{FIELDS.map((f) => <th key={f.key}>{f.label}</th>)}{canEdit && <th aria-label="ذخیره" />}</tr></thead>
        <tbody>{ROLES.map(({ key, label }) => <tr key={key}>
          <td className="font-medium">{label}</td>
          {FIELDS.map(({ key: f, label: fieldLabel }) => <td key={f}><input className="ad-input" aria-label={`${label} ${fieldLabel} (دلار)`} inputMode="decimal" disabled={!canEdit} value={plans[key]?.[f] ?? ""} onChange={(event) => setPlans((c) => ({ ...c, [key]: { ...c[key]!, [f]: event.target.value } }))} /></td>)}
          {canEdit && <td><Button type="button" size="sm" variant="secondary" disabled={busy} onClick={() => savePlan(key)}>ذخیره</Button></td>}
        </tr>)}</tbody>
      </table></div>
    </section>}

    {view === "prices" && <section className="ad-card">
      <PanelHeading title="قیمت مدل‌ها" description="دلار به‌ازای هر ۱ میلیون توکن؛ OCR صفحه‌ای به‌ازای هر صفحه. مدلی که اینجا نباشد با گران‌ترین قیمت جدول حساب می‌شود، نه رایگان." />
      <div className="ad-table-wrap"><table className="ad-table">
        <thead><tr><th>مدل</th><th>ورودی</th><th>خروجی</th><th>هر صفحه</th>{canEdit && <th aria-label="ذخیره" />}</tr></thead>
        <tbody>{prices.map((row) => { const draft = priceDraft[row.model] ?? { input: "", output: "", page: "" }; const set = (patch: Partial<typeof draft>) => setPriceDraft((c) => ({ ...c, [row.model]: { ...draft, ...patch } })); return <tr key={row.model}>
          <td className="font-mono text-xs" dir="ltr" style={{ textAlign: "start", overflowWrap: "anywhere" }}>{row.model}</td>
          <td><input className="ad-input" aria-label={`قیمت ورودی ${row.model}`} inputMode="decimal" disabled={!canEdit} value={draft.input} onChange={(event) => set({ input: event.target.value })} /></td>
          <td><input className="ad-input" aria-label={`قیمت خروجی ${row.model}`} inputMode="decimal" disabled={!canEdit} value={draft.output} onChange={(event) => set({ output: event.target.value })} /></td>
          <td><input className="ad-input" aria-label={`قیمت هر صفحه ${row.model}`} inputMode="decimal" placeholder="—" disabled={!canEdit} value={draft.page} onChange={(event) => set({ page: event.target.value })} /></td>
          {canEdit && <td><Button type="button" size="sm" variant="secondary" disabled={busy} onClick={() => savePrice(row.model, draft)}>ذخیره</Button></td>}
        </tr>; })}</tbody>
      </table></div>
      {canEdit && <div className="ad-form-row mt-4">
        <Field label="افزودن مدل جدید" className="ad-field--grow"><input className="ad-input ad-input--ltr" aria-label="نام مدل جدید" dir="ltr" placeholder="mistral-ocr-latest" value={newModel} onChange={(event) => setNewModel(event.target.value)} /></Field>
        <Button type="button" variant="secondary" disabled={busy || !newModel.trim()} onClick={() => { const model = newModel.trim(); setNewModel(""); setPriceDraft((c) => ({ ...c, [model]: { input: "0", output: "0", page: "" } })); setPrices((c) => c.some((p) => p.model === model) ? c : [...c, { model, input_per_m: 0, output_per_m: 0, per_page_usd: null, updated_at: "" }]); }}>افزودن ردیف</Button>
      </div>}
    </section>}
  </div>;
}
