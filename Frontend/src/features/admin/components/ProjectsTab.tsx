"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";
import type { AdminProject } from "@/shared/lib/workspaceApi";
import { StatusPill } from "@/shared/ui";
import { adminApi } from "../api/adminApi";
import { SearchIcon } from "./UsersTab";
import { EmptyHint, Notice, PanelHeading, Segmented, Switch } from "./ui";

type Filter = "all" | "public" | "private";

/** Every project with its privacy switch. Private projects are hidden from holders of the read-only grant
 *  (`projects.read_all`); members, team leaders and admins are unaffected. */
export function ProjectsTab() {
  const [projects, setProjects] = useState<AdminProject[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("all");

  const load = useCallback(async () => {
    try { setProjects(await adminApi.projects()); setError(null); }
    catch (err) { setError(friendlyErrorMessage(err, "دریافت فهرست پروژه‌ها ناموفق بود.")); }
  }, []);
  useEffect(() => { const timer = window.setTimeout(() => void load(), 0); return () => window.clearTimeout(timer); }, [load]);

  async function toggle(project: AdminProject, isPrivate: boolean) {
    setBusyId(project.id);
    setProjects((current) => current?.map((p) => (p.id === project.id ? { ...p, is_private: isPrivate } : p)) ?? current);
    try { await adminApi.setProjectPrivacy(project.id, isPrivate); setError(null); }
    catch (err) { setError(friendlyErrorMessage(err, "تغییر وضعیت پروژه ناموفق بود.")); await load(); }
    finally { setBusyId(null); }
  }

  const counts = useMemo(() => ({ all: projects?.length ?? 0, public: projects?.filter((p) => !p.is_private).length ?? 0, private: projects?.filter((p) => p.is_private).length ?? 0 }), [projects]);
  const groups = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase("fa-IR");
    const byTeam = new Map<string, AdminProject[]>();
    for (const p of projects ?? []) {
      if (filter === "public" && p.is_private) continue;
      if (filter === "private" && !p.is_private) continue;
      if (needle && !`${p.name} ${p.team_name}`.toLocaleLowerCase("fa-IR").includes(needle)) continue;
      byTeam.set(p.team_name, [...(byTeam.get(p.team_name) ?? []), p]);
    }
    return [...byTeam.entries()];
  }, [projects, query, filter]);

  return <section className="ad-card">
    <PanelHeading title="پروژه‌ها و حریم خصوصی" description="پروژهٔ «خصوصی» برای کاربرانی که دسترسی «مشاهدهٔ همهٔ پروژه‌ها» دارند دیده نمی‌شود. اعضا، سرپرست تیم و مدیران همیشه دسترسی دارند." />
    {error && <Notice>{error}</Notice>}
    <div className="flex flex-wrap items-center gap-3" style={{ marginBlock: "var(--sp-3)" }}>
      <div className="ad-search" style={{ flex: "1 1 260px" }}><SearchIcon /><input className="ad-search__input" type="search" aria-label="جست‌وجوی پروژه" placeholder="جست‌وجوی پروژه یا تیم…" value={query} onChange={(event) => setQuery(event.target.value)} /></div>
      <Segmented size="sm" label="فیلتر پروژه‌ها" value={filter} onChange={setFilter} options={[{ value: "all", label: "همه", count: counts.all }, { value: "public", label: "عمومی", count: counts.public }, { value: "private", label: "خصوصی", count: counts.private }]} />
    </div>
    {projects === null && !error && <EmptyHint>در حال دریافت پروژه‌ها…</EmptyHint>}
    {projects !== null && groups.length === 0 && <EmptyHint>پروژه‌ای پیدا نشد.</EmptyHint>}
    <div className="ad-stack">{groups.map(([team, items]) => <div key={team}>
      <p className="ad-section-title">{team}</p>
      <div className="flex flex-col gap-2">{items.map((project) => <div key={project.id} className={`ad-switch-row${project.is_private ? " is-on" : ""}`} style={{ cursor: "default" }}>
        <div className="min-w-0"><p className="ad-switch-row__label">{project.name}</p></div>
        <div className="flex items-center gap-3">
          <StatusPill tone={project.is_private ? "violet" : "mint"}>{project.is_private ? "خصوصی" : "عمومی"}</StatusPill>
          <Switch label={`خصوصی بودن پروژه ${project.name}`} checked={project.is_private} disabled={busyId === project.id} onChange={(next) => void toggle(project, next)} />
        </div>
      </div>)}</div>
    </div>)}</div>
  </section>;
}
