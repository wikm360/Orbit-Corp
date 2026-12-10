"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { toFa } from "@/features/volume-reports/lib/jalali";
import { SUITE_BASE_HREF, SUITE_MODULES } from "../lib/modules";

export function SuiteShell({ children }: { children: ReactNode }) {
  const pathname = usePathname() || SUITE_BASE_HREF;
  const isOverview = pathname === SUITE_BASE_HREF;

  return (
    <div className="mx-auto max-w-7xl space-y-5 p-4 md:p-6" dir="rtl">
      <header className="rounded-2xl border border-slate-200/80 bg-gradient-to-l from-[#163b48] to-[#252850] p-4 text-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-[11px] font-medium text-teal-200">Orbit Analytics Suite · میز کار آنالیز داده</p>
            <h1 className="mt-0.5 text-lg font-bold">آزمایشگاه آنالیز داده‌ی هلدینگ</h1>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <Link
              href="/volume-reports"
              className="rounded-lg border border-white/20 bg-white/10 px-3 py-1.5 text-white transition hover:bg-white/20"
            >
              گزارش‌های حجم عملیات
            </Link>
            <Link
              href="/volume-reports/analytics"
              className="rounded-lg border border-white/20 bg-white/10 px-3 py-1.5 text-white transition hover:bg-white/20"
            >
              نمای سبد پروژه‌ها
            </Link>
          </div>
        </div>

        <nav aria-label="ماژول‌های سوئیت آنالیز داده" className="mt-4 flex flex-wrap gap-1.5">
          <Link
            href={SUITE_BASE_HREF}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-medium transition ${
              isOverview
                ? "bg-white text-[#163b48] shadow-sm"
                : "bg-white/10 text-white/90 hover:bg-white/20"
            }`}
          >
            نمای کلی
          </Link>
          {SUITE_MODULES.map((mod) => {
            const active = pathname.startsWith(mod.href);
            return (
              <Link
                key={mod.key}
                href={mod.href}
                className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-medium transition ${
                  active
                    ? "bg-white text-[#163b48] shadow-sm"
                    : "bg-white/10 text-white/85 hover:bg-white/20"
                }`}
              >
                <span>{mod.shortTitle}</span>
                {mod.status === "planned" && (
                  <span
                    className={`rounded-md px-1.5 py-0.5 text-[10px] ${
                      active ? "bg-slate-100 text-slate-600" : "bg-black/20 text-teal-100"
                    }`}
                  >
                    فاز {toFa(mod.phase)}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>
      </header>

      <div>{children}</div>
    </div>
  );
}
