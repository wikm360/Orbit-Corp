"use client";

import { useState } from "react";
import { Document } from "@/features/documents/types";
import { StatusBadge } from "@/features/documents/components/StatusBadge";
import { Button } from "@/shared/components/ui/Button";
import { formatDate } from "@/shared/lib/utils";
import { adminApi } from "../api/adminApi";

export function DocumentAdminTable({ documents }: { documents: Document[] }) {
  const [busyDocs, setBusyDocs] = useState<Record<string, boolean>>({});
  const [feedback, setFeedback] = useState<{ id: string; ok: boolean; msg: string } | null>(null);

  if (documents.length === 0) {
    return <p className="text-sm text-gray-400">هیچ سندی در سیستم وجود ندارد.</p>;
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

  return (
    <div className="space-y-3">
      {feedback && (
        <div
          className={`rounded-xl border p-3 text-xs ${
            feedback.ok ? "border-emerald-200 bg-emerald-50 text-emerald-800" : "border-rose-200 bg-rose-50 text-rose-800"
          }`}
        >
          {feedback.msg}
        </div>
      )}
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
      </div>
    </div>
  );
}
