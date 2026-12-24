"use client";

import { FormEvent, useMemo, useState } from "react";
import { Button } from "@/shared/components/ui/Button";
import { Select } from "@/shared/components/ui/Select";
import { useMediaQuery } from "@/shared/hooks/useMediaQuery";
import type { Team, TeamMembership, User } from "@/shared/types";
import { StatusPill } from "@/shared/ui";
import { displayName, initials } from "../lib/access";
import { SearchIcon } from "./UsersTab";
import { Avatar, EmptyHint, Segmented } from "./ui";

type TeamRole = "leader" | "member";
const TEAM_ROLES = [{ value: "member", label: "عضو" }, { value: "leader", label: "سرپرست" }] as const;

interface TeamActions {
  isMutating: boolean;
  createTeam: (name: string) => Promise<unknown>;
  assign: (userId: string, teamId: string, role: TeamRole) => Promise<unknown>;
  remove: (userId: string, teamId: string) => Promise<unknown>;
}

export function TeamsTab({ teams, users, memberships, actions }: { teams: Team[]; users: User[]; memberships: Record<string, TeamMembership[]>; actions: TeamActions }) {
  const isWide = useMediaQuery("(min-width: 961px)");
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [newName, setNewName] = useState("");
  const [pickedUser, setPickedUser] = useState("");
  const [pickedRole, setPickedRole] = useState<TeamRole>("member");

  const filtered = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase("fa-IR");
    return teams.filter((t) => !needle || t.name.toLocaleLowerCase("fa-IR").includes(needle));
  }, [teams, query]);
  const team = teams.find((t) => t.id === selectedId) ?? (isWide ? filtered[0] ?? null : null);
  const members = team ? memberships[team.id] ?? [] : [];
  const candidates = team ? users.filter((u) => !members.some((m) => m.user.id === u.id)) : [];

  async function create(event: FormEvent) {
    event.preventDefault();
    const name = newName.trim();
    if (!name) return;
    try { await actions.createTeam(name); setNewName(""); } catch { /* the page shows the error */ }
  }

  return <div className="ad-split" data-view={selectedId && team ? "detail" : "list"}>
    <div className="ad-split__list">
      <div className="ad-split__tools">
        <form onSubmit={create} className="flex gap-2">
          <input className="ad-input" aria-label="نام تیم جدید" placeholder="نام تیم جدید…" maxLength={80} value={newName} onChange={(event) => setNewName(event.target.value)} />
          <Button type="submit" isLoading={actions.isMutating} disabled={!newName.trim()}>ایجاد</Button>
        </form>
        {teams.length > 6 && <div className="ad-search"><SearchIcon /><input className="ad-search__input" type="search" aria-label="جست‌وجوی تیم" placeholder="جست‌وجوی تیم…" value={query} onChange={(event) => setQuery(event.target.value)} /></div>}
      </div>
      <div className="ad-split__items" role="list" aria-label="فهرست تیم‌ها">
        {filtered.length === 0 && <EmptyHint>{teams.length === 0 ? "هنوز تیمی ساخته نشده است." : "تیمی با این نام نیست."}</EmptyHint>}
        {filtered.map((t) => <button key={t.id} type="button" role="listitem" className="ad-row" aria-current={team?.id === t.id ? "true" : undefined} onClick={() => setSelectedId(t.id)}>
          <Avatar text={t.name.slice(0, 1)} tone="violet" />
          <span className="min-w-0"><p className="ad-row__name">{t.name}</p></span>
          <StatusPill>{(memberships[t.id]?.length ?? 0).toLocaleString("fa-IR")} عضو</StatusPill>
        </button>)}
      </div>
    </div>

    <div className="ad-split__detail min-w-0">
      {!team ? <EmptyHint>یک تیم را انتخاب کنید یا تیم تازه بسازید.</EmptyHint> : <div className="ad-stack">
        <section className="ad-card">
          <Button type="button" variant="ghost" size="sm" className="ad-back mb-3" onClick={() => setSelectedId(null)}>← بازگشت به فهرست</Button>
          <div className="ad-panel-heading">
            <div><h2 className="ad-panel-heading__title">{team.name}</h2><p className="ad-panel-heading__desc">{members.length.toLocaleString("fa-IR")} عضو</p></div>
          </div>
          {members.length === 0 ? <EmptyHint>این تیم هنوز عضوی ندارد.</EmptyHint> : <div className="flex flex-col gap-2">{members.map((member) => <div key={member.user.id} className="ad-switch-row" style={{ cursor: "default" }}>
            <div className="flex min-w-0 items-center gap-3">
              <Avatar text={initials(member.user)} tone="mint" />
              <div className="min-w-0"><p className="ad-switch-row__label">{displayName(member.user)}</p><p className="ad-switch-row__desc" dir="ltr" style={{ textAlign: "start" }}>{member.user.email}</p></div>
            </div>
            <div className="flex flex-wrap items-center justify-end gap-2">
              <Segmented size="sm" label={`نقش ${member.user.email} در ${team.name}`} value={member.role} options={TEAM_ROLES} disabled={actions.isMutating} onChange={(role) => void actions.assign(member.user.id, team.id, role).catch(() => {})} />
              <Button type="button" variant="ghost" size="sm" disabled={actions.isMutating} onClick={() => { if (window.confirm(`«${displayName(member.user)}» از تیم «${team.name}» حذف شود؟`)) void actions.remove(member.user.id, team.id).catch(() => {}); }}>حذف</Button>
            </div>
          </div>)}</div>}
        </section>

        {candidates.length > 0 && <section className="ad-card">
          <h3 className="ad-panel-heading__title mb-3">افزودن عضو</h3>
          <div className="ad-form-row">
            <div className="ad-field ad-field--grow"><span className="ad-field__label">کاربر</span>
              <Select aria-label={`کاربر برای تیم ${team.name}`} value={pickedUser} onValueChange={setPickedUser} placeholder="جست‌وجو و انتخاب کاربر…" searchable options={candidates.map((u) => ({ value: u.id, label: displayName(u), description: u.full_name ? u.email : undefined }))} /></div>
            <div className="ad-field"><span className="ad-field__label">نقش در تیم</span><Segmented label={`نقش در تیم ${team.name}`} value={pickedRole} options={TEAM_ROLES} onChange={setPickedRole} /></div>
            <Button type="button" disabled={actions.isMutating || !pickedUser} onClick={() => void actions.assign(pickedUser, team.id, pickedRole).then(() => setPickedUser("")).catch(() => {})}>افزودن به تیم</Button>
          </div>
        </section>}
      </div>}
    </div>
  </div>;
}
