"use client";

import { useEffect, useState } from "react";

import { useAuthStore } from "@/features/auth/hooks/useAuthStore";

import { probeVolumeReports } from "../api/volumeReportApi";

const cache = new Map<string, Promise<boolean>>();

/**
 * `null` while unknown, then true/false: the module is on *and* this user holds the `volume_reports` capability.
 * The probe is cached per session token so the sidebar and pages share one.
 */
export function useVolumeEnabled(): boolean | null {
  const token = useAuthStore((s) => s.token);
  const allowed = useAuthStore((s) => s.user?.capabilities?.includes("volume_reports") === true);
  const [enabled, setEnabled] = useState<boolean | null>(null);
  useEffect(() => {
    if (!token || !allowed) return;
    let live = true;
    if (!cache.has(token)) cache.set(token, probeVolumeReports());
    cache.get(token)!.then((value) => { if (live) setEnabled(value); });
    return () => { live = false; };
  }, [token, allowed]);
  return token && !allowed ? false : enabled;
}
