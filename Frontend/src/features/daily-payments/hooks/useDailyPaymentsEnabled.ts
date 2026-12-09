"use client";

import { useEffect, useState } from "react";

import { useAuthStore } from "@/features/auth/hooks/useAuthStore";

import { probeDailyPayments } from "../api/dailyPaymentsApi";

const cache = new Map<string, Promise<boolean>>();

/** الگوی `useTechnicalOfficeEnabled`: نتیجه probe در طول نشست کش می‌شود (فلگ DAILY_PAYMENTS_ENABLED سرور). */
export function useDailyPaymentsEnabled(): boolean | null {
  const token = useAuthStore((s) => s.token);
  const [enabled, setEnabled] = useState<boolean | null>(null);
  useEffect(() => {
    if (!token) return;
    let live = true;
    if (!cache.has(token)) cache.set(token, probeDailyPayments());
    cache.get(token)!.then((value) => {
      if (live) setEnabled(value);
    });
    return () => {
      live = false;
    };
  }, [token]);
  return enabled;
}
