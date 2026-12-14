"use client";

import Link from "next/link";
import { Menu, Plus } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useBranding } from "@/features/branding/BrandingProvider";
import { UserSwitcherHeader } from "@/shared/components/layout/UserSwitcherHeader";
import { useAuthStore } from "@/features/auth/hooks/useAuthStore";

const TITLES: Array<[string, string]> = [
  ["/technical-office/contracts", "قراردادها"], ["/technical-office/statements", "صورت‌وضعیت‌ها"],
  ["/technical-office/incomes", "ثبت درآمد"], ["/technical-office", "دفتر فنی"],
  ["/daily-payments", "پرداختی‌های روزانه"], ["/budget-dashboard", "داشبورد بودجه"],
  ["/volume-reports/insights", "آزمایشگاه تحلیل داده"], ["/volume-reports", "گزارش حجم عملیات"],
  ["/documents", "اسناد"], ["/memories", "حافظهٔ پروژه"], ["/workspace", "فضای کاری"],
  ["/user-management", "مدیریت کاربران"], ["/admin", "مدیریت سازمان"],
  ["/profile", "نمایه و مصرف"], ["/chat", "دستیار هوشمند"],
];

export function OrbitTopBar({ onOpenSidebar }: { onOpenSidebar: () => void }) {
  const pathname = usePathname();
  const router = useRouter();
  const branding = useBranding();
  const user = useAuthStore((state) => state.user);
  const title = TITLES.find(([route]) => pathname.startsWith(route))?.[1] ?? branding.short_name;
  const avatar = (user?.full_name || user?.email || "کاربر").slice(0, 1).toLocaleUpperCase("fa-IR");

  return (
    <header className="orbit-topbar">
      <div className="flex min-w-0 items-center gap-3">
        <button type="button" onClick={onOpenSidebar} className="orbit-topbar__menu md:hidden" aria-label="باز کردن ناوبری"><Menu className="h-5 w-5" /></button>
        <div className="min-w-0"><p className="orbit-topbar__crumb">{branding.name}</p><h1 className="orbit-topbar__title">{title}</h1></div>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <UserSwitcherHeader />
        <Link href="/profile" className="orbit-topbar__profile" aria-label="پروفایل و مصرف">{avatar}</Link>
        <button type="button" onClick={() => router.push("/chat?new=" + Date.now())} className="orbit-topbar__new-chat" aria-label="گفتگوی جدید"><Plus className="h-4 w-4" /><span>گفتگوی جدید</span></button>
      </div>
    </header>
  );
}
