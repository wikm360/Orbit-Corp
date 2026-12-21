"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useRef, useState } from "react";

import { BrandLogo } from "@/features/branding/BrandLogo";
import { useBranding } from "@/features/branding/BrandingProvider";
import { cn } from "@/shared/lib/utils";
import type { User } from "@/shared/types";

import { Icon } from "./sidebar/icons";
import { getSubNavItems, hasSubSidebar, sectionForPath } from "./sidebar/nav";
import { SubSidebar } from "./sidebar/SubSidebar";
import { useSidebarContext } from "./sidebar/useSidebarContext";
import { ThemeToggle } from "./ThemeToggle";

interface AppSidebarProps {
  user: User | null;
  className?: string;
}

/** پهنای ناحیه‌ای که موس پنل بازِ ریل را نگه می‌دارد (تا حدود پهنای عنوان‌ها) — از این به چپ، «بیرون» حساب می‌شود
 *  و پنل بسته می‌شود؛ لازم نیست موس از کل پهنای بازشده فاصله بگیرد. */
const RAIL_KEEP_OPEN_WIDTH = 150;
/** پهنای ریل جمع‌شده؛ ورود دوبارهٔ موس فقط از همین ناحیه پنل را باز می‌کند (نه از روی پنلِ در حال جمع‌شدن). */
const RAIL_COLLAPSED_WIDTH = 50;
/** Desktop navigation never needs to "close" — the sub-sidebar is permanent. */
const closeNoop = () => {};

/**
 * The main sidebar: the icon rail with one entry per section (+ theme toggle and profile). Next to it sits the
 * sub-sidebar (`sidebar/SubSidebar`), rendered only for sections that have something to list. On desktop the
 * rail expands on hover/focus (see the flyout styles in `core/styles/hostpay.css`) to reveal each entry's
 * label and the brand name beside the logo. The navigation model — sections, sub-pages, access rules — lives
 * in `sidebar/nav.ts`. Desktop only (≥1024px, see `DESKTOP_NAV_QUERY`); smaller screens use `MobileNav`.
 */
export function AppSidebar({ user, className }: AppSidebarProps) {
  const pathname = usePathname();
  const branding = useBranding();
  const [hoverOpen, setHoverOpen] = useState(false);
  const railStackRef = useRef<HTMLDivElement>(null);
  const { context, railItems } = useSidebarContext(user);

  const activeSection = sectionForPath(pathname);
  const primaryRailItems = railItems.filter((item) => item.key !== "admin");
  const secondaryRailItems = railItems.filter((item) => item.key === "admin");
  const showSubSidebar = hasSubSidebar(activeSection, context);

  const userLabel = user?.full_name?.trim() || user?.email || "حساب کاربری";
  const avatarLetter = userLabel.slice(0, 1).toLocaleUpperCase("fa-IR");

  /** فاصلهٔ موس از لبهٔ راست ریل (سمتی که پنل به آن باز می‌شود؛ RTL). */
  function distanceFromRailEdge(clientX: number) {
    const rect = railStackRef.current?.getBoundingClientRect();
    return rect ? rect.right - clientX : Number.POSITIVE_INFINITY;
  }

  return (
    <aside
      aria-label="نوار کناری اصلی"
      data-sub-sidebar={showSubSidebar}
      className={cn("orbit-sidebar relative z-20 flex flex-row", className)}
    >
      <div
        ref={railStackRef}
        className={cn("orbit-icon-rail-stack", hoverOpen && "orbit-icon-rail-stack--open")}
        onMouseEnter={(event) => setHoverOpen(distanceFromRailEdge(event.clientX) <= RAIL_COLLAPSED_WIDTH)}
        onMouseMove={(event) => {
          // موس از پهنای عنوان‌ها به چپ‌تر رفت = بیرون؛ پنل بسته می‌شود حتی اگر هنوز روی box پنل باشد.
          if (hoverOpen && distanceFromRailEdge(event.clientX) > RAIL_KEEP_OPEN_WIDTH) setHoverOpen(false);
        }}
        onMouseLeave={() => setHoverOpen(false)}
      >
        <nav className="orbit-icon-rail" aria-label="بخش‌های اصلی سامانه">
          <Link href="/chat" aria-label={branding.app_title} className="orbit-icon-rail__brand">
            <BrandLogo className="h-9 w-9" />
            <span className="orbit-icon-rail__brand-name">{branding.short_name}</span>
          </Link>
          {primaryRailItems.map((item) => {
            const isActive = activeSection === item.key;
            return (
              <Link key={item.key} href={item.href} aria-label={item.label} aria-current={isActive ? "page" : undefined} className={cn("orbit-icon-rail__item", isActive && "orbit-icon-rail__item--active")}>
                <Icon name={item.icon} className="h-[19px] w-[19px]" /><span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
        <nav className="orbit-icon-rail orbit-icon-rail--secondary" aria-label="تنظیمات و مدیریت">
          {secondaryRailItems.map((item) => {
            const isActive = activeSection === item.key;
            return (
              <Link key={item.key} href={item.href} aria-label={item.label} aria-current={isActive ? "page" : undefined} className={cn("orbit-icon-rail__item", isActive && "orbit-icon-rail__item--active")}>
                <Icon name={item.icon} className="h-[19px] w-[19px]" /><span>{item.label}</span>
              </Link>
            );
          })}
          <ThemeToggle />
          <Link href="/profile" aria-label={userLabel} className={cn("orbit-icon-rail__profile", pathname.startsWith("/profile") && "orbit-icon-rail__profile--active")}>
            <span className="orbit-icon-rail__avatar">{avatarLetter}</span>
            <span className="orbit-icon-rail__profile-name">{userLabel}</span>
          </Link>
        </nav>
      </div>
      {showSubSidebar && (
        <SubSidebar section={activeSection} user={user} items={getSubNavItems(activeSection, context)} onClose={closeNoop} />
      )}
    </aside>
  );
}
