"use client";

import Link from "next/link";
import { BrandLogo } from "@/features/branding/BrandLogo";
import { useBranding } from "@/features/branding/BrandingProvider";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { chatApi } from "@/features/chat/api/chatApi";
import { Conversation } from "@/features/chat/types";
import { Project, User } from "@/shared/types";
import { cn } from "@/shared/lib/utils";
import { useVolumeEnabled } from "@/features/volume-reports/hooks/useVolumeEnabled";
import { useTechnicalOfficeEnabled } from "@/features/technical-office/hooks/useTechnicalOfficeEnabled";
import { useDailyPaymentsEnabled } from "@/features/daily-payments/hooks/useDailyPaymentsEnabled";
import { loadWorkspace } from "@/shared/lib/workspaceApi";
import { authApi } from "@/features/auth/api/authApi";
import { useAuthStore } from "@/features/auth/hooks/useAuthStore";

type IconName =
  | "panel"
  | "plus"
  | "chat"
  | "search"
  | "document"
  | "memory"
  | "workspace"
  | "folder"
  | "chevron"
  | "admin"
  | "users"
  | "chart"
  | "logout"
  | "close";

const paths: Record<IconName, React.ReactNode> = {
  panel: <><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/></>,
  plus: <path d="M12 5v14M5 12h14"/>,
  chat: <path d="M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4z"/>,
  search: <><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></>,
  document: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h6"/></>,
  memory: <><path d="M9.5 4.5A3.5 3.5 0 0 0 6 8v1a3 3 0 0 0-1 5.83V16a4 4 0 0 0 4 4h1V4.5h-.5ZM14.5 4.5A3.5 3.5 0 0 1 18 8v1a3 3 0 0 1 1 5.83V16a4 4 0 0 1-4 4h-1V4.5h.5Z"/><path d="M7 10h3M14 10h3M7 15h3M14 15h3"/></>,
  workspace: <><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M9 9v12"/></>,
  folder: <><path d="M3 7.5A2.5 2.5 0 0 1 5.5 5H10l2 2h6.5A2.5 2.5 0 0 1 21 9.5v7A2.5 2.5 0 0 1 18.5 19h-13A2.5 2.5 0 0 1 3 16.5z"/><path d="M3 10h18"/></>,
  chevron: <path d="m6 9 6 6 6-6"/>,
  users: <><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.5a3.5 3.5 0 0 1 0 7M18 14.5a6.5 6.5 0 0 1 3.5 5.5"/></>,
  chart: <><path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/></>,
  admin: <><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></>,
  logout: <><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5M21 12H9"/></>,
  close: <path d="m18 6-12 12M6 6l12 12"/>,
};

function Icon({ name, className }: { name: IconName; className?: string }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={cn("h-5 w-5 shrink-0", className)}
    >
      {paths[name]}
    </svg>
  );
}

const NAV_ITEMS = [
  { href: "/chat", label: "دستیار", icon: "chat" as const },
  { href: "/documents", label: "اسناد", icon: "document" as const },
  { href: "/memories", label: "حافظه پروژه", icon: "memory" as const },
  { href: "/workspace", label: "فضای کاری", icon: "workspace" as const, requiresWorkspaceAccess: true },
  { href: "/volume-reports", label: "گزارش حجم عملیات", icon: "chart" as const, requiresVolumeModule: true },
  { href: "/volume-reports/insights", label: "آزمایشگاه آنالیز داده", icon: "chart" as const, requiresVolumeModule: true },
  { href: "/budget-dashboard", label: "داشبورد بودجه", icon: "chart" as const, requiresAccountingAccess: true },
  { href: "/daily-payments", label: "پرداختی‌های روزانه", icon: "document" as const, requiresDailyPaymentsAccess: true, requiresDailyPayments: true },
  { href: "/admin", label: "مدیریت", icon: "admin" as const, adminOnly: true },
  { href: "/user-management", label: "مدیریت کاربران", icon: "users" as const, requiresUserManagement: true },
];

/** زیرمنوهای «دفتر فنی» — یک گروه جمع‌شونده با سه مسیر مستقل (فلگ دسترسی + فعال بودن ماژول). */
const TECHNICAL_OFFICE_SUBMENU = [
  { href: "/technical-office/contracts", label: "قراردادها" },
  { href: "/technical-office/statements", label: "صورت‌وضعیت‌ها" },
  { href: "/technical-office/incomes", label: "ثبت درآمد" },
];

interface AppSidebarProps {
  user: User | null;
  isOpen: boolean;
  isCollapsed: boolean;
  onClose: () => void;
  onToggleCollapse: () => void;
  onLogout: () => void;
}

export function AppSidebar({
  user,
  isOpen,
  isCollapsed,
  onClose,
  onToggleCollapse,
  onLogout,
}: AppSidebarProps) {
  const pathname = usePathname();
  const volumeModuleEnabled = useVolumeEnabled();
  const technicalOfficeEnabled = useTechnicalOfficeEnabled();
  const dailyPaymentsEnabled = useDailyPaymentsEnabled();
  const technicalOfficeVisible = user?.technical_office_access === true && technicalOfficeEnabled !== false;
  // null = follow the route (open when inside the module); true/false = the user's manual toggle.
  const [technicalOfficeManual, setTechnicalOfficeManual] = useState<boolean | null>(null);
  const technicalOfficeExpanded = technicalOfficeManual ?? pathname.startsWith("/technical-office");
  const branding = useBranding();
  const setUser = useAuthStore((state) => state.setUser);
  const userId = user?.id;
  // The cached profile is persisted, so permissions a super admin granted/revoked would only show after a re-login.
  useEffect(() => {
    if (!userId) return;
    authApi.me().then(setUser).catch(() => {});
  }, [userId, setUser]);
  const router = useRouter();
  const searchParams = useSearchParams();
  const activeConversationId = searchParams.get("conversation");
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [openProjectIds, setOpenProjectIds] = useState<Set<string>>(new Set());
  const [isLoading, setIsLoading] = useState(false);
  const [hasError, setHasError] = useState(false);
  const [search, setSearch] = useState("");
  const normalizedSearch = search.trim().toLocaleLowerCase("fa-IR");

  const { projectSections, otherConversations, hasVisibleResult } = useMemo(() => {
    const projectIds = new Set(projects.map((project) => project.id));
    const matchesConversation = (conversation: Conversation) =>
      !normalizedSearch || conversation.title.toLocaleLowerCase("fa-IR").includes(normalizedSearch);
    const sections = projects.map((project) => {
      const conversationsForProject = conversations.filter(
        (conversation) => (conversation.project_id || conversation.linked_project_id) === project.id
      );
      const projectMatches = project.name.toLocaleLowerCase("fa-IR").includes(normalizedSearch);
      const visibleConversations = projectMatches
        ? conversationsForProject
        : conversationsForProject.filter(matchesConversation);
      return {
        project,
        conversations: conversationsForProject,
        visibleConversations,
        isVisible: !normalizedSearch || projectMatches || visibleConversations.length > 0,
      };
    });
    const other = conversations.filter((conversation) => {
      const projectId = conversation.project_id || conversation.linked_project_id;
      return (!projectId || !projectIds.has(projectId)) && matchesConversation(conversation);
    });
    return {
      projectSections: sections,
      otherConversations: other,
      hasVisibleResult: sections.some((section) => section.isVisible) || other.length > 0,
    };
  }, [conversations, normalizedSearch, projects]);

  const loadConversations = useCallback(async () => {
    if (pathname !== "/chat") return;
    setIsLoading(true);
    try {
      const [items, workspace] = await Promise.all([
        chatApi.listConversations(),
        user ? loadWorkspace(user) : Promise.resolve(null),
      ]);
      setConversations(items);
      setProjects(workspace?.projects ?? []);
      const activeConversation = items.find((item) => item.id === activeConversationId);
      const activeProjectId = activeConversation?.project_id || activeConversation?.linked_project_id;
      if (activeProjectId) {
        setOpenProjectIds((current) => {
          if (current.has(activeProjectId)) return current;
          const next = new Set(current);
          next.add(activeProjectId);
          return next;
        });
      }
      setHasError(false);
    } catch {
      setHasError(true);
    } finally {
      setIsLoading(false);
    }
  }, [activeConversationId, pathname, user]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadConversations(), 0);
    return () => window.clearTimeout(timer);
  }, [activeConversationId, loadConversations]);

  useEffect(() => {
    const refresh = () => void loadConversations();
    window.addEventListener("orbit:conversations-changed", refresh);
    return () => window.removeEventListener("orbit:conversations-changed", refresh);
  }, [loadConversations]);

  const userLabel = user?.full_name?.trim() || user?.email || "حساب کاربری";
  const avatarLetter = userLabel.slice(0, 1).toLocaleUpperCase("fa-IR");

  function startNewConversation() {
    router.push(`/chat?new=${Date.now()}`);
    onClose();
  }

  function toggleProject(projectId: string) {
    setOpenProjectIds((current) => {
      const next = new Set(current);
      if (next.has(projectId)) next.delete(projectId);
      else next.add(projectId);
      return next;
    });
  }

  function selectConversation(conversationId: string) {
    router.push(`/chat?conversation=${conversationId}`);
    onClose();
  }

  function conversationButton(conversation: Conversation) {
    return (
      <button
        key={conversation.id}
        type="button"
        aria-label={conversation.title}
        onClick={() => selectConversation(conversation.id)}
        className={cn(
          "mb-1 flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-right text-[12px] text-slate-400 transition hover:bg-white/[0.06] hover:text-white",
          conversation.id === activeConversationId && "bg-white/10 font-medium text-white"
        )}
      >
        <Icon name={conversation.type === "project_group" ? "workspace" : "chat"} className="h-3.5 w-3.5 text-slate-500" />
        <span className="min-w-0 flex-1 truncate">{conversation.title}</span>
        {conversation.type === "project_group" && <span aria-hidden="true" className="h-1.5 w-1.5 shrink-0 rounded-full bg-teal-400" />}
      </button>
    );
  }

  return (
    <aside
      aria-label="نوار کناری اصلی"
      className={cn(
        "orbit-sidebar fixed inset-y-0 right-0 z-50 flex w-[272px] flex-col border-l border-white/5 bg-ground p-3 transition-[transform,width] duration-200 ease-out md:relative md:z-20 md:translate-x-0",
        isOpen ? "translate-x-0 shadow-2xl" : "translate-x-full",
        isCollapsed && "md:w-[72px]"
      )}
    >
      <div className="flex h-14 items-center gap-2 px-1">
        <Link
          href="/chat"
          onClick={onClose}
          className={cn(
            "flex min-w-0 flex-1 items-center gap-2 rounded-xl p-1.5 transition hover:bg-white/[0.05]",
            isCollapsed && "md:hidden"
          )}
          aria-label={branding.app_title}
        >
          <BrandLogo className="h-9 w-9 shrink-0" />
          <span className={cn("min-w-0", isCollapsed && "md:hidden")}><span className="block truncate text-sm font-bold text-white">{branding.short_name}</span><span className="mt-1 block text-[9px] tracking-[0.18em] text-slate-400" dir="ltr">{branding.product_label}</span></span>
        </Link>
        <button
          type="button"
          onClick={onToggleCollapse}
          className="hidden rounded-xl p-2 text-slate-300 transition hover:bg-white/[0.06] hover:text-white md:block"
          aria-label={isCollapsed ? "باز کردن نوار کناری" : "جمع کردن نوار کناری"}
          title={isCollapsed ? "باز کردن نوار کناری" : "جمع کردن نوار کناری"}
        >
          <Icon name="panel" />
        </button>
        <button
          type="button"
          onClick={onClose}
          className="rounded-xl p-2 text-slate-300 transition hover:bg-white/[0.06] md:hidden"
          aria-label="بستن نوار کناری"
        >
          <Icon name="close" />
        </button>
      </div>

      <button
        type="button"
        onClick={startNewConversation}
        className={cn(
          "mb-5 mt-6 flex h-11 w-full items-center justify-center gap-3 rounded-xl border border-teal-400/30 bg-teal-500/15 px-3 text-sm font-medium text-teal-100 transition hover:bg-teal-500/25 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-300",
          isCollapsed && "md:justify-center md:px-0"
        )}
        title={isCollapsed ? "گفتگوی جدید" : undefined}
      >
        <Icon name="plus" />
        <span className={cn(isCollapsed && "md:hidden")}>گفتگوی جدید</span>
      </button>

      <nav aria-label="ناوبری اصلی" className="space-y-1">
        {NAV_ITEMS.filter((item) => (!item.adminOnly || user?.role === "admin" || user?.role === "super_admin") && (!("requiresVolumeModule" in item) || volumeModuleEnabled === true) && (!("requiresWorkspaceAccess" in item) || user?.workspace_access === true) && (!("requiresUserManagement" in item) || user?.user_management_access === true) && (!("requiresAccountingAccess" in item) || user?.accounting_access === true) && (!("requiresDailyPaymentsAccess" in item) || user?.daily_payments_access === true) && (!("requiresDailyPayments" in item) || dailyPaymentsEnabled === true)).map((item) => {
          const isActive =
            item.href === "/volume-reports"
              ? pathname.startsWith("/volume-reports") && !pathname.startsWith("/volume-reports/insights")
              : pathname.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={onClose}
              title={isCollapsed ? item.label : undefined}
              className={cn(
                "flex h-11 items-center gap-3 rounded-xl px-3 text-sm text-slate-300 transition hover:bg-white/[0.06] hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300",
                isActive && "bg-white/[0.09] font-medium text-white",
                isCollapsed && "md:justify-center md:px-0"
              )}
            >
              <Icon name={item.icon} />
              <span className={cn(isCollapsed && "md:hidden")}>{item.label}</span>
            </Link>
          );
        })}

        {technicalOfficeVisible && (
          <div>
            <button
              type="button"
              aria-expanded={technicalOfficeExpanded}
              onClick={() => setTechnicalOfficeManual(technicalOfficeExpanded ? false : true)}
              title={isCollapsed ? "دفتر فنی" : undefined}
              className={cn(
                "flex h-11 w-full items-center gap-3 rounded-xl px-3 text-sm text-slate-300 transition hover:bg-white/[0.06] hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300",
                pathname.startsWith("/technical-office") && "bg-white/[0.09] font-medium text-white",
                isCollapsed && "md:justify-center md:px-0"
              )}
            >
              <Icon name="folder" />
              <span className={cn("min-w-0 flex-1 text-right", isCollapsed && "md:hidden")}>دفتر فنی</span>
              <Icon name="chevron" className={cn("h-3.5 w-3.5 text-slate-500 transition-transform", technicalOfficeExpanded && "rotate-180", isCollapsed && "md:hidden")} />
            </button>
            {technicalOfficeExpanded && (
              <div className={cn("mt-1 mr-4 space-y-0.5 border-r border-white/10 pr-2", isCollapsed && "md:hidden")}>
                {TECHNICAL_OFFICE_SUBMENU.map((item) => {
                  const isActive = pathname === item.href;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      onClick={onClose}
                      className={cn(
                        "flex h-9 items-center rounded-lg px-3 text-[12px] text-slate-400 transition hover:bg-white/[0.06] hover:text-white",
                        isActive && "bg-white/[0.09] font-medium text-white"
                      )}
                    >
                      {item.label}
                    </Link>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </nav>

      <div className={cn("my-5 h-px bg-white/10", isCollapsed && "md:mx-1")} />

      <div className={cn("min-h-0 flex-1", isCollapsed && "md:hidden")}>
        {pathname === "/chat" ? (
          <div className="flex h-full min-h-0 flex-col">
            <div className="flex items-center justify-between px-3 pb-2">
              <span className="text-xs font-medium text-slate-400">پروژه‌ها و گفتگوها</span>
              <span className="text-[10px] text-slate-500">{conversations.length.toLocaleString("fa-IR")}</span>
            </div>
            <label className="mx-1 mb-3 flex items-center gap-2 rounded-lg border border-white/10 bg-white/[0.03] px-2.5 py-2 text-slate-400">
              <Icon name="search" className="h-3.5 w-3.5" />
              <input aria-label="جست‌وجوی گفتگوها" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="جست‌وجوی پروژه یا گفتگو" className="min-w-0 flex-1 bg-transparent text-[11px] text-slate-200 outline-none placeholder:text-slate-500" />
            </label>
            <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-1 pb-2">
              {isLoading && conversations.length === 0 && projects.length === 0 && (
                <div className="space-y-2 px-2 py-1" aria-label="در حال دریافت گفتگوها">
                  {[0, 1, 2].map((item) => <div key={item} className="h-8 animate-pulse rounded-lg bg-black/[0.045]" />)}
                </div>
              )}
              {!isLoading && hasError && (
                <button type="button" onClick={() => void loadConversations()} className="w-full rounded-xl px-3 py-3 text-right text-xs leading-5 text-red-600 hover:bg-red-50">
                  دریافت تاریخچه ناموفق بود؛ تلاش دوباره
                </button>
              )}
              {!isLoading && !hasError && conversations.length === 0 && projects.length === 0 && (
                <p className="px-3 py-3 text-xs leading-6 text-slate-400">پروژه‌ها و گفتگوهای شما اینجا نمایش داده می‌شوند.</p>
              )}
              {!isLoading && !hasError && normalizedSearch && !hasVisibleResult && <p className="px-3 py-4 text-xs text-slate-400">پروژه یا گفتگویی با این عنوان پیدا نشد.</p>}

              {!hasError && projectSections.some((section) => section.isVisible) && (
                <div className="mb-3">
                  <p className="px-2 pb-1.5 text-[10px] font-medium tracking-wide text-slate-500">پروژه‌ها</p>
                  <div className="space-y-1">
                    {projectSections.filter((section) => section.isVisible).map(({ project, conversations: projectConversations, visibleConversations }) => {
                      const isExpanded = Boolean(normalizedSearch) || openProjectIds.has(project.id);
                      const regionId = `project-conversations-${project.id}`;
                      return (
                        <section key={project.id} className="rounded-xl border border-white/[0.04] bg-black/[0.04]">
                          <button
                            type="button"
                            aria-expanded={isExpanded}
                            aria-controls={regionId}
                            onClick={() => toggleProject(project.id)}
                            className={cn(
                              "flex w-full items-center gap-2 rounded-xl px-2.5 py-2.5 text-right text-xs font-medium text-slate-300 transition hover:bg-white/[0.06] hover:text-white",
                              isExpanded && "text-white"
                            )}
                          >
                            <span className={cn("grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-white/[0.06] text-slate-400", isExpanded && "bg-teal-500/15 text-teal-300")}>
                              <Icon name="folder" className="h-4 w-4" />
                            </span>
                            <span className="min-w-0 flex-1 truncate">{project.name}</span>
                            <span className="min-w-5 rounded-full bg-white/[0.06] px-1.5 py-0.5 text-center text-[9px] text-slate-500">{projectConversations.length.toLocaleString("fa-IR")}</span>
                            <Icon name="chevron" className={cn("h-3.5 w-3.5 text-slate-500 transition-transform", isExpanded && "rotate-180")} />
                          </button>
                          {isExpanded && (
                            <div id={regionId} className="mx-2 mb-2 border-r border-white/10 pr-2">
                              {visibleConversations.length > 0
                                ? visibleConversations.map(conversationButton)
                                : <p className="px-2 py-2 text-[11px] leading-5 text-slate-500">هنوز گفتگویی برای این پروژه ثبت نشده است.</p>}
                            </div>
                          )}
                        </section>
                      );
                    })}
                  </div>
                </div>
              )}

              {!hasError && otherConversations.length > 0 && (
                <div>
                  <div className="flex items-center justify-between px-2 pb-1.5">
                    <span className="text-[10px] font-medium tracking-wide text-slate-500">گفتگوهای بدون پروژه</span>
                    <span className="text-[9px] text-slate-600">{otherConversations.length.toLocaleString("fa-IR")}</span>
                  </div>
                  {otherConversations.map(conversationButton)}
                </div>
              )}
            </div>
          </div>
        ) : (
          <div className="px-3 py-2">
            <p className="text-xs font-medium text-slate-400">فضای کاری سازمان</p>
            <p className="mt-2 text-xs leading-6 text-slate-400">مدیریت دانش، اسناد و دسترسی‌های تیم در یک محیط یکپارچه.</p>
          </div>
        )}
      </div>

      <div className="mt-auto border-t border-white/10 pt-3">
        <div className={cn("flex items-center gap-2 rounded-xl p-2 hover:bg-white/[0.05]", isCollapsed && "md:justify-center")}>
          <Link href="/profile" onClick={onClose} title="پروفایل و مصرف من" aria-label="پروفایل و مصرف من" className="flex min-w-0 flex-1 items-center gap-2 rounded-lg">
            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-teal-500/20 text-xs font-semibold text-teal-100">{avatarLetter}</span>
            <div className={cn("min-w-0 flex-1", isCollapsed && "md:hidden")}>
              <p className="truncate text-xs font-semibold text-slate-100">{userLabel}</p>
              <p className="mt-0.5 truncate text-[10px] text-slate-400">
                {user?.is_impersonated
                  ? "کاربر سوییچ‌شده (مشاهده)"
                  : user?.role === "super_admin"
                  ? "مدیر ارشد سازمان"
                  : user?.role === "admin"
                  ? "مدیر سازمان"
                  : "عضو سازمان"}{" "}
                · مصرف من
              </p>
            </div>
          </Link>
          <button
            type="button"
            onClick={onLogout}
            className={cn("rounded-lg p-2 text-slate-400 transition hover:bg-white/10 hover:text-red-300", isCollapsed && "md:hidden")}
            aria-label="خروج از حساب"
            title="خروج"
          >
            <Icon name="logout" className="h-4 w-4" />
          </button>
        </div>
      </div>
    </aside>
  );
}
