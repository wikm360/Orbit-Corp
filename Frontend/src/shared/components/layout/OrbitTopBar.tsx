"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Search, Menu, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { BrandLogo } from "@/features/branding/BrandLogo";
import { useBranding } from "@/features/branding/BrandingProvider";
import { useAuthStore } from "@/features/auth/hooks/useAuthStore";
import { useDailyExpensesEnabled } from "@/features/daily-expenses/hooks/useDailyExpensesEnabled";
import { useVolumeEnabled } from "@/features/volume-reports/hooks/useVolumeEnabled";
import { useTechnicalOfficeEnabled } from "@/features/technical-office/hooks/useTechnicalOfficeEnabled";
import { UserSwitcherHeader } from "@/shared/components/layout/UserSwitcherHeader";
import type { User } from "@/shared/types";

const SEARCH_ITEMS = [
  { href: "/chat", label: "دستیار هوشمند", access: () => true },
  { href: "/documents", label: "اسناد و فایل‌ها", access: () => true },
  { href: "/memories", label: "حافظهٔ پروژه", access: () => true },
  { href: "/workspace", label: "فضای کاری", access: (user: User | null) => user?.workspace_access === true },
  { href: "/profile", label: "نمایه و مصرف", access: () => true },
];

export function OrbitTopBar({ onOpenSidebar }: { onOpenSidebar: () => void }) {
  const pathname = usePathname();
  const branding = useBranding();
  const user = useAuthStore((state) => state.user);
  const volumeEnabled = useVolumeEnabled();
  const technicalOfficeEnabled = useTechnicalOfficeEnabled();
  const dailyExpensesEnabled = useDailyExpensesEnabled();
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const searchRef = useRef<HTMLInputElement>(null);

  const items = useMemo(() => {
    const list = SEARCH_ITEMS.filter((item) => item.access(user));
    if (user?.accounting_access) list.push({ href: "/budget-dashboard", label: "داشبورد بودجه", access: () => true }, { href: "/project-dashboard", label: "درآمد و هزینه پروژه‌ها", access: () => true });
    if (user?.daily_payments_access) list.push({ href: "/daily-payments", label: "پرداختی‌های روزانه", access: () => true });
    if (user?.daily_payments_access && dailyExpensesEnabled === true) list.push({ href: "/daily-expenses", label: "هزینه‌های روزانه", access: () => true });
    if (user?.technical_office_access && technicalOfficeEnabled === true) list.push({ href: "/technical-office/contracts", label: "دفتر فنی", access: () => true });
    if (volumeEnabled === true) list.push({ href: "/volume-reports", label: "گزارش حجم عملیات", access: () => true });
    if (user?.role === "admin" || user?.role === "super_admin") list.push({ href: "/admin", label: "مدیریت سازمان", access: () => true });
    if (user?.user_management_access) list.push({ href: "/user-management", label: "مدیریت کاربران", access: () => true });
    const normalized = query.trim().toLocaleLowerCase("fa-IR");
    return list.filter((item) => !normalized || item.label.toLocaleLowerCase("fa-IR").includes(normalized));
  }, [dailyExpensesEnabled, query, technicalOfficeEnabled, user, volumeEnabled]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (event.key === "/" && !event.metaKey && !event.ctrlKey && target?.tagName !== "INPUT" && target?.tagName !== "TEXTAREA") {
        event.preventDefault();
        searchRef.current?.focus();
      }
      if (event.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  return (
    <header className="orbit-topbar">
      <div className="orbit-topbar__leading">
        <button type="button" onClick={onOpenSidebar} className="orbit-topbar__menu md:hidden" aria-label="باز کردن ناوبری"><Menu className="h-5 w-5" /></button>
        <Link href="/chat" className="orbit-topbar__brand" aria-label={branding.app_title}>
          <BrandLogo className="h-9 w-9" rounded="rounded-full" />
          <span>{branding.short_name}</span>
        </Link>
        <div className={`orbit-global-search${open ? " is-open" : ""}`}>
          <Search className="h-[17px] w-[17px] shrink-0" aria-hidden="true" />
          <input
            ref={searchRef}
            role="combobox"
            aria-label="جست‌وجوی بخش‌ها"
            aria-autocomplete="list"
            aria-expanded={open}
            aria-haspopup="listbox"
            aria-controls="orbit-global-search-results"
            placeholder="جست‌وجو در بخش‌ها…"
            value={query}
            onFocus={() => setOpen(true)}
            onChange={(event) => { setQuery(event.target.value); setOpen(true); }}
          />
          {query ? <button type="button" className="orbit-global-search__clear" aria-label="پاک کردن جست‌وجو" onClick={() => { setQuery(""); searchRef.current?.focus(); }}><X size={14} /></button> : <kbd aria-hidden="true">/</kbd>}
          {open && <div id="orbit-global-search-results" className="orbit-global-search__results" role="listbox" aria-label="بخش‌های سامانه">
            {items.length ? items.slice(0, 7).map((item) => <Link key={item.href} role="option" aria-selected={pathname === item.href} href={item.href} onClick={() => { setOpen(false); setQuery(""); }}>{item.label}</Link>) : <p>بخشی پیدا نشد.</p>}
          </div>}
        </div>
      </div>
      <div className="orbit-topbar__account"><UserSwitcherHeader /></div>
    </header>
  );
}
