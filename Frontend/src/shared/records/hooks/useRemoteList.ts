"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { runSoon } from "@/shared/records/lib/defer";

/**
 * Loads data for a params object. The previous result stays on screen while the next one loads (the table shows
 * a thin loading state instead of blanking), and answers of superseded requests are dropped.
 */
export function useRemoteList<T>(fetcher: () => Promise<T>, key: string) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const sequence = useRef(0);
  const fetcherRef = useRef(fetcher);
  useEffect(() => {
    fetcherRef.current = fetcher;
  });

  const load = useCallback(async () => {
    const id = ++sequence.current;
    setLoading(true);
    setError(null);
    try {
      const result = await fetcherRef.current();
      if (id === sequence.current) setData(result);
    } catch (caught) {
      if (id === sequence.current) setError(caught instanceof Error ? caught.message : "دریافت اطلاعات ناموفق بود");
    } finally {
      if (id === sequence.current) setLoading(false);
    }
  }, []);

  // `key` identifies the request (serialised params); a change reloads.
  useEffect(() => runSoon(() => void load()), [load, key]);

  return { data, loading, error, reload: load };
}
