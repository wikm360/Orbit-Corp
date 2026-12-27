"use client";

import { useCallback, useEffect, useState } from "react";

import { friendlyErrorMessage } from "@/shared/lib/errorMessages";

/** Loads on mount and whenever `key` changes; while `busy(data)` is true it asks again every few seconds. */
export function useLoad<T>(load: () => Promise<T>, key: string, busy?: (data: T) => boolean) {
  const [state, setState] = useState<{ key: string; data: T | null; error: string | null }>({ key, data: null, error: null });
  const [version, setVersion] = useState(0);
  const reload = useCallback(() => setVersion((value) => value + 1), []);

  useEffect(() => {
    let live = true;
    let timer: number | undefined;
    const run = async () => {
      try {
        const data = await load();
        if (!live) return;
        setState({ key, data, error: null });
        if (busy?.(data)) timer = window.setTimeout(run, 4000);
      } catch (error) {
        if (live) setState((previous) => ({ key, data: previous.key === key ? previous.data : null, error: friendlyErrorMessage(error) }));
      }
    };
    void run();
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
    // `load` and `busy` are inline closures; `key` names what they depend on.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, version]);

  const current = state.key === key;
  return { data: current ? state.data : null, error: current ? state.error : null, reload };
}
