"use client";

import { useEffect, useMemo } from "react";

import { authApi } from "@/features/auth/api/authApi";
import { useAuthStore } from "@/features/auth/hooks/useAuthStore";
import { useCommerceEnabled } from "@/features/commerce/hooks/useCommerceEnabled";
import { useDailyExpensesEnabled } from "@/features/daily-expenses/hooks/useDailyExpensesEnabled";
import { useDailyPaymentsEnabled } from "@/features/daily-payments/hooks/useDailyPaymentsEnabled";
import { useDataLabStatus } from "@/features/data-lab/hooks/useDataLabStatus";
import { useManagesProjects } from "@/features/memory/hooks/useManagesProjects";
import { useTechnicalOfficeEnabled } from "@/features/technical-office/hooks/useTechnicalOfficeEnabled";
import { useVolumeEnabled } from "@/features/volume-reports/hooks/useVolumeEnabled";
import type { User } from "@/shared/types";

import { getRailItems, type SidebarContext } from "./nav";

/** Viewports at or above this width get the desktop icon rail; below it the hamburger drawer (MobileNav). Keep in sync with hostpay.css. */
export const DESKTOP_NAV_QUERY = "(min-width: 1024px)";

/**
 * Everything both navigations (desktop rail, mobile drawer) need to decide what to show: the access/module
 * context and the resulting top-level entries. Also refreshes the cached profile once per user.
 */
export function useSidebarContext(user: User | null) {
  const setUser = useAuthStore((state) => state.setUser);
  const userId = user?.id;
  const commerceEnabled = useCommerceEnabled();
  const volumeEnabled = useVolumeEnabled();
  const managesProjects = useManagesProjects();
  const technicalOfficeEnabled = useTechnicalOfficeEnabled();
  const dailyPaymentsEnabled = useDailyPaymentsEnabled();
  const dailyExpensesEnabled = useDailyExpensesEnabled();
  const dataLab = useDataLabStatus();
  const dataLabEnabled = dataLab === null ? null : dataLab !== false;

  // The cached profile is persisted, so permissions a super admin granted/revoked would only show after a re-login.
  useEffect(() => {
    if (!userId) return;
    authApi.me().then(setUser).catch(() => {});
  }, [userId, setUser]);

  const context = useMemo<SidebarContext>(
    () => ({ user, commerceEnabled, volumeEnabled, technicalOfficeEnabled, dailyPaymentsEnabled, dailyExpensesEnabled, dataLabEnabled, managesProjects }),
    [user, commerceEnabled, volumeEnabled, technicalOfficeEnabled, dailyPaymentsEnabled, dailyExpensesEnabled, dataLabEnabled, managesProjects],
  );
  const railItems = useMemo(() => getRailItems(context), [context]);

  return { context, railItems };
}
