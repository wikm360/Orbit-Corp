"use client";

import { Button } from "@/shared/components/ui/Button";
import { formatDate } from "@/shared/lib/utils";
import type { CapabilityInfo } from "@/shared/lib/workspaceApi";
import type { Team, User, UserRole } from "@/shared/types";
import { StatusPill } from "@/shared/ui";
import { ROLE_LABEL, displayName, initials } from "../lib/access";
import { TokenQuotaControls } from "./TokenQuotaControls";
import { UserGrants } from "./UserGrants";
import { UserQuotaControls } from "./UserQuotaControls";
import { EmptyHint, Segmented, SwitchRow } from "./ui";

const ROLE_OPTIONS = [{ value: "user", label: "کاربر" }, { value: "admin", label: "مدیر" }, { value: "super_admin", label: "مدیر ارشد" }] as const;

export const roleTone = (role: UserRole) => (role === "super_admin" ? "violet" : role === "admin" ? "mint" : "neutral") as "violet" | "mint" | "neutral";

export interface UserActions {
  isMutating: boolean;
  setRole: (userId: string, role: UserRole) => Promise<unknown>;
  setCapability: (userId: string, key: string, enabled: boolean) => Promise<unknown>;
  setTokenLimit: (userId: string, limit: number | null) => Promise<unknown>;
  extendTokenLimit: (userId: string, add: number) => Promise<unknown>;
  resetTokenUsage: (userId: string) => Promise<unknown>;
}

/** Everything about one user in one place: identity, role, delegated accesses and quota. Only a super admin edits. */
export function UserDetail({ user, currentUserId, isSuperAdmin, actions, capabilities, teams, onBack }: {
  user: User | null; currentUserId: string | undefined; isSuperAdmin: boolean; actions: UserActions; capabilities: CapabilityInfo[]; teams: Team[]; onBack: () => void;
}) {
  if (!user) return <EmptyHint>یک کاربر را از فهرست انتخاب کنید.</EmptyHint>;
  const isSelf = user.id === currentUserId;
  const targetIsSuper = user.role === "super_admin";
  const held = new Set(user.capabilities ?? []);
  const groups = [{ id: "features", title: "دسترسی به بخش‌ها" }, { id: "projects", title: "دسترسی به محتوای پروژه‌ها" }]
    .map((group) => ({ ...group, items: capabilities.filter((cap) => cap.group === group.id && cap.scoped_types.length === 0) })).filter((group) => group.items.length > 0);

  function changeRole(next: UserRole) {
    if (next === user!.role) return;
    const risky = next === "super_admin" || user!.role === "super_admin";
    if (risky && !window.confirm(`نقش «${displayName(user!)}» به «${ROLE_LABEL[next]}» تغییر کند؟`)) return;
    void actions.setRole(user!.id, next).catch(() => {});
  }

  return <div className="ad-stack">
    <section className="ad-card">
      <Button type="button" variant="ghost" size="sm" className="ad-back mb-3" onClick={onBack}>← بازگشت به فهرست</Button>
      <div className="ad-detail-head">
        <span className="ad-avatar ad-avatar--lg ad-avatar--mint" aria-hidden="true" data-tone={roleTone(user.role)}>{initials(user)}</span>
        <div className="ad-detail-head__text">
          <h2 className="ad-detail-head__name">{displayName(user)}</h2>
          <p className="ad-detail-head__email" dir="ltr" style={{ textAlign: "start" }}>{user.email}</p>
        </div>
        <div className="flex flex-col items-end gap-1">
          <StatusPill tone={roleTone(user.role)}>{ROLE_LABEL[user.role]}</StatusPill>
          <span className="text-xs text-[var(--text-muted)]">عضو از {formatDate(user.created_at)}</span>
        </div>
      </div>
      {isSuperAdmin && <div className="mt-5">
        <p className="ad-section-title">نقش سازمانی</p>
        <Segmented label={`نقش سازمانی ${user.email}`} value={user.role} options={ROLE_OPTIONS} disabled={actions.isMutating || isSelf} onChange={changeRole} />
        {isSelf && <p className="mt-2 text-xs text-[var(--text-muted)]">نقش حساب خودتان را نمی‌توانید تغییر دهید.</p>}
      </div>}
    </section>

    <section className="ad-card">
      <div className="ad-panel-heading">
        <div><h3 className="ad-panel-heading__title">دسترسی‌ها</h3>
          <p className="ad-panel-heading__desc">{targetIsSuper ? "مدیر ارشد همیشه به همهٔ بخش‌ها دسترسی دارد." : isSuperAdmin ? "با هر سوییچ، دسترسی بلافاصله اعمال می‌شود." : "فقط مدیر ارشد می‌تواند دسترسی‌ها را تغییر دهد."}</p></div>
      </div>
      {!targetIsSuper && groups.map((group, index) => <div key={group.id}>
        <p className="ad-section-title" style={index > 0 ? { marginBlockStart: "var(--sp-5)" } : undefined}>{group.title}</p>
        <div className="ad-switch-list">{group.items.map((cap) => {
          const implied = cap.implied_roles.includes(user.role);
          const missing = cap.requires.map((key) => capabilities.find((c) => c.key === key)).filter((c) => c && !held.has(c.key));
          const blocked = !held.has(cap.key) && !implied && missing.length > 0;
          return <SwitchRow key={cap.key} label={cap.label} description={cap.description}
            note={implied ? "نقش مدیر این دسترسی را به‌صورت پیش‌فرض دارد." : blocked ? `ابتدا «${missing.map((c) => c!.label).join("، ")}» لازم است.` : cap.note}
            checked={implied || held.has(cap.key)} disabled={implied || blocked || !isSuperAdmin || actions.isMutating}
            onChange={(next) => void actions.setCapability(user.id, cap.key, next).catch(() => {})} />;
        })}</div>
      </div>)}
    </section>

    {!targetIsSuper && user.role === "user" && capabilities.some((cap) => cap.scoped_types.length > 0) && <UserGrants user={user} isSuperAdmin={isSuperAdmin} teams={teams} />}

    <section className="ad-card">
      <div className="ad-panel-heading">
        <div><h3 className="ad-panel-heading__title">سهمیه و مصرف</h3>
          <p className="ad-panel-heading__desc">{targetIsSuper ? "مدیر ارشد هرگز محدود نمی‌شود." : "با رسیدن به سقف، چت، گزارش حجم و آپلود این کاربر متوقف می‌شود."}</p></div>
      </div>
      {!targetIsSuper && <div className="space-y-3">
        <UserQuotaControls user={user} canEdit={isSuperAdmin} />
        <TokenQuotaControls user={user} busy={actions.isMutating} editable={isSuperAdmin}
          onSetLimit={(limit) => actions.setTokenLimit(user.id, limit)} onExtend={(add) => actions.extendTokenLimit(user.id, add)} onReset={() => actions.resetTokenUsage(user.id)} />
      </div>}
    </section>
  </div>;
}
