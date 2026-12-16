"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/shared/lib/utils";
import type { User } from "@/shared/types";

import { ChatHistoryPanel } from "./ChatHistoryPanel";
import { Icon } from "./icons";
import { isSubNavItemActive, SECTION_TITLES, type SidebarSection, type SubNavItem } from "./nav";

interface SubSidebarProps {
  section: SidebarSection;
  user: User | null;
  /** Visible sub-pages of the section (empty for the chat section, which shows conversation history). */
  items: SubNavItem[];
  onClose: () => void;
}

/**
 * The sub-sidebar: the panel next to the icon rail. For chat it is the conversation history; for every other
 * section it lists that section's pages. AppSidebar only renders it when `hasSubSidebar(...)` says so.
 */
export function SubSidebar({ section, user, items, onClose }: SubSidebarProps) {
  const pathname = usePathname();

  return (
    <div className="orbit-sidebar-panel" data-section={section}>
      {section === "chat" ? (
        <ChatHistoryPanel user={user} onClose={onClose} />
      ) : (
        <nav aria-label={SECTION_TITLES[section]} className="space-y-1">
          <p className="px-3 pb-2 text-xs font-medium text-slate-400">{SECTION_TITLES[section]}</p>
          {items.map((item) => {
            const isActive = isSubNavItemActive(item, pathname);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={onClose}
                aria-current={isActive ? "page" : undefined}
                className={cn(
                  "flex h-11 items-center gap-3 rounded-xl px-3 text-sm text-slate-300 transition hover:bg-white/[0.06] hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300",
                  isActive && "bg-white/[0.09] font-medium text-white"
                )}
              >
                <Icon name={item.icon} />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
      )}
    </div>
  );
}
