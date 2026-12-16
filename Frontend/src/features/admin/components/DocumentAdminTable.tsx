"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Document } from "@/features/documents/types";
import { StatusBadge } from "@/features/documents/components/StatusBadge";
import { Button } from "@/shared/components/ui/Button";
import { Input } from "@/shared/components/ui/Input";
import { formatDate, toFaDigits } from "@/shared/lib/utils";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";
import { adminApi } from "../api/adminApi";

const PAGE_SIZE = 25;

/** «همه اسناد» of the admin panel: server-side paginated + filename-searched (the org can have thousands of documents). */
export function DocumentAdminTable() {
  const [documents, setDocuments] = useState<Document[]>([]);
  const [total, setTotal] = useState(0);
  const [queryInput, setQueryInput] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busyDocs, setBusyDocs] = useState<Record<string, boolean>>({});
  const [feedback, setFeedback] = useState<{ id: string; ok: boolean; msg: string } | null>(null);
  const debounceRef = useRef<number | null>(null);

  const load = useCallback(async (params: { offset: number; query: string }) => {
    setIsLoading(true);
    setLoadError(null);
    try {
      const page = await adminApi.listAllDocuments({ limit: PAGE_SIZE, offset: params.offset, q: params.query || undefined });
      setDocuments(page.items);
      setTotal(page.total);
    } catch (err) {
      setLoadError(friendlyErrorMessage(err, "دریافت فهرست اسناد ناموفق بود."));
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => { void load({ offset, query }); }, 0);
    return () => window.clearTimeout(timer);
  }, [load, offset, query]);

  // Debounce the search box: only hit the server after typing pauses (and reset to the first page).
  useEffect(() => () => { if (debounceRef.current) window.clearTimeout(debounceRef.current); }, []);
  function handleSearchChange(value: string) {
    setQueryInput(value);
    if (debounceRef.current) window.clearTimeout(debounceRef.current);
    debounceRef.current = window.setTimeout(() => {
      setOffset(0);
      setQuery(value.trim());
    }, 300);
  }

  async function handleReprocess(documentId: string, filename: string) {
    setBusyDocs((prev) => ({ ...prev, [documentId]: true }));
    setFeedback(null);
    try {
      await adminApi.reprocessDocumentFresh(documentId);
      setFeedback({
        id: documentId,
        ok: true,
        msg: `سند '${filename}' با موفقیت در صف پردازش مجدد کامل قرار گرفت.`,
      });
      await load({ offset, query });
    } catch (err) {
      setFeedback({
        id: documentId,
        ok: false,
        msg: `خطا در پردازش مجدد: ${err instanceof Error ? err.message : "خطای نامشخص"}`,
      });
    } finally {
      setBusyDocs((prev) => ({ ...prev, [documentId]: false }));
    }
  }

  const page = Math.floor(offset / PAGE_SIZE) + 1;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Input
          aria-label="جست‌وجوی نام فایل"
          placeholder="جست‌وجوی نام فایل…"
          value={queryInput}
          onChange={(event) => handleSearchChange(event.target.value)}
          className="w-full sm:w-72"
        />
        <p className="text-xs text-gray-500">{toFaDigits(total.toLocaleString("en-US"))} سند</p>
      </div>
      {feedback && (
        <div
          className={`rounded-xl border p-3 text-xs ${
            feedback.ok ? "border-emerald-200 bg-emerald-50 text-emerald-800" : "border-rose-200 bg-rose-50 text-rose-800"
          }`}
        >
          {feedback.msg}
        </div>
      )}
      {loadError && <p role="alert" className="rounded-xl bg-red-50 p-3 text-xs text-red-700">{loadError}</p>}
      <div className="overflow-x-auto">
        <table className="w-full min-w-[560px] text-right text-sm">
          <thead>
            <tr className="border-b border-gray-200 text-gray-500">
              <th className="py-2 font-medium">نام فایل</th>
              <th className="py-2 font-medium">وضعیت</th>
              <th className="py-2 font-medium">تاریخ آپلود</th>
              <th className="py-2 text-center font-medium">عملیات</th>
            </tr>
          </thead>
          <tbody>
            {documents.map((doc) => (
              <tr key={doc.id} className="border-b border-gray-100 last:border-0">
                <td className="max-w-sm break-words py-3 pe-3 font-medium text-gray-800">{doc.filename}</td>
                <td className="py-3">
                  <StatusBadge status={doc.status} />
                </td>
                <td className="whitespace-nowrap py-3 text-gray-500">{formatDate(doc.created_at)}</td>
                <td className="whitespace-nowrap py-3 text-center">
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    disabled={busyDocs[doc.id] || doc.status === "processing"}
                    onClick={() => void handleReprocess(doc.id, doc.filename)}
                    title="پاک کردن کش و چانک‌ها و استخراج دوباره متن از صفر"
                  >
                    {busyDocs[doc.id] ? "در صف قرار گرفت..." : "پردازش مجدد از ابتدا"}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {isLoading && <p className="py-4 text-center text-xs text-gray-400">در حال بارگذاری…</p>}
        {!isLoading && documents.length === 0 && !loadError && (
          <p className="py-6 text-center text-sm text-gray-400">{query ? "سندی با این نام پیدا نشد." : "هیچ سندی در سیستم وجود ندارد."}</p>
        )}
      </div>
      {pages > 1 && (
        <div className="flex items-center justify-between px-1 py-2 text-xs text-gray-500">
          <span>صفحه {toFaDigits(page)} از {toFaDigits(pages)}</span>
          <span className="flex gap-1">
            <Button type="button" variant="secondary" size="sm" disabled={offset === 0 || isLoading} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>قبلی</Button>
            <Button type="button" variant="secondary" size="sm" disabled={offset + PAGE_SIZE >= total || isLoading} onClick={() => setOffset(offset + PAGE_SIZE)}>بعدی</Button>
          </span>
        </div>
      )}
    </div>
  );
}
