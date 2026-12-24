"use client";

import { useMemo, useState } from "react";
import { useMediaQuery } from "@/shared/hooks/useMediaQuery";
import type { AccessPreset, BulkResult, CapabilityInfo } from "@/shared/lib/workspaceApi";
import type { Team, User, UserRole } from "@/shared/types";
import { StatusPill } from "@/shared/ui";
import { ROLE_LABEL, displayName, initials } from "../lib/access";
import { BulkPanel } from "./BulkPanel";
import { UserDetail, roleTone, type UserActions } from "./UserDetail";
import { Avatar, EmptyHint, Segmented } from "./ui";

type RoleFilter = "all" | UserRole;

export function SearchIcon() {
  return <svg className="ad-search__icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"><circle cx="11" cy="11" r="6.5" /><path strokeLinecap="round" d="m16 16 4 4" /></svg>;
}

export interface BulkActions {
  applyPreset: (presetId: string, userIds: string[], mode: "add" | "replace") => Promise<BulkResult>;
  bulkCapability: (key: string, userIds: string[], enabled: boolean) => Promise<BulkResult>;
}

export function UsersTab({ users, currentUserId, isSuperAdmin, actions, capabilities, teams, presets, bulk }: {
  users: User[]; currentUserId: string | undefined; isSuperAdmin: boolean; actions: UserActions; capabilities: CapabilityInfo[]; teams: Team[]; presets: AccessPreset[]; bulk: BulkActions;
}) {
  const isWide = useMediaQuery("(min-width: 961px)");
  const [query, setQuery] = useState("");
  const [role, setRole] = useState<RoleFilter>("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [bulkMode, setBulkMode] = useState(false);
  const [checked, setChecked] = useState<Set<string>>(new Set());

  const counts = useMemo(() => ({ all: users.length, super_admin: users.filter((u) => u.role === "super_admin").length, admin: users.filter((u) => u.role === "admin").length, user: users.filter((u) => u.role === "user").length }), [users]);
  const filtered = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase("fa-IR");
    return users.filter((u) => (role === "all" || u.role === role) && (!needle || `${u.full_name ?? ""} ${u.email}`.toLocaleLowerCase("fa-IR").includes(needle)));
  }, [users, query, role]);

  const selected = users.find((u) => u.id === selectedId) ?? (isWide ? filtered[0] ?? null : null);
  const view = bulkMode ? "detail" : selectedId && selected ? "detail" : "list";
  const selectable = (u: User) => u.role !== "super_admin" && u.id !== currentUserId;
  const toggleChecked = (id: string) => setChecked((current) => { const next = new Set(current); if (next.has(id)) next.delete(id); else next.add(id); return next; });

  return <div className="ad-split" data-view={view}>
    <div className="ad-split__list">
      <div className="ad-split__tools">
        <div className="ad-search"><SearchIcon /><input className="ad-search__input" type="search" aria-label="جست‌وجوی کاربر" placeholder="جست‌وجوی نام یا ایمیل…" value={query} onChange={(event) => setQuery(event.target.value)} /></div>
        {isSuperAdmin && <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="chat-project-picker__trigger" aria-pressed={bulkMode} data-selected={bulkMode ? "true" : undefined} onClick={() => { setBulkMode((v) => !v); setChecked(new Set()); }}>{bulkMode ? "خروج از انتخاب گروهی" : "انتخاب گروهی"}</button>
          {bulkMode && <button type="button" className="chat-project-picker__trigger" onClick={() => setChecked(new Set(filtered.filter(selectable).map((u) => u.id)))}>انتخاب همهٔ نتایج</button>}
        </div>}
        <Segmented size="sm" label="فیلتر نقش" value={role} onChange={setRole} options={[
          { value: "all", label: "همه", count: counts.all }, { value: "super_admin", label: "مدیر ارشد", count: counts.super_admin },
          { value: "admin", label: "مدیر", count: counts.admin }, { value: "user", label: "کاربر", count: counts.user },
        ]} />
      </div>
      <div className="ad-split__items" role="group" aria-label="فهرست کاربران">
        {filtered.length === 0 && <EmptyHint>کاربری با این مشخصات پیدا نشد.</EmptyHint>}
        {filtered.map((user) => {
          const granted = user.role === "user" ? (user.capabilities ?? []).length : null;
          return <button key={user.id} type="button" className="ad-row" aria-current={!bulkMode && selected?.id === user.id ? "true" : undefined} aria-pressed={bulkMode ? checked.has(user.id) : undefined} disabled={bulkMode && !selectable(user)} onClick={() => (bulkMode ? toggleChecked(user.id) : setSelectedId(user.id))} style={bulkMode && checked.has(user.id) ? { borderColor: "var(--accent-border)", background: "var(--accent-soft)" } : undefined}>
            <Avatar text={bulkMode && checked.has(user.id) ? "✓" : initials(user)} tone={bulkMode && checked.has(user.id) ? "mint" : roleTone(user.role)} />
            <span className="min-w-0"><p className="ad-row__name">{displayName(user)}</p><p className="ad-row__sub" dir="ltr" style={{ textAlign: "start" }}>{user.email}</p></span>
            <span className="ad-row__meta"><StatusPill tone={roleTone(user.role)}>{ROLE_LABEL[user.role]}</StatusPill>{granted !== null && granted > 0 && <span className="text-[11px] text-[var(--text-muted)]">{granted.toLocaleString("fa-IR")} دسترسی</span>}</span>
          </button>;
        })}
      </div>
    </div>
    <div className="ad-split__detail min-w-0">
      {bulkMode
        ? <BulkPanel count={checked.size} presets={presets} capabilities={capabilities} busy={actions.isMutating} onClear={() => setChecked(new Set())}
            onPreset={(presetId, mode) => bulk.applyPreset(presetId, [...checked], mode)} onCapability={(key, enabled) => bulk.bulkCapability(key, [...checked], enabled)} />
        : <UserDetail user={selected} currentUserId={currentUserId} isSuperAdmin={isSuperAdmin} actions={actions} capabilities={capabilities} teams={teams} onBack={() => setSelectedId(null)} />}
    </div>
  </div>;
}
