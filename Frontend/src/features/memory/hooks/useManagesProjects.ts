"use client";

import { useEffect, useState } from "react";

import { authApi } from "@/features/auth/api/authApi";
import { useAuthStore } from "@/features/auth/hooks/useAuthStore";

const cache = new Map<string, Promise<boolean>>();

/** `null` while unknown: does this user manage the memory of at least one project? Cached per session token. */
export function useManagesProjects(): boolean | null {
  const token = useAuthStore((s) => s.token);
  const [manages, setManages] = useState<boolean | null>(null);
  useEffect(() => {
    if (!token) return;
    let live = true;
    if (!cache.has(token)) {
      cache.set(token, authApi.navigation().then((data) => data.manages_projects).catch(() => {
        cache.delete(token); // a failed request is retried on the next mount
        return false;
      }));
    }
    cache.get(token)!.then((value) => {
      if (live) setManages(value);
    });
    return () => {
      live = false;
    };
  }, [token]);
  return manages;
}
