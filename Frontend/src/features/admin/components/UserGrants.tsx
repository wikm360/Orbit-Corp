"use client";

import { useCallback, useEffect, useState } from "react";
import { Button } from "@/shared/components/ui/Button";
import { Select } from "@/shared/components/ui/Select";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";
import type { AdminProject, ScopedGrant } from "@/shared/lib/workspaceApi";
import type { Team, User } from "@/shared/types";
import { StatusPill } from "@/shared/ui";
import { adminApi } from "../api/adminApi";
import { EmptyHint, Notice, Segmented } from "./ui";

const CAPABILITY = "projects.read";
const TYPE_LABEL = { project: "پروژه", team: "تیم" } as const;

/** Read-only access to ONE project or ALL projects of ONE team (even private ones) for a user who is not a member. */
export function UserGrants({ user, isSuperAdmin, teams }: { user: User; isSuperAdmin: boolean; teams: Team[] }) {
  const [grants, setGrants] = useState<ScopedGrant[] | null>(null);
  const [projects, setProjects] = useState<AdminProject[]>([]);
  const [type, setType] = useState<"project" | "team">("project");
  const [target, setTarget] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try { setGrants(await adminApi.userGrants(user.id)); setError(null); }
    catch (err) { setError(friendlyErrorMessage(err, "دریافت دسترسی‌های محدوده‌دار ناموفق بود.")); }
  }, [user.id]);
  useEffect(() => { const timer = window.setTimeout(() => void load(), 0); return () => window.clearTimeout(timer); }, [load]);
  useEffect(() => { if (isSuperAdmin) adminApi.projects().then(setProjects).catch(() => setProjects([])); }, [isSuperAdmin]);

  async function run(action: () => Promise<ScopedGrant[]>) {
    setBusy(true);
    try { setGrants(await action()); setError(null); setTarget(""); }
    catch (err) { setError(friendlyErrorMessage(err, "عملیات ناموفق بود.")); }
    finally { setBusy(false); }
  }

  const options = type === "project"
    ? projects.map((p) => ({ value: p.id, label: p.name, description: `${p.team_name}${p.is_private ? " · خصوصی" : ""}` }))
    : teams.map((t) => ({ value: t.id, label: t.name }));

  return <section className="ad-card">
    <div className="ad-panel-heading"><div>
      <h3 className="ad-panel-heading__title">دسترسی به پروژه یا تیم مشخص</h3>
      <p className="ad-panel-heading__desc">خواندنِ اسناد یک پروژه یا همهٔ پروژه‌های یک تیم (حتی خصوصی)، بدون عضویت و بدون امکان نوشتن.</p>
    </div></div>
    {error && <Notice>{error}</Notice>}
    {grants === null ? <EmptyHint>در حال دریافت…</EmptyHint> : grants.length === 0 ? <EmptyHint>دسترسی مشخصی ثبت نشده است.</EmptyHint> :
      <div className="flex flex-col gap-2">{grants.map((grant) => <div key={grant.id} className="ad-switch-row" style={{ cursor: "default" }}>
        <div className="flex min-w-0 items-center gap-3"><StatusPill tone={grant.scope_type === "team" ? "violet" : "mint"}>{TYPE_LABEL[grant.scope_type]}</StatusPill><p className="ad-switch-row__label">{grant.scope_name ?? "(حذف‌شده)"}</p></div>
        {isSuperAdmin && <Button type="button" variant="ghost" size="sm" disabled={busy} onClick={() => void run(() => adminApi.removeUserGrant(user.id, grant.id))}>حذف</Button>}
      </div>)}</div>}
    {isSuperAdmin && <div className="ad-form-row" style={{ marginBlockStart: "var(--sp-4)" }}>
      <div className="ad-field"><span className="ad-field__label">نوع</span><Segmented label="نوع محدوده" value={type} options={[{ value: "project", label: "پروژه" }, { value: "team", label: "تیم" }]} onChange={(v) => { setType(v); setTarget(""); }} /></div>
      <div className="ad-field ad-field--grow"><span className="ad-field__label">{type === "project" ? "پروژه" : "تیم"}</span>
        <Select aria-label="محدودهٔ دسترسی" value={target} onValueChange={setTarget} options={options} searchable placeholder="انتخاب…" /></div>
      <Button type="button" disabled={busy || !target} onClick={() => void run(() => adminApi.addUserGrant(user.id, CAPABILITY, type, target))}>افزودن</Button>
    </div>}
  </section>;
}
