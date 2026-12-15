"use client";

import { Menu } from "lucide-react";
import { usePathname } from "next/navigation";
import { useBranding } from "@/features/branding/BrandingProvider";
import { UserSwitcherHeader } from "@/shared/components/layout/UserSwitcherHeader";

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
  const branding = useBranding();
  const title = TITLES.find(([route]) => pathname.startsWith(route))?.[1] ?? branding.short_name;

  return (
    <header className="orbit-topbar">
      <div className="flex min-w-0 items-center gap-3">
        <button type="button" onClick={onOpenSidebar} className="orbit-topbar__menu md:hidden" aria-label="باز کردن ناوبری"><Menu className="h-5 w-5" /></button>
        <h1 className="orbit-topbar__title">{title}</h1>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <UserSwitcherHeader />
      </div>
    </header>
  );
}
