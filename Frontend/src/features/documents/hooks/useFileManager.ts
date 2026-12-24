import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "@/shared/lib/apiClient";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";
import { documentsApi } from "../api/documentsApi";
import { uploadFileBatches } from "../lib/batchUpload";
import { type Clipboard, hasActiveWork, selectionFromKeys } from "../lib/fileManager";
import type { BatchUploadResponse, DocumentSearchHit, FileSelection, FolderListing, OnConflict, SearchScope } from "../types";
import type { BatchUploadHandler } from "./useBatchUpload";

const POLL_MS = 3000;
const SCOPE_STORAGE_KEY = "orbit.fileSearchScope";
/** Typing pauses before a search runs; content search is heavier, so it waits a little longer. */
const DEBOUNCE_MS: Record<SearchScope, number> = { name: 300, content: 500 };
/** Content search needs this many characters (the server refuses fewer). */
export const MIN_CONTENT_QUERY = 2;

/** A move/copy refused with 409; the user may retry it keeping both names. */
export interface PendingConflict {
  message: string;
  retryWithRename: () => Promise<void>;
}

export function useFileManager(projectId: string | null) {
  const [folderId, setFolderId] = useState<string | null>(null);
  const [listing, setListing] = useState<FolderListing | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [clipboard, setClipboard] = useState<Clipboard | null>(null);
  const [busy, setBusy] = useState(false);
  const [conflict, setConflict] = useState<PendingConflict | null>(null);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<DocumentSearchHit[] | null>(null);
  const [scope, setScopeState] = useState<SearchScope>("name");
  const [searchError, setSearchError] = useState<string | null>(null);
  const requestRef = useRef(0);
  const sessionRef = useRef(0);
  const folderRef = useRef<string | null>(null);

  // The chosen scope is remembered (read after mount so server and client render the same first frame).
  useEffect(() => {
    const timer = setTimeout(() => {
      try {
        if (window.localStorage.getItem(SCOPE_STORAGE_KEY) === "content") setScopeState("content");
      } catch { /* storage unavailable: keep the default */ }
    }, 0);
    return () => clearTimeout(timer);
  }, []);

  const setScope = useCallback((next: SearchScope) => {
    setScopeState(next);
    setHits(null); // hits of the other scope have a different shape
    setSearchError(null);
    setSelected(new Set());
    try { window.localStorage.setItem(SCOPE_STORAGE_KEY, next); } catch { /* not persisted */ }
  }, []);

  // A different project is a different tree: drop everything that belonged to the old one.
  useEffect(() => {
    sessionRef.current += 1;
    const timer = setTimeout(() => {
      folderRef.current = null;
      setFolderId(null);
      setListing(null);
      setSelected(new Set());
      setClipboard((current) => (current && current.projectId === projectId ? current : null));
      setQuery("");
      setHits(null);
      setError(null);
    }, 0);
    return () => clearTimeout(timer);
  }, [projectId]);

  const load = useCallback(async (target: string | null, showLoading: boolean) => {
    if (!projectId) return;
    const session = sessionRef.current;
    const request = ++requestRef.current;
    if (showLoading) setIsLoading(true);
    try {
      const result = await documentsApi.listFiles(projectId, target);
      if (session !== sessionRef.current || request !== requestRef.current) return;
      setListing(result);
      setError(null);
      // Selection can only refer to what is still listed (polling may have removed items).
      setSelected((current) => {
        const alive = new Set([...result.documents.map((d) => `d:${d.id}`), ...result.folders.map((f) => `f:${f.folder.id}`)]);
        const next = new Set([...current].filter((key) => alive.has(key)));
        return next.size === current.size ? current : next;
      });
    } catch (err) {
      if (session !== sessionRef.current || request !== requestRef.current) return;
      // The folder was deleted elsewhere: fall back to the project root instead of showing an error forever.
      if (err instanceof ApiError && err.status === 404 && target !== null) {
        folderRef.current = null;
        setFolderId(null);
        return;
      }
      setError(friendlyErrorMessage(err, "دریافت فهرست اسناد ناموفق بود."));
    } finally {
      if (session === sessionRef.current && request === requestRef.current) setIsLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    const timer = setTimeout(() => void load(folderId, true), 0);
    return () => clearTimeout(timer);
  }, [load, folderId]);

  const active = hasActiveWork(listing);
  useEffect(() => {
    if (!projectId || !active) return;
    const timer = setInterval(() => void load(folderRef.current, false), POLL_MS);
    return () => clearInterval(timer);
  }, [projectId, active, load]);

  const refresh = useCallback(() => load(folderRef.current, true), [load]);

  const open = useCallback((target: string | null) => {
    folderRef.current = target;
    setFolderId(target);
    setSelected(new Set());
    setQuery("");
    setHits(null);
  }, []);

  const toggle = useCallback((key: string) => {
    setSelected((current) => {
      const next = new Set(current);
      if (!next.delete(key)) next.add(key);
      return next;
    });
  }, []);

  /** Selects exactly `keys` (what the table shows: the open folder or the search hits); no keys clears it. */
  const selectAll = useCallback((keys: string[]) => setSelected(new Set(keys)), []);

  // Search is debounced and ignores answers that arrive after the query or scope changed (the old request is aborted).
  // It also re-runs when the listing reloads (after a rename/delete/move, or a status poll) so hits never show stale rows.
  useEffect(() => {
    const text = query.trim();
    if (!projectId || !text || (scope === "content" && text.length < MIN_CONTENT_QUERY)) {
      const timer = setTimeout(() => { setHits(null); setSearchError(null); }, 0);
      return () => clearTimeout(timer);
    }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      documentsApi.searchFiles(projectId, text, scope, controller.signal)
        .then((result) => {
          if (controller.signal.aborted) return;
          setHits(result);
          setSearchError(null);
          // Only what is listed can stay selected, so an action never touches a row the user cannot see.
          const alive = new Set(result.map((hit) => `d:${hit.document.id}`));
          setSelected((current) => {
            const next = new Set([...current].filter((key) => alive.has(key)));
            return next.size === current.size ? current : next;
          });
        })
        .catch((err) => {
          if (controller.signal.aborted) return;
          setHits([]);
          setSearchError(friendlyErrorMessage(err, "جست‌وجو ناموفق بود."));
        });
    }, DEBOUNCE_MS[scope]);
    return () => { controller.abort(); clearTimeout(timer); };
  }, [projectId, query, scope, listing]);

  /** Runs one mutation: busy flag, error banner, then a fresh listing. Returns whether it succeeded. */
  const mutate = useCallback(async (action: () => Promise<unknown>, fallback: string): Promise<boolean> => {
    if (!projectId) return false;
    setBusy(true);
    try {
      await action();
      setError(null);
      return true;
    } catch (err) {
      setError(friendlyErrorMessage(err, fallback));
      return false;
    } finally {
      setBusy(false);
      void load(folderRef.current, false);
    }
  }, [projectId, load]);

  const createFolder = useCallback(async (name: string) => {
    if (!projectId) return;
    await documentsApi.createFolder(projectId, name, folderRef.current);
    void load(folderRef.current, false);
  }, [projectId, load]);

  const renameItem = useCallback(async (key: string, name: string) => {
    if (!projectId) return;
    if (key.startsWith("f:")) await documentsApi.renameFolder(projectId, key.slice(2), name);
    else await documentsApi.renameDocument(projectId, key.slice(2), name);
    void load(folderRef.current, false);
  }, [projectId, load]);

  const remove = useCallback((selection: FileSelection) =>
    mutate(() => documentsApi.deleteItems(projectId as string, selection), "حذف ناموفق بود."), [projectId, mutate]);

  const retry = useCallback((selection: FileSelection) =>
    mutate(async () => {
      const result = await documentsApi.retryItems(projectId as string, selection);
      if (result.count === 0) throw new Error("موردی برای تلاش مجدد پیدا نشد (فقط اسناد ناموفق، لغوشده یا فرمت‌های تازه‌پشتیبانی‌شده).");
    }, "تلاش مجدد ناموفق بود."), [projectId, mutate]);

  const reprocessFresh = useCallback((selection: FileSelection) =>
    mutate(async () => {
      const result = await documentsApi.reprocessItemsFresh(projectId as string, selection);
      if (result.count === 0) throw new Error("هیچ سندی برای پردازش مجدد انتخاب نشده است.");
    }, "پردازش مجدد ناموفق بود."), [projectId, mutate]);

  const cancel = useCallback((selection: FileSelection) =>
    mutate(async () => {
      const result = await documentsApi.cancelItems(projectId as string, selection);
      if (result.count === 0) throw new Error("هیچ‌کدام در حال پردازش نبودند.");
    }, "لغو ناموفق بود."), [projectId, mutate]);

  /** Move/copy `selection` into `target`; a name clash opens the conflict dialog instead of failing silently. */
  const place = useCallback(async (mode: "cut" | "copy", selection: FileSelection, target: string | null): Promise<boolean> => {
    if (!projectId) return false;
    const call = (onConflict: OnConflict) => (mode === "cut"
      ? documentsApi.move(projectId, selection, target, onConflict)
      : documentsApi.copy(projectId, selection, target, onConflict));
    setBusy(true);
    try {
      await call("fail");
      setError(null);
      if (mode === "cut") setClipboard(null);
      setSelected(new Set());
      return true;
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setConflict({
          message: err.message,
          retryWithRename: async () => {
            setConflict(null);
            await mutate(async () => { await call("rename"); if (mode === "cut") setClipboard(null); setSelected(new Set()); }, "عملیات ناموفق بود.");
          },
        });
      } else setError(friendlyErrorMessage(err, "عملیات ناموفق بود."));
      return false;
    } finally {
      setBusy(false);
      void load(folderRef.current, false);
    }
  }, [projectId, load, mutate]);

  const copyToClipboard = useCallback((mode: "cut" | "copy") => {
    if (!projectId) return;
    setClipboard({ mode, projectId, selection: selectionFromKeys(selected) });
  }, [projectId, selected]);

  const paste = useCallback(async () => {
    if (!clipboard || clipboard.projectId !== projectId) return;
    await place(clipboard.mode, clipboard.selection, folderRef.current);
  }, [clipboard, projectId, place]);

  const uploadFiles: BatchUploadHandler = useCallback(async (files, onBatch, onProgress) => {
    if (!projectId) throw new Error("ابتدا پروژه را انتخاب کنید.");
    const session = sessionRef.current;
    const target = folderRef.current;
    const live = () => session === sessionRef.current;
    return uploadFileBatches(files, async (batch, onFraction) => {
      const response: BatchUploadResponse = await documentsApi.uploadBatch(projectId, batch, target, onFraction);
      if (live()) void load(folderRef.current, false);
      return response;
    }, onBatch, live, onProgress);
  }, [projectId, load]);

  return {
    folderId, listing, isLoading, error, selected, clipboard, busy, conflict, query, hits, scope, searchError,
    setQuery, setScope, setError, dismissConflict: () => setConflict(null),
    refresh, open, toggle, selectAll, createFolder, renameItem, remove, retry, reprocessFresh, cancel,
    place, copyToClipboard, paste, uploadFiles,
    dismissArchive: async (archiveId: string) => { if (projectId) await mutate(() => documentsApi.dismissArchive(projectId, archiveId), "حذف رکورد ناموفق بود."); },
  };
}
