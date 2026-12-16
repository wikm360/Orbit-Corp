"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo } from "react";

import { authApi } from "@/features/auth/api/authApi";
import { useAuthStore } from "@/features/auth/hooks/useAuthStore";
import { BrandLogo } from "@/features/branding/BrandLogo";
import { useBranding } from "@/features/branding/BrandingProvider";
import { useDailyPaymentsEnabled } from "@/features/daily-payments/hooks/useDailyPaymentsEnabled";
import { useTechnicalOfficeEnabled } from "@/features/technical-office/hooks/useTechnicalOfficeEnabled";
import { useVolumeEnabled } from "@/features/volume-reports/hooks/useVolumeEnabled";
import { cn } from "@/shared/lib/utils";
import type { User } from "@/shared/types";

import { Icon } from "./sidebar/icons";
import { getRailItems, getSubNavItems, hasSubSidebar, sectionForPath, type SidebarContext } from "./sidebar/nav";
import { SubSidebar } from "./sidebar/SubSidebar";
import { ThemeToggle } from "./ThemeToggle";

interface AppSidebarProps {
  user: User | null;
  isOpen: boolean;
  onClose: () => void;
  className?: string;
}

/**
 * The main sidebar: the icon rail with one entry per section (+ theme toggle and profile). Next to it sits the
 * sub-sidebar (`sidebar/SubSidebar`), rendered only for sections that have something to list. The navigation
 * model — sections, sub-pages, access rules — lives in `sidebar/nav.ts`.
 */
export function AppSidebar({ user, isOpen, onClose, className }: AppSidebarProps) {
  const pathname = usePathname();
  const router = useRouter();
  const branding = useBranding();
  const setUser = useAuthStore((state) => state.setUser);
  const userId = user?.id;
  const volumeEnabled = useVolumeEnabled();
  const technicalOfficeEnabled = useTechnicalOfficeEnabled();
  const dailyPaymentsEnabled = useDailyPaymentsEnabled();

  // The cached profile is persisted, so permissions a super admin granted/revoked would only show after a re-login.
  useEffect(() => {
    if (!userId) return;
    authApi.me().then(setUser).catch(() => {});
  }, [userId, setUser]);

  const activeSection = sectionForPath(pathname);
  const context = useMemo<SidebarContext>(
    () => ({ user, volumeEnabled, technicalOfficeEnabled, dailyPaymentsEnabled }),
    [user, volumeEnabled, technicalOfficeEnabled, dailyPaymentsEnabled]
  );
  const railItems = getRailItems(context);
  const primaryRailItems = railItems.filter((item) => item.key !== "admin");
  const secondaryRailItems = railItems.filter((item) => item.key === "admin");
  const showSubSidebar = hasSubSidebar(activeSection, context);

  const userLabel = user?.full_name?.trim() || user?.email || "حساب کاربری";
  const avatarLetter = userLabel.slice(0, 1).toLocaleUpperCase("fa-IR");

  function startNewConversation() {
    router.push(`/chat?new=${Date.now()}`);
    onClose();
  }

  /** Clicking the entry of the section you are already in re-opens its sub-sidebar (mobile) instead of navigating. */
  function railItemClick(event: React.MouseEvent, key: string) {
    const alreadyInSection = (key === "chat" && pathname === "/chat") || (key === "technical" && pathname.startsWith("/technical-office"));
    if (alreadyInSection) {
      event.preventDefault();
      window.dispatchEvent(new Event("orbit:open-sidebar"));
      return;
    }
    onClose();
  }

  return (
    <aside
      aria-label="نوار کناری اصلی"
      data-sub-sidebar={showSubSidebar}
      className={cn(
        "orbit-sidebar fixed inset-y-0 right-0 z-50 flex w-[360px] flex-row transition-transform duration-200 ease-out md:relative md:z-20 md:translate-x-0",
        className,
        isOpen ? "translate-x-0 shadow-2xl" : "translate-x-full"
      )}
    >
      <div className="orbit-icon-rail-stack">
        <nav className="orbit-icon-rail" aria-label="بخش‌های اصلی سامانه">
          <Link href="/chat" aria-label={branding.app_title} onClick={onClose} className="orbit-icon-rail__brand"><BrandLogo className="h-9 w-9" /></Link>
          <button type="button" onClick={startNewConversation} className="orbit-rail-new-chat" aria-label="آغاز گفتگوی تازه" title="آغاز گفتگوی تازه"><Icon name="plus" className="h-4 w-4" /></button>
          {primaryRailItems.map((item) => {
            const isActive = activeSection === item.key;
            return (
              <Link key={item.key} href={item.href} onClick={(event) => railItemClick(event, item.key)} aria-label={item.label} aria-current={isActive ? "page" : undefined} title={item.label} className={cn("orbit-icon-rail__item", isActive && "orbit-icon-rail__item--active")}>
                <Icon name={item.icon} className="h-[19px] w-[19px]" /><span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
        <nav className="orbit-icon-rail orbit-icon-rail--secondary" aria-label="تنظیمات و مدیریت">
          {secondaryRailItems.map((item) => {
            const isActive = activeSection === item.key;
            return (
              <Link key={item.key} href={item.href} onClick={onClose} aria-label={item.label} aria-current={isActive ? "page" : undefined} title={item.label} className={cn("orbit-icon-rail__item", isActive && "orbit-icon-rail__item--active")}>
                <Icon name={item.icon} className="h-[19px] w-[19px]" /><span>{item.label}</span>
              </Link>
            );
          })}
          <ThemeToggle />
          <Link href="/profile" onClick={onClose} aria-label="پروفایل" title="پروفایل" className={cn("orbit-icon-rail__profile", pathname.startsWith("/profile") && "orbit-icon-rail__profile--active")}><span>{avatarLetter}</span></Link>
        </nav>
      </div>
      {showSubSidebar && (
        <SubSidebar section={activeSection} user={user} items={getSubNavItems(activeSection, context)} onClose={onClose} />
      )}
    </aside>
  );
}
