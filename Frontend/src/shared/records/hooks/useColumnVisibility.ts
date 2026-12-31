"use client";

import { useCallback, useEffect, useState } from "react";

import { runSoon } from "@/shared/records/lib/defer";

/** Which optional columns are shown; remembered per table in localStorage (a per-viewer convenience only). */
export function useColumnVisibility(storageKey: string, defaults: string[]) {
  // Start from the defaults so server and first client render agree; the stored choice is applied right after mount.
  const [visible, setVisible] = useState<string[]>(defaults);
  useEffect(
    () =>
      runSoon(() => {
        try {
          const stored = JSON.parse(window.localStorage.getItem(`to-columns:${storageKey}`) ?? "null");
          if (Array.isArray(stored)) setVisible(stored.filter((item): item is string => typeof item === "string"));
        } catch {
          /* storage can be blocked */
        }
      }),
    [storageKey],
  );

  const update = useCallback(
    (next: string[]) => {
      setVisible(next);
      try {
        window.localStorage.setItem(`to-columns:${storageKey}`, JSON.stringify(next));
      } catch {
        /* ignore */
      }
    },
    [storageKey],
  );

  const reset = useCallback(() => update(defaults), [defaults, update]);
  return { visible, setVisible: update, reset };
}
