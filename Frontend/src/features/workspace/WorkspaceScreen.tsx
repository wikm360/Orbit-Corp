"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { Building2, FolderKanban, Plus, Users } from "lucide-react";
import { useAuthStore } from "@/features/auth/hooks/useAuthStore";
import { Button } from "@/shared/components/ui/Button";
import { Input } from "@/shared/components/ui/Input";
import { Select } from "@/shared/components/ui/Select";
import { Modal } from "@/shared/components/ui/Modal";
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
  const [activeSection, setActiveSection] = useState<"members" | "projects">("members");
  const [showTeamForm, setShowTeamForm] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<"project" | "team" | null>(null);
  const [preserveProjectDocuments, setPreserveProjectDocuments] = useState(true);
  const [newMemberRole, setNewMemberRole] = useState<"leader" | "member">("member");
  const [isBusy, setIsBusy] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const selectedTeam = overview?.teams.find((team) => team.id === teamId);
  const teamProjects = overview?.projects.filter((project) => project.team_id === teamId) ?? [];
  const activeProjectId = teamProjects.some((project) => project.id === projectId) ? projectId : teamProjects[0]?.id ?? "";
  const selectedProject = teamProjects.find((project) => project.id === activeProjectId);
  const visibleTeamMembers = loadedTeamId === teamId ? teamMembers : [];
  const visibleProjectMembers = loadedProjectId === activeProjectId ? projectMembers : [];
  const teamMembersLoading = Boolean(teamId && loadedTeamId !== teamId);
  const projectMembersLoading = Boolean(activeProjectId && loadedProjectId !== activeProjectId);
  const canManage = overview?.managedTeamIds.has(teamId) ?? false;
  const canDeleteProject = Boolean(selectedProject && (user?.role === "admin" || user?.role === "super_admin" || visibleTeamMembers.some((member) => member.user.id === user?.id && member.role === "leader")));
  const canDeleteTeam = Boolean(selectedTeam && (user?.role === "admin" || user?.role === "super_admin" || visibleTeamMembers.some((member) => member.user.id === user?.id && member.role === "leader")));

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

  async function deleteSelectedResource() {
    if (!deleteTarget) return;
    if (deleteTarget === "project" && !selectedProject) return;
    if (deleteTarget === "team" && !selectedTeam) return;
    setIsBusy(true);
    setError(null);
    try {
      const result: { preserved_document_count: number; deleted_project_count?: number } = deleteTarget === "team"
        ? await workspaceApi.deleteTeam(selectedTeam!.id, preserveProjectDocuments)
        : await workspaceApi.deleteProject(selectedProject!.id, preserveProjectDocuments);
      const deletedProjectCount = result.deleted_project_count ?? null;
      setNotice(preserveProjectDocuments
        ? `${deleteTarget === "team" ? "تیم" : "پروژه"} حذف شد؛ ${deletedProjectCount === null ? "" : `${deletedProjectCount.toLocaleString("fa-IR")} پروژه و `}${result.preserved_document_count.toLocaleString("fa-IR")} سند در کتابخانه نگهداری شد.`
        : `${deleteTarget === "team" ? "تیم و پروژه‌هایش" : "پروژه"} و اسناد آن حذف شدند.`);
      const deletedTeam = deleteTarget === "team";
      setDeleteTarget(null);
      setProjectId("");
      if (deletedTeam) setTeamId("");
      await refreshOverview();
    } catch (err) {
      setError(friendlyErrorMessage(err, "حذف پروژه ناموفق بود."));
    } finally {
      setIsBusy(false);
    }
  }

  if (user && !user.workspace_access) return <main className="hp-page"><GlassPanel role="alert" className="hp-workspace-denied">دسترسی به مدیریت فضای کاری برای شما فعال نیست.</GlassPanel></main>;

  return <main className="hp-page hp-workspace-page">
    <PageHeader eyebrow="سازمان" title="فضای کاری" description="تیم‌ها، پروژه‌ها و دسترسی اعضا را از یک‌جا مدیریت کنید." actions={<Button type="button" onClick={() => setShowTeamForm((value) => !value)}><Plus size={16} aria-hidden="true" />ساخت تیم</Button>} />
    {overview && <div className="hp-workspace-summary" aria-label="خلاصه فضای کاری">
      <div className="hp-workspace-summary__item"><Building2 size={18} aria-hidden="true" /><span>{overview.teams.length.toLocaleString("fa-IR")} تیم</span></div>
      <div className="hp-workspace-summary__item"><FolderKanban size={18} aria-hidden="true" /><span>{overview.projects.length.toLocaleString("fa-IR")} پروژه</span></div>
      {selectedTeam && <div className="hp-workspace-summary__current"><span>تیم انتخاب‌شده</span><strong>{selectedTeam.name}</strong></div>}
    </div>}
    {showTeamForm && <GlassPanel className="hp-workspace-create-team">
      <div className="hp-workspace-create-team__copy"><h2 className="hp-panel__title">تیم تازه</h2><p className="hp-panel__description">برای گروه‌بندی پروژه‌ها و اعضای سازمان یک تیم بسازید.</p></div>
      <form onSubmit={(event) => void createTeam(event)} className="hp-workspace-form"><Input autoFocus aria-label="نام تیم جدید" placeholder="مثلاً تیم اجرا" maxLength={80} value={newTeamName} onChange={(event) => setNewTeamName(event.target.value)} /><Button type="submit" disabled={isBusy || !newTeamName.trim()} isLoading={isBusy && Boolean(newTeamName.trim())}>ایجاد تیم</Button></form>
    </GlassPanel>}
    {error && <div role="alert" className="hp-inline-alert hp-workspace-error"><span>{error}</span><Button type="button" variant="ghost" size="sm" onClick={() => void refreshOverview()} disabled={isLoading}>تلاش دوباره</Button></div>}
    {notice && <div role="status" className="hp-workspace-notice">{notice}</div>}
    {isLoading && !overview && <div className="hp-workspace-skeleton" aria-label="در حال بارگذاری فضای کاری" aria-busy="true"><div className="hp-skeleton" /><div className="hp-skeleton" /></div>}
    {overview && overview.teams.length === 0 && <GlassPanel className="hp-workspace-empty"><span className="hp-workspace-empty__icon"><Building2 size={24} aria-hidden="true" /></span><h2>هنوز تیمی ندارید</h2><p>با ساخت اولین تیم می‌توانید پروژه‌ها و اعضا را در یک فضای مشترک مدیریت کنید.</p><Button type="button" onClick={() => setShowTeamForm(true)}><Plus size={16} aria-hidden="true" />ساخت اولین تیم</Button></GlassPanel>}
    {overview && overview.teams.length > 0 && <div className="hp-workspace-layout">
      <GlassPanel className="hp-workspace-team-panel">
        <div className="hp-workspace-panel-heading"><div><h2 className="hp-panel__title">تیم‌ها</h2><p className="hp-panel__description">برای دیدن جزئیات انتخاب کنید.</p></div><StatusPill>{overview.teams.length.toLocaleString("fa-IR")}</StatusPill></div>
        <nav className="hp-workspace-team-list" aria-label="انتخاب تیم">
          {overview.teams.map((team) => {
            const count = overview.projects.filter((project) => project.team_id === team.id).length;
            return <button key={team.id} type="button" className="hp-workspace-team-option" data-active={team.id === teamId} aria-current={team.id === teamId ? "true" : undefined} onClick={() => setTeamId(team.id)}>
              <span className="hp-workspace-team-option__icon"><Building2 size={17} aria-hidden="true" /></span><span className="hp-workspace-team-option__body"><strong>{team.name}</strong><small>{count.toLocaleString("fa-IR")} پروژه</small></span><span className="hp-workspace-team-option__chevron" aria-hidden="true">‹</span>
            </button>;
          })}
        </nav>
      </GlassPanel>
      <div className="hp-workspace-content">
        <GlassPanel className="hp-workspace-detail">
          <div className="hp-workspace-detail__top"><div className="hp-workspace-detail__identity"><span className="hp-workspace-detail__icon"><Building2 size={20} aria-hidden="true" /></span><div><p className="hp-page-header__eyebrow">مدیریت تیم</p><h2>{selectedTeam?.name ?? "تیم"}</h2>{selectedTeam?.description && <p className="hp-panel__description">{selectedTeam.description}</p>}</div></div><div className="hp-workspace-detail__actions">{canManage && <StatusPill tone="mint">قابل مدیریت</StatusPill>}{canDeleteTeam && <Button type="button" variant="danger" size="sm" disabled={isBusy} onClick={() => { setPreserveProjectDocuments(true); setDeleteTarget("team"); }}>حذف تیم</Button>}</div></div>
          <div className="hp-workspace-tabs" role="tablist" aria-label="بخش‌های تیم">
            <button type="button" role="tab" aria-selected={activeSection === "members"} className="hp-workspace-tab" data-active={activeSection === "members"} onClick={() => setActiveSection("members")}><Users size={16} aria-hidden="true" />اعضای تیم<StatusPill>{visibleTeamMembers.length.toLocaleString("fa-IR")}</StatusPill></button>
            <button type="button" role="tab" aria-selected={activeSection === "projects"} className="hp-workspace-tab" data-active={activeSection === "projects"} onClick={() => setActiveSection("projects")}><FolderKanban size={16} aria-hidden="true" />پروژه‌ها<StatusPill>{teamProjects.length.toLocaleString("fa-IR")}</StatusPill></button>
          </div>
          {activeSection === "members" ? <section role="tabpanel" className="hp-workspace-tab-panel" aria-label="اعضای تیم">
            <div className="hp-workspace-panel-heading"><div><h3 className="hp-panel__title">اعضای تیم</h3><p className="hp-panel__description">افرادی که به این تیم دسترسی دارند.</p></div>{canManage && <StatusPill tone="violet">مدیریت اعضا</StatusPill>}</div>
            {teamMembersLoading ? <p className="hp-workspace-loading" aria-live="polite">در حال دریافت اعضای تیم…</p> : visibleTeamMembers.length === 0 ? <p className="hp-empty-state">عضوی برای این تیم ثبت نشده است.</p> : <div className="hp-workspace-member-list">{visibleTeamMembers.map((membership) => <div key={membership.user.id} className="hp-workspace-member-row"><span className="hp-workspace-avatar" aria-hidden="true">{(membership.user.full_name || membership.user.email).slice(0, 1)}</span><span className="hp-workspace-member-name"><strong>{membership.user.full_name || membership.user.email}</strong>{membership.user.full_name && <small>{membership.user.email}</small>}</span><StatusPill tone={membership.role === "leader" ? "mint" : "neutral"}>{membership.role === "leader" ? "سرپرست" : "عضو"}</StatusPill>{canManage && (membership.role === "member" || user?.workspace_access) && <Button type="button" variant="ghost" size="sm" disabled={isBusy} onClick={() => void mutate(() => workspaceApi.removeTeamMember(teamId, membership.user.id))}>حذف</Button>}</div>)}</div>}
            {canManage && <form onSubmit={addTeamMember} className="hp-workspace-add-form"><div><h3>افزودن عضو</h3><p>کاربر و نقش او را برای این تیم انتخاب کنید.</p></div><div className="hp-workspace-add-form__controls"><Select aria-label="کاربر جدید تیم" value={newTeamMemberId} onValueChange={setNewTeamMemberId} options={directory.filter((candidate) => !visibleTeamMembers.some((member) => member.user.id === candidate.id)).map((candidate) => ({ value: candidate.id, label: candidate.full_name || candidate.email, description: candidate.full_name ? candidate.email : undefined }))} placeholder="انتخاب کاربر" className="hp-workspace-grow" /><Select aria-label="نقش در تیم" value={newMemberRole} onValueChange={(next) => setNewMemberRole(next as "leader" | "member")} options={[{ value: "member", label: "عضو" }, { value: "leader", label: "سرپرست" }]} className="hp-workspace-role" /><Button type="submit" disabled={isBusy || !newTeamMemberId.trim()}>افزودن</Button></div></form>}
          </section> : <section role="tabpanel" className="hp-workspace-tab-panel" aria-label="پروژه‌های تیم">
            <div className="hp-workspace-panel-heading"><div><h3 className="hp-panel__title">پروژه‌های تیم</h3><p className="hp-panel__description">پروژه را انتخاب کنید تا اعضا و دسترسی‌های آن را ببینید.</p></div></div>
            {canManage && <form onSubmit={createProject} className="hp-workspace-project-create"><Input aria-label="نام پروژه جدید" placeholder="نام پروژه جدید" value={newProjectName} onChange={(event) => setNewProjectName(event.target.value)} /><label className="hp-workspace-permission" title="پروژهٔ خصوصی برای دارندگان «مشاهدهٔ همهٔ پروژه‌ها» دیده نمی‌شود"><input type="checkbox" checked={newProjectPrivate} onChange={(event) => setNewProjectPrivate(event.target.checked)} />خصوصی</label><Button type="submit" disabled={isBusy || !newProjectName.trim()}><Plus size={15} aria-hidden="true" />ایجاد پروژه</Button></form>}
            {teamProjects.length === 0 ? <p className="hp-empty-state">پروژه‌ای برای این تیم در دسترس نیست.</p> : <>
              <Select aria-label="پروژه" value={activeProjectId} onValueChange={setProjectId} options={teamProjects.map((project) => ({ value: project.id, label: project.name, description: project.description }))} className="hp-workspace-project-select" />
              {selectedProject && <div className="hp-workspace-project-meta"><div><h3>{selectedProject.name}</h3>{selectedProject.description && <p>{selectedProject.description}</p>}</div><StatusPill tone={selectedProject.is_private ? "violet" : "mint"}>{selectedProject.is_private ? "خصوصی" : "عمومی"}</StatusPill>{canManage && <Button type="button" variant="secondary" size="sm" disabled={isBusy} onClick={() => void mutate(() => workspaceApi.setProjectPrivacy(selectedProject.id, !selectedProject.is_private))}>{selectedProject.is_private ? "عمومی کردن" : "خصوصی کردن"}</Button>}{canDeleteProject && <Button type="button" variant="danger" size="sm" disabled={isBusy} onClick={() => { setPreserveProjectDocuments(true); setDeleteTarget("project"); }}>حذف پروژه</Button>}</div>}
              <div className="hp-workspace-panel-heading hp-workspace-project-members-heading"><div><h3 className="hp-panel__title">اعضای پروژه</h3><p className="hp-panel__description">دسترسی‌های هر عضو را مدیریت کنید.</p></div></div>
              {projectMembersLoading ? <p className="hp-workspace-loading" aria-live="polite">در حال دریافت اعضای پروژه…</p> : visibleProjectMembers.length === 0 ? <p className="hp-empty-state">عضوی برای این پروژه ثبت نشده است.</p> : <div className="hp-workspace-member-list hp-workspace-member-list--projects">{visibleProjectMembers.map((membership) => {
                const isLeader = visibleTeamMembers.some((member) => member.user.id === membership.user.id && member.role === "leader");
                const granted = membership.permissions ?? [];
                return <div key={membership.user.id} className="hp-workspace-member-row hp-workspace-project-member"><span className="hp-workspace-avatar" aria-hidden="true">{(membership.user.full_name || membership.user.email).slice(0, 1)}</span><span className="hp-workspace-member-name"><strong>{membership.user.full_name || membership.user.email}</strong>{membership.user.full_name && <small>{membership.user.email}</small>}</span>{isLeader ? <StatusPill tone="mint">سرپرست تیم · همهٔ دسترسی‌ها</StatusPill> : <span className="hp-workspace-permissions">{PERMISSION_OPTIONS.map((option) => canManage ? <label key={option.key} className="hp-workspace-permission"><input type="checkbox" disabled={isBusy} checked={granted.includes(option.key)} onChange={(event) => void togglePermission(membership.user.id, granted, option.key, event.target.checked)} />{option.label}</label> : granted.includes(option.key) && <StatusPill key={option.key} tone="mint">{option.label}</StatusPill>)}</span>}{canManage && <Button type="button" variant="ghost" size="sm" disabled={isBusy} onClick={() => void mutate(() => workspaceApi.removeProjectMember(activeProjectId, membership.user.id))}>حذف</Button>}</div>;
              })}</div>}
              {canManage && <form onSubmit={addProjectMember} className="hp-workspace-add-form"><div><h3>افزودن به پروژه</h3><p>فقط اعضای این تیم را می‌توانید به پروژه اضافه کنید.</p></div><div className="hp-workspace-add-form__controls"><Select aria-label="عضو جدید پروژه" value={newProjectMemberId} onValueChange={setNewProjectMemberId} options={visibleTeamMembers.filter((member) => !visibleProjectMembers.some((projectMember) => projectMember.user.id === member.user.id)).map((member) => ({ value: member.user.id, label: member.user.full_name || member.user.email, description: member.role === "leader" ? "سرپرست تیم" : "عضو تیم" }))} placeholder="انتخاب عضو تیم" className="hp-workspace-grow" /><Button type="submit" disabled={isBusy || !newProjectMemberId}>افزودن</Button></div></form>}
            </>}
          </section>}
        </GlassPanel>
      </div>
    </div>}
    <Modal isOpen={deleteTarget !== null} onClose={() => !isBusy && setDeleteTarget(null)} title={`حذف ${deleteTarget === "team" ? "تیم" : "پروژه"}`} maxWidthClassName="max-w-lg">
      <div className="hp-workspace-delete-dialog">
        {deleteTarget === "team"
          ? <p>تیم «{selectedTeam?.name}» و همهٔ {teamProjects.length.toLocaleString("fa-IR")} پروژهٔ زیرمجموعه‌اش برای همیشه حذف می‌شوند. گفتگوهای گروهی، حافظه‌ها و گزارش‌های حجم این پروژه‌ها نیز برای همیشه حذف می‌شوند.</p>
          : <p>پروژهٔ «{selectedProject?.name}» برای همیشه حذف می‌شود. گفتگوی گروهی، حافظه‌ها و گزارش‌های حجم این پروژه نیز برای همیشه حذف می‌شوند.</p>}
        {preserveProjectDocuments && (deleteTarget === "team" ? teamProjects.some((project) => project.is_private) : selectedProject?.is_private) && (
          <p className="hp-inline-alert" role="alert">{deleteTarget === "team" ? "این تیم پروژهٔ خصوصی دارد" : "این پروژه خصوصی است"}؛ با نگهداری فایل‌ها، اسناد خصوصی برای همهٔ کاربران قابل مشاهده می‌شوند.</p>
        )}
        <fieldset className="hp-workspace-delete-options">
          <legend>با فایل‌های اسناد چه شود؟</legend>
          <label><input type="radio" name="preserve-project-documents" checked={preserveProjectDocuments} onChange={() => setPreserveProjectDocuments(true)} /><span><strong>نگهداری فایل‌ها (پیشنهادی)</strong><small>فایل‌ها و پردازش فعلی‌شان به کتابخانه منتقل می‌شوند و برای همه قابل مشاهده خواهند بود.</small></span></label>
          <label><input type="radio" name="preserve-project-documents" checked={!preserveProjectDocuments} onChange={() => setPreserveProjectDocuments(false)} /><span><strong>حذف فایل‌ها</strong><small>فایل‌ها، متن‌های ایندکس‌شده و embeddingهایشان هم پاک می‌شوند.</small></span></label>
        </fieldset>
        {error && <p className="hp-inline-alert" role="alert">{error}</p>}
        <div className="hp-workspace-delete-actions"><Button type="button" variant="secondary" disabled={isBusy} onClick={() => setDeleteTarget(null)}>انصراف</Button><Button type="button" variant="danger" isLoading={isBusy} disabled={isBusy} onClick={() => void deleteSelectedResource()}>{deleteTarget === "team" ? "حذف دائمی تیم" : "حذف دائمی پروژه"}</Button></div>
      </div>
    </Modal>
  </main>;
}
