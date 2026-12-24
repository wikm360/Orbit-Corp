"use client";

import "../admin.css";

import { ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import { Button } from "@/shared/components/ui/Button";
import { useAuthStore } from "@/features/auth/hooks/useAuthStore";
import type { AccessPreset, CapabilityInfo } from "@/shared/lib/workspaceApi";
import { PageHeader } from "@/shared/ui";
import { adminApi } from "../api/adminApi";
import { BackupAdminPanel } from "../components/BackupAdminPanel";
import { BrandingPanel } from "../components/BrandingPanel";
import { DocumentAdminTable } from "../components/DocumentAdminTable";
import { PresetsTab } from "../components/PresetsTab";
import { ProjectsTab } from "../components/ProjectsTab";
import { QuotaAdminPanel } from "../components/QuotaAdminPanel";
import { RahkaranDbPanel } from "../components/RahkaranDbPanel";
import { TeamsTab } from "../components/TeamsTab";
import { UsersTab } from "../components/UsersTab";
import { Notice, PanelHeading, Segmented } from "../components/ui";
import { useAdmin } from "../hooks/useAdmin";

type TabId = "users" | "teams" | "projects" | "presets" | "cost" | "docs" | "system";
type SystemView = "rahkaran" | "branding" | "backup";

const icon = (d: ReactNode) => <svg className="ad-tab__icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{d}</svg>;
const TAB_ICONS: Record<TabId, ReactNode> = {
  users: icon(<><circle cx="9" cy="8" r="3.2" /><path d="M3.5 19c.6-3.2 2.8-5 5.5-5s4.9 1.8 5.5 5" /><path d="M16 5.5a3 3 0 0 1 0 5.6M18 14.2c1.6.6 2.7 2.2 3 4.8" /></>),
  projects: icon(<><path d="M3.5 7.5a1.5 1.5 0 0 1 1.5-1.5h4l2 2.2h8A1.5 1.5 0 0 1 20.5 9.7v8.8A1.5 1.5 0 0 1 19 20H5a1.5 1.5 0 0 1-1.5-1.5Z" /></>),
  presets: icon(<><path d="M12 3.5 14.3 8l5 .7-3.6 3.5.9 5-4.6-2.4L7.4 17.2l.9-5L4.7 8.7l5-.7Z" /></>),
  teams: icon(<><rect x="3.5" y="4" width="7" height="7" rx="1.6" /><rect x="13.5" y="4" width="7" height="7" rx="1.6" /><rect x="8.5" y="14" width="7" height="6" rx="1.6" /></>),
  cost: icon(<><circle cx="12" cy="12" r="8.5" /><path d="M14.6 9.2c-.5-.8-1.5-1.2-2.6-1.2-1.4 0-2.5.7-2.5 1.8s1 1.5 2.5 1.9 2.5.8 2.5 1.9-1.1 1.8-2.5 1.8c-1.1 0-2.1-.4-2.6-1.2M12 6.5V8m0 8v1.5" /></>),
  docs: icon(<><path d="M7 3.5h7l4 4V20a.5.5 0 0 1-.5.5h-10.5A.5.5 0 0 1 6.5 20V4a.5.5 0 0 1 .5-.5Z" /><path d="M14 3.5V8h4M9.5 12.5h5M9.5 16h5" /></>),
  system: icon(<><ellipse cx="12" cy="6" rx="7" ry="2.8" /><path d="M5 6v6c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8V6M5 12v6c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8v-6" /></>),
};

export function AdminScreen() {
  const currentUser = useAuthStore((state) => state.user);
  const admin = useAdmin();
  const { users, teams, memberships, isLoading, isMutating, error, refresh } = admin;
  const isSuperAdmin = currentUser?.role === "super_admin";
  const [tab, setTabState] = useState<TabId>("users");
  const [systemView, setSystemView] = useState<SystemView>("rahkaran");
  const [capabilities, setCapabilities] = useState<CapabilityInfo[]>([]);
  const [presets, setPresets] = useState<AccessPreset[]>([]);
  useEffect(() => { adminApi.capabilities().then(setCapabilities).catch(() => setCapabilities([])); }, []);
  const loadPresets = useCallback(async () => { try { setPresets(await adminApi.presets()); } catch { setPresets([]); } }, []);
  useEffect(() => { const timer = window.setTimeout(() => void loadPresets(), 0); return () => window.clearTimeout(timer); }, [loadPresets]);

  // Keep the active tab in the URL hash so a reload / shared link lands on the same section.
  useEffect(() => {
    const fromHash = window.location.hash.replace("#", "") as TabId;
    if (["users", "teams", "projects", "presets", "cost", "docs", "system"].includes(fromHash)) setTimeout(() => setTabState(fromHash), 0);
  }, []);
  const setTab = useCallback((next: TabId) => { setTabState(next); window.history.replaceState(null, "", `#${next}`); }, []);

  const userActions = useMemo(() => ({
    isMutating, setRole: admin.setUserRole, setCapability: admin.setCapability, setTokenLimit: admin.setTokenLimit, extendTokenLimit: admin.extendTokenLimit, resetTokenUsage: admin.resetTokenUsage,
  }), [isMutating, admin.setUserRole, admin.setCapability, admin.setTokenLimit, admin.extendTokenLimit, admin.resetTokenUsage]);

  const teamActions = useMemo(() => ({ isMutating, createTeam: admin.createTeam, assign: admin.assignUserToTeam, remove: admin.removeUserFromTeam }),
    [isMutating, admin.createTeam, admin.assignUserToTeam, admin.removeUserFromTeam]);

  if (isLoading && users.length === 0) return <main className="ad-page"><p className="text-sm text-[var(--text-muted)]">در حال بارگذاری پنل مدیریت…</p></main>;

  const tabs: { id: TabId; label: string; long?: boolean; count?: number }[] = [
    { id: "users", label: "کاربران", count: users.length },
    { id: "teams", label: "تیم‌ها", count: teams.length },
    { id: "projects", label: "پروژه‌ها" },
    { id: "presets", label: "قالب‌ها", count: presets.length },
    { id: "cost", label: "هزینه و سهمیه", long: true },
    { id: "docs", label: "اسناد" },
    { id: "system", label: "سیستم" },
  ];
  const stats = [
    { label: "کاربران", value: users.length, detail: `${users.filter((u) => u.role !== "user").length.toLocaleString("fa-IR")} مدیر` },
    { label: "تیم‌ها", value: teams.length, detail: `${Object.values(memberships).reduce((sum, list) => sum + list.length, 0).toLocaleString("fa-IR")} عضویت` },
    { label: "دسترسی مالی", value: users.filter((u) => u.accounting_access).length, detail: "کاربر دارای ابزار حسابداری" },
    { label: "دفتر فنی", value: users.filter((u) => u.technical_office_access).length, detail: "کاربر دارای دسترسی" },
  ];

  return <main className="ad-page">
    <PageHeader eyebrow="سازمان" title="پنل مدیریت" description="کاربران، دسترسی‌ها، هزینه و تنظیمات سیستم در یک‌جا."
      actions={<Button type="button" variant="secondary" size="sm" onClick={() => void refresh(true)} disabled={isMutating}>به‌روزرسانی</Button>} />
    {error && <Notice>{error}</Notice>}

    <div className="ad-summary" aria-label="خلاصه">{stats.map((stat) => <div key={stat.label} className="ad-stat">
      <p className="ad-stat__label">{stat.label}</p><p className="ad-stat__value">{stat.value.toLocaleString("fa-IR")}</p><p className="ad-stat__detail">{stat.detail}</p>
    </div>)}</div>

    <div className="ad-tabs" role="tablist" aria-label="بخش‌های پنل مدیریت">
      {tabs.map((t) => <button key={t.id} type="button" role="tab" id={`ad-tab-${t.id}`} aria-selected={tab === t.id} aria-controls="ad-tabpanel" className="ad-tab" onClick={() => setTab(t.id)}>
        {TAB_ICONS[t.id]}<span className={t.long ? "ad-tab__label--long" : undefined}>{t.label}</span>{t.count !== undefined && <span className="ad-tab__count">{t.count.toLocaleString("fa-IR")}</span>}
      </button>)}
    </div>

    <div id="ad-tabpanel" role="tabpanel" aria-labelledby={`ad-tab-${tab}`}>
      {tab === "users" && <UsersTab users={users} currentUserId={currentUser?.id} isSuperAdmin={isSuperAdmin} actions={userActions} capabilities={capabilities} teams={teams} presets={presets} bulk={{ applyPreset: admin.applyPreset, bulkCapability: admin.bulkCapability }} />}
      {tab === "teams" && <TeamsTab teams={teams} users={users} memberships={memberships} actions={teamActions} />}
      {tab === "projects" && <ProjectsTab />}
      {tab === "presets" && <PresetsTab presets={presets} capabilities={capabilities} canEdit={isSuperAdmin} onChanged={loadPresets} />}
      {tab === "cost" && <QuotaAdminPanel canEdit={isSuperAdmin} />}
      {tab === "docs" && <section className="ad-card"><PanelHeading title="همهٔ اسناد سازمان" description="جست‌وجو در نام فایل و پردازش مجدد از ابتدا." /><DocumentAdminTable /></section>}
      {tab === "system" && <div className="ad-stack">
        {isSuperAdmin && <Segmented label="بخش سیستم" value={systemView} onChange={setSystemView} options={[{ value: "rahkaran", label: "دیتابیس راهکاران" }, { value: "branding", label: "برند سازمان" }, { value: "backup", label: "پشتیبان‌گیری" }]} />}
        {(systemView === "rahkaran" || !isSuperAdmin) && <RahkaranDbPanel />}
        {isSuperAdmin && systemView === "branding" && <BrandingPanel />}
        {isSuperAdmin && systemView === "backup" && <BackupAdminPanel />}
      </div>}
    </div>
  </main>;
}
