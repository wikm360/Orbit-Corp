"use client";

import { useState } from "react";
import { Button } from "@/shared/components/ui/Button";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";
import type { AccessPreset, CapabilityInfo } from "@/shared/lib/workspaceApi";
import { StatusPill } from "@/shared/ui";
import { adminApi } from "../api/adminApi";
import { EmptyHint, Field, Notice, PanelHeading, SwitchRow } from "./ui";

interface Draft { id: string | null; name: string; description: string; capabilities: string[] }
const EMPTY: Draft = { id: null, name: "", description: "", capabilities: [] };

/** Named bundles of plain capabilities, applied to many users from the Users tab («انتخاب گروهی»). */
export function PresetsTab({ presets, capabilities, canEdit, onChanged }: { presets: AccessPreset[]; capabilities: CapabilityInfo[]; canEdit: boolean; onChanged: () => Promise<void> }) {
  const [draft, setDraft] = useState<Draft | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const plain = capabilities.filter((c) => c.scoped_types.length === 0);
  const label = (key: string) => capabilities.find((c) => c.key === key)?.label ?? key;

  function toggle(cap: CapabilityInfo, on: boolean) {
    setDraft((d) => {
      if (!d) return d;
      let next = on ? [...new Set([...d.capabilities, cap.key, ...cap.requires])] : d.capabilities.filter((k) => k !== cap.key);
      if (!on) next = next.filter((k) => !(capabilities.find((c) => c.key === k)?.requires ?? []).includes(cap.key)); // dependents go too
      return { ...d, capabilities: next };
    });
  }

  async function save() {
    if (!draft) return;
    setBusy(true);
    try { await adminApi.savePreset(draft.id, { name: draft.name, description: draft.description.trim() || null, capabilities: draft.capabilities }); await onChanged(); setDraft(null); setError(null); }
    catch (err) { setError(friendlyErrorMessage(err, "ذخیرهٔ قالب ناموفق بود.")); }
    finally { setBusy(false); }
  }
  async function remove(preset: AccessPreset) {
    if (!window.confirm(`قالب «${preset.name}» حذف شود؟ دسترسی کاربرانی که قبلاً اعمال شده تغییری نمی‌کند.`)) return;
    try { await adminApi.deletePreset(preset.id); await onChanged(); } catch (err) { setError(friendlyErrorMessage(err, "حذف قالب ناموفق بود.")); }
  }

  return <div className="ad-stack">
    <section className="ad-card">
      <PanelHeading title="قالب‌های دسترسی" description="مجموعه‌ای از دسترسی‌ها با یک نام (مثلاً «ناظر» یا «مالی»). برای اعمال روی چند نفر، در تب «کاربران» گزینهٔ «انتخاب گروهی» را بزنید."
        actions={canEdit && !draft && <Button type="button" onClick={() => setDraft({ ...EMPTY })}>قالب جدید</Button>} />
      {error && <Notice>{error}</Notice>}
      {presets.length === 0 && !draft && <EmptyHint>هنوز قالبی ساخته نشده است.</EmptyHint>}
      <div className="flex flex-col gap-2">{presets.map((preset) => <div key={preset.id} className="ad-switch-row" style={{ cursor: "default", alignItems: "flex-start" }}>
        <div className="min-w-0">
          <p className="ad-switch-row__label">{preset.name}</p>
          {preset.description && <p className="ad-switch-row__desc">{preset.description}</p>}
          <div className="mt-2 flex flex-wrap gap-1.5">{preset.capabilities.length === 0 ? <span className="ad-switch-row__note">بدون دسترسی</span> : preset.capabilities.map((key) => <StatusPill key={key} tone="mint">{label(key)}</StatusPill>)}</div>
        </div>
        {canEdit && <div className="flex gap-2"><Button type="button" variant="secondary" size="sm" onClick={() => setDraft({ id: preset.id, name: preset.name, description: preset.description ?? "", capabilities: preset.capabilities })}>ویرایش</Button><Button type="button" variant="ghost" size="sm" onClick={() => void remove(preset)}>حذف</Button></div>}
      </div>)}</div>
    </section>

    {draft && <section className="ad-card">
      <PanelHeading title={draft.id ? "ویرایش قالب" : "قالب جدید"} />
      <div className="ad-form-row">
        <Field label="نام قالب" className="ad-field--grow"><input className="ad-input" aria-label="نام قالب" maxLength={120} value={draft.name} onChange={(event) => setDraft({ ...draft, name: event.target.value })} /></Field>
        <Field label="توضیح (اختیاری)" className="ad-field--grow"><input className="ad-input" aria-label="توضیح قالب" maxLength={500} value={draft.description} onChange={(event) => setDraft({ ...draft, description: event.target.value })} /></Field>
      </div>
      <div className="ad-switch-list" style={{ marginBlock: "var(--sp-4)" }}>{plain.map((cap) => <SwitchRow key={cap.key} label={cap.label} description={cap.description} note={cap.requires.length ? `نیازمند: ${cap.requires.map(label).join("، ")}` : undefined} checked={draft.capabilities.includes(cap.key)} onChange={(on) => toggle(cap, on)} />)}</div>
      <div className="flex gap-2"><Button type="button" isLoading={busy} disabled={!draft.name.trim()} onClick={() => void save()}>ذخیره</Button><Button type="button" variant="ghost" onClick={() => { setDraft(null); setError(null); }}>انصراف</Button></div>
    </section>}
  </div>;
}
