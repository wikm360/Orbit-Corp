"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useAuthStore } from "@/features/auth/hooks/useAuthStore";
import { AppSidebar } from "@/shared/components/layout/AppSidebar";
import { AUTH_REFRESHED_EVENT, AUTH_UNAUTHORIZED_EVENT } from "@/shared/lib/apiClient";
import { TokenResponse } from "@/features/auth/types";

export default function MainLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const { token, user, logout, hasHydrated } = useAuthStore();
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);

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
    const openSidebar = () => setIsSidebarOpen(true);
    window.addEventListener("orbit:open-sidebar", openSidebar);
    return () => window.removeEventListener("orbit:open-sidebar", openSidebar);
  }, []);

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
      <div className="orbit-loading-screen">
        <span className="orbit-loading-screen__spinner" aria-hidden="true" />
        <span>در حال آماده‌سازی...</span>
      </div>
    );
  }

  return (
    <div className="app-shell orbit-main-shell flex h-dvh min-h-0 overflow-hidden">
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
        onClose={() => setIsSidebarOpen(false)}
      />

      <div className="app-shell-content orbit-canvas relative z-[1] flex min-w-0 flex-1 flex-col">
        <div className="app-shell-scroll orbit-canvas-scroll min-h-0 flex-1 overflow-y-auto">{children}</div>
      </div>
    </div>
  );
}
