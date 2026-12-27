"use client";

import { useEffect, useState } from "react";

import { useAuthStore } from "@/features/auth/hooks/useAuthStore";

import { dataLabApi } from "../api/dataLabApi";
import type { LabStatus } from "../types";

const cache = new Map<string, Promise<LabStatus | false>>();

/**
 * `null` while probing; `false` when the module is off (404) or the user has no data-lab capability (403).
 * Cached per session token, like `useVolumeEnabled`.
 */
export function useDataLabStatus(): LabStatus | false | null {
  const token = useAuthStore((s) => s.token);
  const [status, setStatus] = useState<LabStatus | false | null>(null);
  useEffect(() => {
    if (!token) return;
    let live = true;
    if (!cache.has(token)) cache.set(token, dataLabApi.status().catch(() => false as const));
    cache.get(token)!.then((value) => {
      if (live) setStatus(value);
    });
    return () => {
      live = false;
    };
  }, [token]);
  return status;
}
