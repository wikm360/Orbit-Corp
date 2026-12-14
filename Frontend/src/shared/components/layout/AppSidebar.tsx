"use client";

import Link from "next/link";
import { Brain, ChartNoAxesCombined, ChevronDown, FileText, Folder, LayoutGrid, LogOut, MessageCircle, PanelLeft, Plus, Search, ShieldCheck, Users, X } from "lucide-react";
import type { LucideIcon } from "lucide-react";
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
  | "panel" | "plus" | "chat" | "search" | "document" | "memory" | "workspace"
  | "folder" | "chevron" | "admin" | "users" | "chart" | "logout" | "close";

const icons: Record<IconName, LucideIcon> = {
  panel: PanelLeft,
  plus: Plus,
  chat: MessageCircle,
  search: Search,
  document: FileText,
  memory: Brain,
  workspace: LayoutGrid,
  folder: Folder,
  chevron: ChevronDown,
  admin: ShieldCheck,
  users: Users,
  chart: ChartNoAxesCombined,
  logout: LogOut,
  close: X,
};

function Icon({ name, className }: { name: IconName; className?: string }) {
  const IconComponent = icons[name];
  return <IconComponent aria-hidden="true" className={cn("h-5 w-5 shrink-0", className)} strokeWidth={1.8} />;
}

const NAV_ITEMS = [
  { href: "/chat", label: "دستیار", icon: "chat" as const, section: "chat" },
  { href: "/documents", label: "اسناد", icon: "document" as const, section: "documents" },
  { href: "/memories", label: "حافظه پروژه", icon: "memory" as const, section: "workspace" },
  { href: "/workspace", label: "فضای کاری", icon: "workspace" as const, section: "workspace", requiresWorkspaceAccess: true },
  { href: "/volume-reports", label: "گزارش حجم عملیات", icon: "chart" as const, section: "reports", requiresVolumeModule: true },
  { href: "/volume-reports/insights", label: "آزمایشگاه آنالیز داده", icon: "chart" as const, section: "reports", requiresVolumeModule: true },
  { href: "/budget-dashboard", label: "داشبورد بودجه", icon: "chart" as const, section: "finance", requiresAccountingAccess: true },
  { href: "/daily-payments", label: "پرداختی‌های روزانه", icon: "document" as const, section: "finance", requiresDailyPaymentsAccess: true, requiresDailyPayments: true },
  { href: "/admin", label: "مدیریت", icon: "admin" as const, section: "admin", adminOnly: true },
  { href: "/user-management", label: "مدیریت کاربران", icon: "users" as const, section: "admin", requiresUserManagement: true },
];

/** زیرمنوهای «دفتر فنی» — یک گروه جمع‌شونده با سه مسیر مستقل (فلگ دسترسی + فعال بودن ماژول). */
const TECHNICAL_OFFICE_SUBMENU = [
  { href: "/technical-office/contracts", label: "قراردادها", section: "technical" },
  { href: "/technical-office/statements", label: "صورت‌وضعیت‌ها", section: "technical" },
  { href: "/technical-office/incomes", label: "ثبت درآمد", section: "technical" },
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
  const activeSection = pathname.startsWith("/technical-office") ? "technical" :
    pathname.startsWith("/daily-payments") || pathname.startsWith("/budget-dashboard") ? "finance" :
    pathname.startsWith("/volume-reports") ? "reports" :
    pathname.startsWith("/documents") ? "documents" :
    pathname.startsWith("/workspace") || pathname.startsWith("/memories") ? "workspace" :
    pathname.startsWith("/admin") || pathname.startsWith("/user-management") ? "admin" :
    pathname.startsWith("/profile") ? "settings" : "chat";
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
        "orbit-sidebar fixed inset-y-0 right-0 z-50 flex w-[360px] flex-row border-l border-white/10 transition-[transform,width] duration-200 ease-out md:relative md:z-20 md:translate-x-0",
        isCollapsed && "orbit-sidebar--collapsed",
        isOpen ? "translate-x-0 shadow-2xl" : "translate-x-full",
        isCollapsed && "md:w-[68px]"
      )}
    >
      <nav className="orbit-icon-rail" aria-label="بخش‌های سامانه">
        <Link href="/chat" aria-label={branding.app_title} onClick={onClose} className="orbit-icon-rail__brand"><BrandLogo className="h-9 w-9" /></Link>
        <button type="button" onClick={onToggleCollapse} className="orbit-icon-button hidden md:inline-flex" aria-label={isCollapsed ? "باز کردن پنل کناری" : "جمع کردن پنل کناری"} title={isCollapsed ? "باز کردن پنل کناری" : "جمع کردن پنل کناری"}><Icon name="panel" className="h-4 w-4" /></button>
        {[ 
          { key: "chat", href: "/chat", label: "چت", icon: "chat" as const },
          ...(technicalOfficeVisible ? [{ key: "technical", href: "/technical-office/contracts", label: "دفتر فنی", icon: "folder" as const }] : []),
          ...((user?.daily_payments_access || user?.accounting_access) ? [{ key: "finance", href: user?.daily_payments_access && dailyPaymentsEnabled === true ? "/daily-payments" : "/budget-dashboard", label: "مالی", icon: "chart" as const }] : []),
          ...(volumeModuleEnabled === true ? [{ key: "reports", href: "/volume-reports", label: "گزارشات", icon: "chart" as const }] : []),
          { key: "documents", href: "/documents", label: "اسناد", icon: "document" as const },
          { key: "workspace", href: user?.workspace_access ? "/workspace" : "/memories", label: "کارپوشه", icon: "workspace" as const },
          ...((user?.role === "admin" || user?.role === "super_admin" || user?.user_management_access) ? [{ key: "admin", href: user?.role === "admin" || user?.role === "super_admin" ? "/admin" : "/user-management", label: "مدیریت", icon: "admin" as const }] : []),
          { key: "settings", href: "/profile", label: "تنظیمات", icon: "users" as const },
        ].map((item) => {
          const isActive = activeSection === item.key;
          return <Link key={item.key} href={item.href} onClick={onClose} aria-label={item.label} aria-current={isActive ? "page" : undefined} title={item.label} className={cn("orbit-icon-rail__item", isActive && "orbit-icon-rail__item--active")}><Icon name={item.icon} className="h-[19px] w-[19px]" /><span>{item.label}</span></Link>;
        })}
        <Link href="/profile" onClick={onClose} aria-label="پروفایل" title="پروفایل" className="orbit-icon-rail__profile"><span>{avatarLetter}</span></Link>
      </nav>
      <div className={cn("orbit-sidebar-panel", isCollapsed && "md:hidden")}>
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
        {NAV_ITEMS.filter((item) => item.section === activeSection && (!item.adminOnly || user?.role === "admin" || user?.role === "super_admin") && (!("requiresVolumeModule" in item) || volumeModuleEnabled === true) && (!("requiresWorkspaceAccess" in item) || user?.workspace_access === true) && (!("requiresUserManagement" in item) || user?.user_management_access === true) && (!("requiresAccountingAccess" in item) || user?.accounting_access === true) && (!("requiresDailyPaymentsAccess" in item) || user?.daily_payments_access === true) && (!("requiresDailyPayments" in item) || dailyPaymentsEnabled === true)).map((item) => {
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

        {technicalOfficeVisible && activeSection === "technical" && (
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
        {activeSection === "chat" ? (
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
      </div>
    </aside>
  );
}
