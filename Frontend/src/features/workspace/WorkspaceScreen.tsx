"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { useAuthStore } from "@/features/auth/hooks/useAuthStore";
import { Button } from "@/shared/components/ui/Button";
import { Input } from "@/shared/components/ui/Input";
import { Select } from "@/shared/components/ui/Select";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";
import { loadWorkspace, workspaceApi, WorkspaceOverview } from "@/shared/lib/workspaceApi";
import { DirectoryUser, ProjectMembership, ProjectPermission, TeamMembership } from "@/shared/types";
import { GlassPanel, PageHeader, StatusPill } from "@/shared/ui";

const PERMISSION_OPTIONS: { key: ProjectPermission; label: string }[] = [
  { key: "documents", label: "مدیریت اسناد" },
  { key: "memory", label: "مدیریت حافظه" },
];

export function WorkspaceScreen() {
  const user = useAuthStore((state) => state.user);
  const [overview, setOverview] = useState<WorkspaceOverview | null>(null);
  const [teamId, setTeamId] = useState("");
  const [projectId, setProjectId] = useState("");
  const [teamMembers, setTeamMembers] = useState<TeamMembership[]>([]);
  const [projectMembers, setProjectMembers] = useState<ProjectMembership[]>([]);
  const [loadedTeamId, setLoadedTeamId] = useState("");
  const [loadedProjectId, setLoadedProjectId] = useState("");
  const [newProjectName, setNewProjectName] = useState("");
  const [newProjectPrivate, setNewProjectPrivate] = useState(false);
  const [newTeamMemberId, setNewTeamMemberId] = useState("");
  const [newProjectMemberId, setNewProjectMemberId] = useState("");
  const [directory, setDirectory] = useState<DirectoryUser[]>([]);
  const [newTeamName, setNewTeamName] = useState("");
  const [newMemberRole, setNewMemberRole] = useState<"leader" | "member">("member");
  const [isBusy, setIsBusy] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const selectedTeam = overview?.teams.find((team) => team.id === teamId);
  const teamProjects = overview?.projects.filter((project) => project.team_id === teamId) ?? [];
  const activeProjectId = teamProjects.some((project) => project.id === projectId) ? projectId : teamProjects[0]?.id ?? "";
  const selectedProject = teamProjects.find((project) => project.id === activeProjectId);
  const visibleTeamMembers = loadedTeamId === teamId ? teamMembers : [];
  const visibleProjectMembers = loadedProjectId === activeProjectId ? projectMembers : [];
  const teamMembersLoading = Boolean(teamId && loadedTeamId !== teamId);
  const projectMembersLoading = Boolean(activeProjectId && loadedProjectId !== activeProjectId);
  const canManage = overview?.managedTeamIds.has(teamId) ?? false;

  const refreshOverview = useCallback(async () => {
    if (!user) { setIsLoading(false); return; }
    setIsLoading(true);
    try {
      const data = await loadWorkspace(user, { manageAll: true });
      setOverview(data);
      setTeamId((current) => data.teams.some((team) => team.id === current) ? current : data.teams[0]?.id ?? "");
      setError(null);
    } catch (err) { setError(friendlyErrorMessage(err, "دریافت فضای کاری ناموفق بود.")); }
    finally { setIsLoading(false); }
  }, [user]);

  useEffect(() => {
    const timer = window.setTimeout(() => void refreshOverview(), 0);
    return () => window.clearTimeout(timer);
  }, [refreshOverview]);
  useEffect(() => {
    if (!user?.workspace_access) return;
    workspaceApi.userDirectory().then(setDirectory).catch((err) => setError(friendlyErrorMessage(err)));
  }, [user?.workspace_access]);
  useEffect(() => {
    if (!teamId) return;
    let cancelled = false;
    workspaceApi.teamMembers(teamId).then((members) => { if (!cancelled) { setTeamMembers(members); setLoadedTeamId(teamId); } }).catch((err) => { if (!cancelled) setError(friendlyErrorMessage(err)); });
    return () => { cancelled = true; };
  }, [teamId, overview]);
  useEffect(() => {
    if (!activeProjectId) return;
    let cancelled = false;
    workspaceApi.projectMembers(activeProjectId).then((members) => { if (!cancelled) { setProjectMembers(members); setLoadedProjectId(activeProjectId); } }).catch((err) => { if (!cancelled) setError(friendlyErrorMessage(err)); });
    return () => { cancelled = true; };
  }, [activeProjectId, overview]);

  async function mutate(action: () => Promise<unknown>) {
    setIsBusy(true); setError(null);
    try { await action(); await refreshOverview(); }
    catch (err) { setError(friendlyErrorMessage(err, "عملیات ناموفق بود.")); }
    finally { setIsBusy(false); }
  }

  async function createProject(event: FormEvent) {
    event.preventDefault();
    if (!newProjectName.trim() || !teamId) return;
    await mutate(() => workspaceApi.createProject(teamId, newProjectName.trim(), undefined, newProjectPrivate));
    setNewProjectName("");
    setNewProjectPrivate(false);
  }

  async function addTeamMember(event: FormEvent) {
    event.preventDefault();
    if (!newTeamMemberId.trim() || !teamId) return;
    await mutate(() => workspaceApi.addTeamMember(teamId, newTeamMemberId.trim(), newMemberRole));
    setNewTeamMemberId("");
  }

  async function createTeam(event: FormEvent) {
    event.preventDefault();
    if (!newTeamName.trim()) return;
    await mutate(() => workspaceApi.createTeam(newTeamName.trim()));
    setNewTeamName("");
  }

  async function togglePermission(userId: string, current: ProjectPermission[], permission: ProjectPermission, enabled: boolean) {
    const next = enabled ? [...current, permission] : current.filter((item) => item !== permission);
    await mutate(() => workspaceApi.setMemberPermissions(activeProjectId, userId, next));
  }

  async function addProjectMember(event: FormEvent) {
    event.preventDefault();
    if (!newProjectMemberId || !activeProjectId) return;
    await mutate(() => workspaceApi.addProjectMember(activeProjectId, newProjectMemberId));
    setNewProjectMemberId("");
  }

  if (user && !user.workspace_access) return <main className="hp-page"><GlassPanel role="alert" className="hp-workspace-denied">دسترسی به مدیریت فضای کاری برای شما فعال نیست.</GlassPanel></main>;

  return <main className="hp-page hp-workspace-page">
    <PageHeader eyebrow="سازمان" title="فضای کاری" description="تیم‌ها، پروژه‌ها و اعضای هر پروژه" actions={overview && <><StatusPill tone="mint">{overview.teams.length.toLocaleString("fa-IR")} تیم</StatusPill><StatusPill>{overview.projects.length.toLocaleString("fa-IR")} پروژه</StatusPill></>} />
    {error && <div role="alert" className="hp-inline-alert hp-workspace-error"><span>{error}</span><Button type="button" variant="ghost" size="sm" onClick={() => void refreshOverview()} disabled={isLoading}>تلاش دوباره</Button></div>}
    {isLoading && !overview && <div className="hp-workspace-skeleton" aria-label="در حال بارگذاری فضای کاری" aria-busy="true"><div className="hp-skeleton" /><div className="hp-skeleton" /></div>}
    <GlassPanel className="hp-workspace-section">
      <div className="hp-panel__heading"><div><h2 className="hp-panel__title">ساخت تیم</h2><p className="hp-panel__description">یک تیم برای مدیریت پروژه‌ها و اعضای سازمان ایجاد کنید.</p></div><StatusPill tone="violet">مدیریت سازمان</StatusPill></div>
      <form onSubmit={createTeam} className="hp-workspace-form"><Input aria-label="نام تیم جدید" placeholder="نام تیم جدید" maxLength={80} value={newTeamName} onChange={(event) => setNewTeamName(event.target.value)} /><Button type="submit" disabled={isBusy || !newTeamName.trim()} isLoading={isBusy && Boolean(newTeamName.trim())}>ایجاد تیم</Button></form>
    </GlassPanel>
    {overview && overview.teams.length === 0 && <GlassPanel className="hp-empty-state">هنوز تیمی ساخته نشده است.</GlassPanel>}
    {overview && overview.teams.length > 0 && <>
      <GlassPanel className="hp-workspace-section">
        <div className="hp-panel__heading"><div><h2 className="hp-panel__title">اعضای تیم</h2><p className="hp-panel__description">تیم موردنظر را انتخاب و اعضای آن را مدیریت کنید.</p></div><StatusPill>{visibleTeamMembers.length.toLocaleString("fa-IR")} عضو</StatusPill></div>
        <label htmlFor="workspace-team" className="hp-workspace-label">تیم</label>
        <Select id="workspace-team" value={teamId} onValueChange={setTeamId} options={overview.teams.map((team) => ({ value: team.id, label: team.name, description: team.description }))} className="hp-workspace-select" />
        {selectedTeam?.description && <p className="hp-panel__description">{selectedTeam.description}</p>}
        {teamMembersLoading ? <p className="hp-panel__description" aria-live="polite">در حال دریافت اعضای تیم…</p> : visibleTeamMembers.length === 0 ? <p className="hp-empty-state">عضوی برای این تیم ثبت نشده است.</p> : <div className="hp-workspace-member-list">{visibleTeamMembers.map((membership) => <div key={membership.user.id} className="hp-workspace-member-row"><span className="hp-workspace-member-name">{membership.user.full_name || membership.user.email}</span><StatusPill tone={membership.role === "leader" ? "mint" : "neutral"}>{membership.role === "leader" ? "سرپرست" : "عضو"}</StatusPill>{canManage && (membership.role === "member" || user?.workspace_access) && <Button type="button" variant="ghost" size="sm" disabled={isBusy} onClick={() => void mutate(() => workspaceApi.removeTeamMember(teamId, membership.user.id))}>حذف</Button>}</div>)}</div>}
        {canManage && <form onSubmit={addTeamMember} className="hp-workspace-form hp-workspace-form--members"><Select aria-label="کاربر جدید تیم" value={newTeamMemberId} onValueChange={setNewTeamMemberId} options={directory.filter((candidate) => !visibleTeamMembers.some((member) => member.user.id === candidate.id)).map((candidate) => ({ value: candidate.id, label: candidate.full_name || candidate.email, description: candidate.full_name ? candidate.email : undefined }))} placeholder="انتخاب کاربر" className="hp-workspace-grow" /><Select aria-label="نقش در تیم" value={newMemberRole} onValueChange={(next) => setNewMemberRole(next as "leader" | "member")} options={[{ value: "member", label: "عضو" }, { value: "leader", label: "سرپرست" }]} className="hp-workspace-role" /><Button type="submit" disabled={isBusy || !newTeamMemberId.trim()}>افزودن عضو</Button></form>}
      </GlassPanel>
      <GlassPanel className="hp-workspace-section">
        <div className="hp-panel__heading"><div><h2 className="hp-panel__title">پروژه‌های تیم</h2><p className="hp-panel__description">اعضای پروژه و سطح دسترسی آن‌ها را بررسی کنید.</p></div>{selectedProject && <StatusPill tone="mint">{selectedProject.name}</StatusPill>}</div>
        {canManage && <form onSubmit={createProject} className="hp-workspace-form"><Input aria-label="نام پروژه جدید" placeholder="نام پروژه جدید" value={newProjectName} onChange={(event) => setNewProjectName(event.target.value)} /><label className="hp-workspace-permission" title="پروژهٔ خصوصی برای دارندگان «مشاهدهٔ همهٔ پروژه‌ها» دیده نمی‌شود"><input type="checkbox" checked={newProjectPrivate} onChange={(event) => setNewProjectPrivate(event.target.checked)} />پروژهٔ خصوصی</label><Button type="submit" disabled={isBusy || !newProjectName.trim()}>ایجاد پروژه</Button></form>}
        {teamProjects.length === 0 ? <p className="hp-empty-state">پروژه‌ای برای این تیم در دسترس نیست.</p> : <>
          <Select aria-label="پروژه" value={activeProjectId} onValueChange={setProjectId} options={teamProjects.map((project) => ({ value: project.id, label: project.name, description: project.description }))} className="max-w-sm" />
          {selectedProject?.description && <p className="mt-2 text-sm text-gray-500">{selectedProject.description}</p>}
          {selectedProject && <div className="hp-workspace-form" style={{ marginBlock: "var(--sp-3)" }}>
            <StatusPill tone={selectedProject.is_private ? "violet" : "mint"}>{selectedProject.is_private ? "خصوصی" : "عمومی (قابل مشاهده برای دارندگان دسترسی مشاهدهٔ همه)"}</StatusPill>
            {canManage && <Button type="button" variant="secondary" size="sm" disabled={isBusy} onClick={() => void mutate(() => workspaceApi.setProjectPrivacy(selectedProject.id, !selectedProject.is_private))}>{selectedProject.is_private ? "عمومی کردن" : "خصوصی کردن"}</Button>}
          </div>}
          {projectMembersLoading ? <p className="hp-panel__description" aria-live="polite">در حال دریافت اعضای پروژه…</p> : visibleProjectMembers.length === 0 ? <p className="hp-empty-state">عضوی برای این پروژه ثبت نشده است.</p> : <div className="hp-workspace-member-list hp-workspace-member-list--projects">{visibleProjectMembers.map((membership) => {
            const isLeader = visibleTeamMembers.some((member) => member.user.id === membership.user.id && member.role === "leader");
            const granted = membership.permissions ?? [];
            return <div key={membership.user.id} className="hp-workspace-member-row hp-workspace-project-member">
              <span className="hp-workspace-member-name">{membership.user.full_name || membership.user.email}</span>
              {isLeader ? <StatusPill tone="mint">سرپرست تیم — همه‌ی دسترسی‌ها</StatusPill>
                : <span className="hp-workspace-permissions">{PERMISSION_OPTIONS.map((option) => canManage
                  ? <label key={option.key} className="hp-workspace-permission"><input type="checkbox" disabled={isBusy} checked={granted.includes(option.key)} onChange={(event) => void togglePermission(membership.user.id, granted, option.key, event.target.checked)} />{option.label}</label>
                  : granted.includes(option.key) && <StatusPill key={option.key} tone="mint">{option.label}</StatusPill>)}</span>}
              {canManage && <Button type="button" variant="ghost" size="sm" disabled={isBusy} onClick={() => void mutate(() => workspaceApi.removeProjectMember(activeProjectId, membership.user.id))}>حذف</Button>}
            </div>;
          })}</div>}
          {canManage && <form onSubmit={addProjectMember} className="hp-workspace-form hp-workspace-form--members"><Select aria-label="عضو جدید پروژه" value={newProjectMemberId} onValueChange={setNewProjectMemberId} options={visibleTeamMembers.filter((member) => !visibleProjectMembers.some((projectMember) => projectMember.user.id === member.user.id)).map((member) => ({ value: member.user.id, label: member.user.full_name || member.user.email, description: member.role === "leader" ? "سرپرست تیم" : "عضو تیم" }))} placeholder="انتخاب عضو تیم" className="hp-workspace-grow" /><Button type="submit" disabled={isBusy || !newProjectMemberId}>افزودن به پروژه</Button></form>}
        </>}
      </GlassPanel>
    </>}
  </main>;
}
