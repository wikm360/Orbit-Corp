"use client";

import { BrandLogo } from "@/features/branding/BrandLogo";
import { useBranding } from "@/features/branding/BrandingProvider";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useAuthStore } from "@/features/auth/hooks/useAuthStore";
import { AppSidebar } from "@/shared/components/layout/AppSidebar";
import { UserSwitcherHeader } from "@/shared/components/layout/UserSwitcherHeader";
import { AUTH_REFRESHED_EVENT, AUTH_UNAUTHORIZED_EVENT } from "@/shared/lib/apiClient";
import { TokenResponse } from "@/features/auth/types";

export default function MainLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const branding = useBranding();
  const pathname = usePathname();
  const { token, user, logout, hasHydrated } = useAuthStore();
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);

  useEffect(() => {
    if (hasHydrated && !token) router.replace("/login");
  }, [hasHydrated, token, router]);

  useEffect(() => {
    const handleUnauthorized = () => logout();
    const handleRefreshed = (event: Event) => {
      const session = (event as CustomEvent<TokenResponse>).detail;
      useAuthStore.getState().setSession(session.access_token, session.refresh_token, session.user);
    };
    window.addEventListener(AUTH_UNAUTHORIZED_EVENT, handleUnauthorized);
    window.addEventListener(AUTH_REFRESHED_EVENT, handleRefreshed);
    return () => {
      window.removeEventListener(AUTH_UNAUTHORIZED_EVENT, handleUnauthorized);
      window.removeEventListener(AUTH_REFRESHED_EVENT, handleRefreshed);
    };
  }, [logout]);

  useEffect(() => {
    if (hasHydrated && token && pathname.startsWith("/admin") && user?.role !== "admin" && user?.role !== "super_admin") {
      router.replace("/chat");
    }
  }, [hasHydrated, pathname, router, token, user?.role]);

  // The technical-office module is only reachable with the delegated flag; direct URL entry lands on /chat.
  useEffect(() => {
    if (hasHydrated && token && pathname.startsWith("/technical-office") && user?.technical_office_access !== true) {
      router.replace("/chat");
    }
  }, [hasHydrated, pathname, router, token, user?.technical_office_access]);

  // Daily payments likewise: its own delegated flag, independent of accounting access.
  useEffect(() => {
    if (hasHydrated && token && pathname.startsWith("/daily-payments") && user?.daily_payments_access !== true) {
      router.replace("/chat");
    }
  }, [hasHydrated, pathname, router, token, user?.daily_payments_access]);

  if (
    !hasHydrated ||
    !token ||
    (pathname.startsWith("/admin") && user?.role !== "admin" && user?.role !== "super_admin") ||
    (pathname.startsWith("/technical-office") && user?.technical_office_access !== true) ||
    (pathname.startsWith("/daily-payments") && user?.daily_payments_access !== true)
  ) {
    return (
      <div className="grid min-h-screen place-items-center bg-white text-sm text-gray-500">
        در حال آماده‌سازی...
      </div>
    );
  }

  function toggleSidebar() {
    setIsSidebarCollapsed((current) => !current);
  }

  return (
    <div className="app-shell flex h-dvh min-h-0 overflow-hidden bg-[#f6f8fa]">
      {isSidebarOpen && (
        <button
          type="button"
          aria-label="بستن نوار کناری"
          className="fixed inset-0 z-40 bg-black/30 backdrop-blur-[1px] md:hidden"
          onClick={() => setIsSidebarOpen(false)}
        />
      )}

      <AppSidebar
        user={user}
        isOpen={isSidebarOpen}
        isCollapsed={isSidebarCollapsed}
        onClose={() => setIsSidebarOpen(false)}
        onToggleCollapse={toggleSidebar}
        onLogout={logout}
      />

      <div className="app-shell-content flex min-w-0 flex-1 flex-col bg-[#f6f8fa]">
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-black/[0.06] px-3 md:hidden">
          <button
            type="button"
            onClick={() => setIsSidebarOpen(true)}
            className="rounded-xl p-2 text-gray-700 transition hover:bg-gray-100"
            aria-label="باز کردن نوار کناری"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5">
              <path strokeLinecap="round" d="M4 7h16M4 12h16M4 17h16" />
            </svg>
          </button>
          <div className="flex items-center gap-2">
            <BrandLogo className="h-7 w-7" rounded="rounded-lg" />
            <span className="text-sm font-semibold text-gray-900">{branding.short_name}</span>
          </div>
          <button
            type="button"
            onClick={() => router.push(`/chat?new=${Date.now()}`)}
            className="rounded-xl p-2 text-gray-700 transition hover:bg-gray-100"
            aria-label="گفتگوی جدید"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5">
              <path strokeLinecap="round" d="M12 5v14M5 12h14" />
            </svg>
          </button>
        </header>
        <UserSwitcherHeader />
        <div className="app-shell-scroll min-h-0 flex-1 overflow-y-auto">{children}</div>
      </div>
    </div>
  );
}
