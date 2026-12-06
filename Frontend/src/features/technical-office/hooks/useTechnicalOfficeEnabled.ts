"use client";

import { useEffect, useState } from "react";

import { useAuthStore } from "@/features/auth/hooks/useAuthStore";

import { probeTechnicalOffice } from "../api/technicalOfficeApi";

const cache = new Map<string, Promise<boolean>>();

/** Same pattern as `useVolumeEnabled`: probe result cached per session token. */
export function useTechnicalOfficeEnabled(): boolean | null {
  const token = useAuthStore((s) => s.token);
  const [enabled, setEnabled] = useState<boolean | null>(null);
  useEffect(() => {
    if (!token) return;
    let live = true;
    if (!cache.has(token)) cache.set(token, probeTechnicalOffice());
    cache.get(token)!.then((value) => {
      if (live) setEnabled(value);
    });
    return () => {
      live = false;
    };
  }, [token]);
  return enabled;
}
