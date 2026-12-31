import type { User } from "@/shared/types";

import type { IconName } from "./icons";

/**
 * Navigation model shared by the two sidebars:
 *  - the main sidebar (AppSidebar) — the icon rail, one entry per *section*;
 *  - the sub-sidebar (SubSidebar) — the panel beside it, listing what lives *inside* the active section.
 * A section only gets a sub-sidebar when it has something to list (see `hasSubSidebar`).
 */

export type SidebarSection = "chat" | "commerce" | "technical" | "finance" | "reports" | "lab" | "documents" | "workspace" | "admin" | "settings";

/** `null` while a module probe is still running, then true/false. */
type Flag = boolean | null | undefined;

export interface SidebarContext {
  user: User | null;
  volumeEnabled: Flag;
  technicalOfficeEnabled: Flag;
  dailyPaymentsEnabled: Flag;
  dailyExpensesEnabled: Flag;
  /** True only when the lab is on and this user holds one of its capabilities. */
  dataLabEnabled: Flag;
  commerceEnabled: Flag;
  /** True when the user manages the memory of at least one project. */
  managesProjects: Flag;
}

export interface RailItem {
  key: SidebarSection;
  href: string;
  label: string;
  icon: IconName;
}

export interface SubNavItem {
  href: string;
  label: string;
  icon: IconName;
  section: SidebarSection;
  visible?: (ctx: SidebarContext) => boolean;
  /** Defaults to `pathname.startsWith(href)`. */
  isActive?: (pathname: string) => boolean;
}

const isAdmin = (user: User | null) => user?.role === "admin" || user?.role === "super_admin";

export function sectionForPath(pathname: string): SidebarSection {
  if (pathname.startsWith("/commerce")) return "commerce";
  if (pathname.startsWith("/technical-office")) return "technical";
  if (pathname.startsWith("/daily-payments") || pathname.startsWith("/daily-expenses") || pathname.startsWith("/budget-dashboard") || pathname.startsWith("/project-dashboard")) return "finance";
  if (pathname.startsWith("/volume-reports")) return "reports";
  if (pathname.startsWith("/data-lab")) return "lab";
  if (pathname.startsWith("/documents")) return "documents";
  if (pathname.startsWith("/workspace") || pathname.startsWith("/memories")) return "workspace";
  if (pathname.startsWith("/admin") || pathname.startsWith("/user-management")) return "admin";
  if (pathname.startsWith("/profile")) return "settings";
  return "chat";
}

export const SECTION_TITLES: Record<SidebarSection, string> = {
  chat: "گفتگوها",
  commerce: "بازرگانی",
  technical: "دفتر فنی",
  finance: "مالی",
  reports: "گزارشات",
  lab: "آزمایشگاه داده",
  documents: "اسناد",
  workspace: "کارپوشه",
  admin: "مدیریت",
  settings: "تنظیمات",
};

const technicalOfficeVisible = (ctx: SidebarContext) =>
  ctx.user?.technical_office_access === true && ctx.technicalOfficeEnabled !== false;

const commerceVisible = (ctx: SidebarContext) =>
  Boolean(ctx.user?.capabilities?.some((key) => key.startsWith("commerce."))) && ctx.commerceEnabled === true;

/** Everything that can appear in a sub-sidebar (the chat section is special: it shows conversation history instead). */
const SUB_NAV_ITEMS: SubNavItem[] = [
  { href: "/commerce", label: "انبار", icon: "store", section: "commerce", visible: commerceVisible, isActive: (pathname) => pathname === "/commerce" },
  { href: "/commerce/purchases", label: "خریدها", icon: "document", section: "commerce", visible: commerceVisible },
  { href: "/commerce/production", label: "تولید", icon: "plus", section: "commerce", visible: commerceVisible },
  { href: "/commerce/sales", label: "فروش‌ها", icon: "chart", section: "commerce", visible: commerceVisible },
  { href: "/commerce/basics", label: "کالاها و طرف‌حساب‌ها", icon: "users", section: "commerce", visible: commerceVisible },

  { href: "/technical-office/contracts", label: "قراردادها", icon: "document", section: "technical", visible: technicalOfficeVisible },
  { href: "/technical-office/statements", label: "صورت‌وضعیت‌ها", icon: "document", section: "technical", visible: technicalOfficeVisible },
  { href: "/technical-office/incomes", label: "ثبت درآمد", icon: "chart", section: "technical", visible: technicalOfficeVisible },

  { href: "/budget-dashboard", label: "داشبورد بودجه", icon: "chart", section: "finance", visible: (ctx) => ctx.user?.accounting_access === true },
  { href: "/project-dashboard", label: "درآمد و هزینه پروژه‌ها", icon: "folder", section: "finance", visible: (ctx) => ctx.user?.accounting_access === true },
  { href: "/daily-payments", label: "پرداختی‌های روزانه", icon: "document", section: "finance", visible: (ctx) => ctx.user?.daily_payments_access === true && ctx.dailyPaymentsEnabled === true },
  { href: "/daily-expenses", label: "هزینه‌های روزانه", icon: "wallet", section: "finance", visible: (ctx) => ctx.user?.daily_payments_access === true && ctx.dailyExpensesEnabled === true },

  {
    href: "/volume-reports", label: "گزارش حجم عملیات", icon: "chart", section: "reports", visible: (ctx) => ctx.volumeEnabled === true,
    isActive: (pathname) => pathname.startsWith("/volume-reports") && !pathname.startsWith("/volume-reports/insights"),
  },
  { href: "/volume-reports/insights", label: "داشبورد پایش", icon: "chart", section: "reports", visible: (ctx) => ctx.volumeEnabled === true },

  { href: "/data-lab", label: "آزمایشگاه آنالیز داده", icon: "lab", section: "lab", visible: (ctx) => ctx.dataLabEnabled === true },

  { href: "/documents", label: "اسناد", icon: "document", section: "documents" },

  { href: "/memories", label: "حافظه پروژه", icon: "memory", section: "workspace", visible: (ctx) => ctx.managesProjects === true },
  { href: "/workspace", label: "فضای کاری", icon: "workspace", section: "workspace", visible: (ctx) => ctx.user?.workspace_access === true },

  { href: "/admin", label: "مدیریت", icon: "admin", section: "admin", visible: (ctx) => isAdmin(ctx.user) },
  { href: "/user-management", label: "مدیریت کاربران", icon: "users", section: "admin", visible: (ctx) => ctx.user?.user_management_access === true },
];

export function getSubNavItems(section: SidebarSection, ctx: SidebarContext): SubNavItem[] {
  return SUB_NAV_ITEMS.filter((item) => item.section === section && (item.visible?.(ctx) ?? true));
}

export function isSubNavItemActive(item: SubNavItem, pathname: string): boolean {
  return item.isActive ? item.isActive(pathname) : pathname.startsWith(item.href);
}

/**
 * A section opens a sub-sidebar only if it has something to choose between: the chat section (conversation
 * history) or at least two visible sub-pages. A section with a single page (e.g. اسناد) has nothing to list.
 */
export function hasSubSidebar(section: SidebarSection, ctx: SidebarContext): boolean {
  if (section === "chat") return true;
  return getSubNavItems(section, ctx).length >= 2;
}

/** One entry per section the user may enter; the first element of each group goes to the rail's top block. */
export function getRailItems(ctx: SidebarContext): RailItem[] {
  const { user } = ctx;
  return [
    { key: "chat", href: "/chat", label: "چت", icon: "chat" },
    ...(commerceVisible(ctx) ? [{ key: "commerce" as const, href: "/commerce", label: "بازرگانی", icon: "store" as const }] : []),
    ...(technicalOfficeVisible(ctx) ? [{ key: "technical" as const, href: "/technical-office/contracts", label: "دفتر فنی", icon: "folder" as const }] : []),
    ...((user?.daily_payments_access || user?.accounting_access)
      ? [{ key: "finance" as const, href: user?.daily_payments_access && ctx.dailyPaymentsEnabled === true ? "/daily-payments" : user?.daily_payments_access && ctx.dailyExpensesEnabled === true ? "/daily-expenses" : "/budget-dashboard", label: "مالی", icon: "wallet" as const }]
      : []),
    ...(ctx.volumeEnabled === true ? [{ key: "reports" as const, href: "/volume-reports", label: "گزارشات", icon: "chart" as const }] : []),
    ...(ctx.dataLabEnabled === true ? [{ key: "lab" as const, href: "/data-lab", label: "آزمایشگاه داده", icon: "lab" as const }] : []),
    { key: "documents", href: "/documents", label: "اسناد", icon: "document" },
    ...((user?.workspace_access || ctx.managesProjects === true)
      ? [{ key: "workspace" as const, href: user?.workspace_access ? "/workspace" : "/memories", label: "کارپوشه", icon: "workspace" as const }]
      : []),
    ...((isAdmin(user) || user?.user_management_access)
      ? [{ key: "admin" as const, href: isAdmin(user) ? "/admin" : "/user-management", label: "مدیریت", icon: "admin" as const }]
      : []),
  ];
}
