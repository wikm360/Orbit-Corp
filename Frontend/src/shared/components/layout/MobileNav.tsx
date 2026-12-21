"use client";

import { ChevronLeft, ChevronRight, Menu, Plus, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { BrandLogo } from "@/features/branding/BrandLogo";
import { useBranding } from "@/features/branding/BrandingProvider";
import { cn } from "@/shared/lib/utils";
import type { User } from "@/shared/types";

import { ChatHistoryPanel } from "./sidebar/ChatHistoryPanel";
import { Icon } from "./sidebar/icons";
import { getSubNavItems, hasSubSidebar, isSubNavItemActive, SECTION_TITLES, sectionForPath, type SidebarSection } from "./sidebar/nav";
import { useSidebarContext } from "./sidebar/useSidebarContext";
import { ThemeToggle } from "./ThemeToggle";

/** `null` = the top level (all sections); otherwise the section whose sub-pages are shown. */
type DrawerView = { section: SidebarSection | null; direction: "none" | "forward" | "back" };

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])';

/**
 * Navigation for screens narrower than 1024px: a fixed top bar (menu button, current section, new chat) and a
 * drawer opened by the menu button. The drawer has two levels — the sections, then (for sections that have
 * sub-pages) that section's pages with a back button. It uses the same model as the desktop rail
 * (`sidebar/nav.ts`), so access rules live in one place. Desktop keeps `AppSidebar`.
 */
export function MobileNav({ user }: { user: User | null }) {
  const pathname = usePathname();
  const router = useRouter();
  const branding = useBranding();
  const { context, railItems } = useSidebarContext(user);
  const activeSection = sectionForPath(pathname);

  const [open, setOpen] = useState(false);
  const [view, setView] = useState<DrawerView>({ section: null, direction: "none" });
  const panelRef = useRef<HTMLDivElement>(null);

  const title = railItems.find((item) => item.key === activeSection)?.label ?? SECTION_TITLES[activeSection];
  const userLabel = user?.full_name?.trim() || user?.email || "حساب کاربری";
  const avatarLetter = userLabel.slice(0, 1).toLocaleUpperCase("fa-IR");

  const close = useCallback(() => setOpen(false), []);

  function openDrawer() {
    // Open straight into the section you are in when it has sub-pages (e.g. the chat history).
    setView({ section: hasSubSidebar(activeSection, context) ? activeSection : null, direction: "none" });
    setOpen(true);
  }

  function startNewConversation() {
    router.push(`/chat?new=${Date.now()}`);
    close();
  }

  // Hand focus back to whatever opened the drawer (the menu button) when it closes. Declared before the effect that
  // moves focus into the drawer so it captures the opener first.
  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    return () => previous?.focus();
  }, [open]);

  // Move focus into the drawer on open and on every level change.
  useEffect(() => {
    if (!open) return;
    panelRef.current?.querySelector<HTMLElement>("[data-autofocus]")?.focus();
  }, [open, view.section]);

  function onKeyDown(event: React.KeyboardEvent) {
    if (event.key === "Escape") {
      event.stopPropagation();
      close();
      return;
    }
    if (event.key !== "Tab") return;
    const focusable = Array.from(panelRef.current?.querySelectorAll<HTMLElement>(FOCUSABLE) ?? []);
    if (focusable.length === 0) return;
    const first = focusable[0]!;
    const last = focusable[focusable.length - 1]!;
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }

  const levelSection = view.section;

  return (
    <>
      <header className="mobile-topbar">
        <button type="button" className="mobile-topbar__btn" aria-label="باز کردن منو" aria-haspopup="dialog" aria-expanded={open} onClick={openDrawer}>
          <Menu className="h-5 w-5" aria-hidden="true" />
        </button>
        <p className="mobile-topbar__title">{title}</p>
        {activeSection === "chat" ? (
          <button type="button" className="mobile-topbar__btn" aria-label="آغاز گفتگوی تازه" onClick={startNewConversation}>
            <Plus className="h-5 w-5" aria-hidden="true" />
          </button>
        ) : (
          <span className="mobile-topbar__btn mobile-topbar__btn--placeholder" aria-hidden="true" />
        )}
      </header>

      {open && (
        <div className="mobile-nav" role="dialog" aria-modal="true" aria-label="منوی ناوبری" onKeyDown={onKeyDown}>
          <button type="button" className="mobile-nav__backdrop" aria-label="بستن منو" tabIndex={-1} onClick={close} />
          <div ref={panelRef} className="mobile-nav__panel">
            <div className="mobile-nav__head">
              {levelSection === null ? (
                <Link href="/chat" onClick={close} className="mobile-nav__brand" aria-label={branding.app_title}>
                  <BrandLogo className="h-8 w-8" />
                  <span>{branding.short_name}</span>
                </Link>
              ) : (
                <button type="button" data-autofocus className="mobile-nav__back" onClick={() => setView({ section: null, direction: "back" })}>
                  <ChevronRight className="h-5 w-5" aria-hidden="true" />
                  <span>{SECTION_TITLES[levelSection]}</span>
                </button>
              )}
              <button type="button" data-autofocus={levelSection === null ? "" : undefined} className="mobile-topbar__btn" aria-label="بستن منو" onClick={close}>
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>

            <div key={levelSection ?? "root"} className="mobile-nav__view" data-direction={view.direction}>
              {levelSection === null && (
                <>
                  <nav aria-label="بخش‌های اصلی سامانه" className="mobile-nav__list">
                    {railItems.map((item) => {
                      const isActive = activeSection === item.key;
                      if (hasSubSidebar(item.key, context)) {
                        return (
                          <button key={item.key} type="button" className="mobile-nav__row" aria-current={isActive ? "true" : undefined} onClick={() => setView({ section: item.key, direction: "forward" })}>
                            <Icon name={item.icon} />
                            <span className="mobile-nav__row-label">{item.label}</span>
                            <ChevronLeft className="mobile-nav__chevron h-4 w-4" aria-hidden="true" />
                          </button>
                        );
                      }
                      return (
                        <Link key={item.key} href={item.href} onClick={close} className="mobile-nav__row" aria-current={isActive ? "page" : undefined}>
                          <Icon name={item.icon} />
                          <span className="mobile-nav__row-label">{item.label}</span>
                        </Link>
                      );
                    })}
                  </nav>
                  <div className="mobile-nav__footer">
                    <ThemeToggle variant="row" />
                    <Link href="/profile" onClick={close} className="mobile-nav__row" aria-current={pathname.startsWith("/profile") ? "page" : undefined}>
                      <span className="mobile-nav__avatar" aria-hidden="true">{avatarLetter}</span>
                      <span className="mobile-nav__row-label">{userLabel}</span>
                    </Link>
                  </div>
                </>
              )}

              {levelSection === "chat" && (
                <div className="mobile-nav__body">
                  <ChatHistoryPanel user={user} onClose={close} loadEverywhere />
                </div>
              )}

              {levelSection !== null && levelSection !== "chat" && (
                <nav aria-label={SECTION_TITLES[levelSection]} className="mobile-nav__list">
                  {getSubNavItems(levelSection, context).map((item) => {
                    const isActive = isSubNavItemActive(item, pathname);
                    return (
                      <Link key={item.href} href={item.href} onClick={close} className={cn("mobile-nav__row")} aria-current={isActive ? "page" : undefined}>
                        <Icon name={item.icon} />
                        <span className="mobile-nav__row-label">{item.label}</span>
                      </Link>
                    );
                  })}
                </nav>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
