"use client";

import { ChangeEvent, useRef, useState } from "react";
import { Button } from "@/shared/components/ui/Button";
import { Modal } from "@/shared/components/ui/Modal";
import { OrbitIcon } from "@/shared/components/ui/OrbitIcon";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";
import { adminApi } from "../api/adminApi";
import { BackupExportStatus } from "../api/adminApi";

function formatBytes(value: number): string {
  if (value < 1024) return `${value} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let size = value / 1024;
  let unit = units[0];
  for (let index = 1; size >= 1024 && index < units.length; index += 1) {
    size /= 1024;
    unit = units[index];
  }
  return `${size.toFixed(1)} ${unit}`;
}

function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return mins > 0 ? `${mins} دقیقه و ${secs} ثانیه` : `${secs} ثانیه`;
}

function formatCount(value: number): string {
  return new Intl.NumberFormat("fa-IR").format(value);
}

const delay = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export function BackupAdminPanel() {
  const [isExporting, setIsExporting] = useState(false);
  const [exportStatus, setExportStatus] = useState<BackupExportStatus | null>(null);
  const [isImporting, setIsImporting] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isConfirmModalOpen, setIsConfirmModalOpen] = useState(false);
  const [feedback, setFeedback] = useState<{ ok: boolean; message: string } | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  async function handleExport() {
    setIsExporting(true);
    setExportStatus(null);
    setFeedback(null);
    try {
      const job = await adminApi.startBackupExport();
      let status = await adminApi.backupExportStatus(job.id);
      setExportStatus(status);
      while (status.status === "queued" || status.status === "running") {
        await delay(1200);
        status = await adminApi.backupExportStatus(job.id);
        setExportStatus(status);
      }
      if (status.status === "failed") {
        throw new Error(status.error || "ساخت فایل بکاپ ناموفق بود.");
      }
      setFeedback({
        ok: true,
        message: `فایل ${status.filename} روی سرور آماده است و همان‌جا نگه داشته می‌شود. دستور SCP در همین پنل نمایش داده شده است.`,
      });
    } catch (err) {
      setFeedback({
        ok: false,
        message: friendlyErrorMessage(err, "خطا در دریافت فایل پشتیبان پایگاه داده."),
      });
    } finally {
      setIsExporting(false);
    }
  }

  const exportButtonLabel = exportStatus?.status === "queued"
      ? "در صف آماده‌سازی بکاپ..."
      : isExporting
        ? "در حال ساخت بکاپ روی سرور..."
        : exportStatus?.status === "completed"
          ? "ساخت بکاپ جدید روی سرور"
          : "ساخت بکاپ روی سرور";

  function handleFileSelect(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] || null;
    setSelectedFile(file);
    setFeedback(null);
  }

  async function handleConfirmImport() {
    if (!selectedFile) return;
    setIsConfirmModalOpen(false);
    setIsImporting(true);
    setFeedback(null);

    try {
      const res = await adminApi.importBackup(selectedFile);
      setFeedback({
        ok: true,
        message: res.message || "پایگاه داده با موفقیت بازگردانی شد و ساختار جداول همگام گردید.",
      });
      setSelectedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
    } catch (err) {
      setFeedback({
        ok: false,
        message: friendlyErrorMessage(err, "خطا در بازگردانی فایل پشتیبان."),
      });
    } finally {
      setIsImporting(false);
    }
  }

  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-5">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h2 className="flex items-center gap-2 font-semibold text-gray-800">
            <OrbitIcon name="database" className="h-5 w-5 text-brand-600" />
            پشتیبان‌گیری و بازگردانی پایگاه داده (Backup & Restore)
          </h2>
          <p className="mt-1 text-xs text-gray-500">
            استخراج کامل نسخه پشتیبان دیتابیس (شامل کاربران، مکالمات، پروژه‌ها، اسناد و گزارش‌ها) و امکان بارگذاری و بازیابی آن.
          </p>
        </div>
      </div>

      {feedback && (
        <div
          className={`mb-5 rounded-xl border p-4 text-sm ${
            feedback.ok
              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
              : "border-rose-200 bg-rose-50 text-rose-800"
          }`}
        >
          {feedback.message}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        {/* Export Card */}
        <div className="flex flex-col justify-between rounded-xl border border-gray-100 bg-gray-50/60 p-4">
          <div>
            <h3 className="font-medium text-gray-900">استخراج نسخه پشتیبان (Export)</h3>
            <p className="mt-2 text-xs leading-relaxed text-gray-600">
              یک نسخه کامل با فرمت استاندارد و فشرده PostgreSQL (<code className="rounded bg-gray-200 px-1 py-0.5">.dump</code>) شامل تمامی اطلاعات و متاداده‌ها تهیه شده و در مرورگر شما دانلود خواهد شد.
            </p>
          </div>
          <div className="mt-4 pt-2">
            <Button
              type="button"
              onClick={handleExport}
              disabled={isExporting || isImporting}
              className="w-full sm:w-auto"
            >
              <OrbitIcon name="database" className="ml-2 h-4 w-4" />
              {exportButtonLabel}
            </Button>
          </div>
        </div>

        {(isExporting || exportStatus?.status === "completed" || exportStatus?.status === "failed") && (
          <div className="rounded-xl border border-blue-100 bg-blue-50 p-4 text-sm text-blue-950 md:col-span-2" aria-live="polite">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <strong>{exportStatus?.current_activity || "در حال شروع کار..."}</strong>
              <span>زمان سپری‌شده: {formatDuration(exportStatus?.elapsed_seconds ?? 0)}</span>
            </div>
            <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs text-blue-800">
              <span>حجم تولیدشده: {formatBytes(exportStatus?.bytes_written ?? 0)}</span>
              {exportStatus?.current_table && (
                <span>
                  جدول فعلی: <bdi dir="ltr">{exportStatus.current_table}</bdi>
                  {exportStatus.table_progress_percent !== null && exportStatus.table_progress_percent !== undefined
                    ? ` · حدود ${formatCount(exportStatus.table_progress_percent)}٪`
                    : ""}
                </span>
              )}
              {exportStatus?.estimated_table_remaining_seconds !== null && exportStatus?.estimated_table_remaining_seconds !== undefined && (
                <span>برآورد باقی‌ماندهٔ جدول فعلی: {formatDuration(exportStatus.estimated_table_remaining_seconds)}</span>
              )}
            </div>
            {exportStatus?.table_rows_processed !== undefined && (
              <p className="mt-1 text-xs text-blue-800">
                ردیف‌های جدول فعلی: {formatCount(exportStatus.table_rows_processed)}
                {exportStatus.table_rows_estimated ? ` از حدود ${formatCount(exportStatus.table_rows_estimated)}` : ""}
              </p>
            )}
            <div className="mt-3 h-2 overflow-hidden rounded-full bg-blue-100" role="progressbar" aria-valuemin={0} aria-valuemax={100}>
              <div
                className={`h-full rounded-full bg-blue-600 transition-all ${exportStatus?.status === "completed" ? "w-full" : "w-1/3 animate-pulse"}`}
              />
            </div>
            {exportStatus?.status !== "completed" && (
              <p className="mt-2 text-xs text-blue-800">درصد و زمان باقی‌ماندهٔ کل بکاپ قابل محاسبهٔ دقیق نیست؛ PostgreSQL فقط برای جدول فعلی شمارندهٔ تقریبی می‌دهد. حجم فایل، مرحله و زمان سپری‌شده پیوسته به‌روز می‌شوند.</p>
            )}
            {exportStatus?.status === "completed" && (
              <div className="mt-3 rounded-lg bg-white/80 p-3 text-xs text-blue-950">
                <p>فایل روی سرور: <bdi dir="ltr">{exportStatus.server_path}</bdi></p>
                <p className="mt-2">دریافت از سیستم خودت با SCP:</p>
                <code className="mt-1 block overflow-x-auto rounded bg-slate-100 p-2 text-left" dir="ltr">scp taha@10.54.146.1:~/Documents/GitHub/Orbit-Corp/Backend/data/database-backups/{exportStatus.filename} .</code>
              </div>
            )}
            {!!exportStatus?.logs.length && (
              <details className="mt-3">
                <summary className="cursor-pointer text-xs font-medium">گزارش جزئیات عملیات</summary>
                <pre className="mt-2 max-h-40 overflow-auto rounded-lg bg-white/80 p-2 text-left text-[11px] leading-5 text-slate-700" dir="ltr">{exportStatus.logs.slice(-12).join("\n")}</pre>
              </details>
            )}
          </div>
        )}

        {/* Import Card */}
        <div className="flex flex-col justify-between rounded-xl border border-gray-100 bg-gray-50/60 p-4">
          <div>
            <h3 className="font-medium text-gray-900">بازگردانی نسخه پشتیبان (Import)</h3>
            <p className="mt-2 text-xs leading-relaxed text-gray-600">
              فایل پشتیبان (<code className="rounded bg-gray-200 px-1 py-0.5">.dump</code> یا <code className="rounded bg-gray-200 px-1 py-0.5">.sql</code>) را انتخاب کنید. پس از بازیابی، تمامی جداول و مایگریشن‌ها به‌صورت خودکار همگام خواهند شد.
            </p>
            <div className="mt-3 flex items-center gap-2">
              <input
                ref={fileInputRef}
                type="file"
                accept=".dump,.sql,.sql.gz"
                onChange={handleFileSelect}
                disabled={isImporting || isExporting}
                className="block w-full text-xs text-gray-600 file:mr-2 file:rounded-lg file:border-0 file:bg-white file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-gray-700 file:shadow-sm file:ring-1 file:ring-gray-300 hover:file:bg-gray-100"
              />
            </div>
            {selectedFile && (
              <p className="mt-2 text-xs text-brand-700">
                فایل انتخاب‌شده: <span className="font-medium">{selectedFile.name}</span> ({(selectedFile.size / 1024 / 1024).toFixed(2)} MB)
              </p>
            )}
          </div>
          <div className="mt-4 pt-2">
            <Button
              type="button"
              variant="secondary"
              onClick={() => setIsConfirmModalOpen(true)}
              disabled={!selectedFile || isImporting || isExporting}
              className="w-full sm:w-auto text-rose-700 hover:text-rose-800"
            >
              <OrbitIcon name="upload" className="ml-2 h-4 w-4" />
              {isImporting ? "در حال بازیابی پایگاه داده..." : "شروع بازگردانی فایل..."}
            </Button>
          </div>
        </div>
      </div>

      {/* Confirmation Modal */}
      <Modal
        isOpen={isConfirmModalOpen}
        onClose={() => setIsConfirmModalOpen(false)}
        title="تأیید بازگردانی پایگاه داده"
      >
        <div className="space-y-4 text-sm text-gray-700">
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs leading-relaxed text-amber-800">
            <strong>توجه:</strong> با بازگردانی نسخه پشتیبان، تمامی اطلاعات فعلی پایگاه داده حذف شده و با محتوای فایل جایگزین می‌شود. اگر به اطلاعات فعلی نیاز دارید، ابتدا یک نسخه خروجی دانلود کنید.
          </div>
          <p>
            آیا از بازگردانی فایل <strong className="break-all text-gray-900">{selectedFile?.name}</strong> اطمینان دارید؟
          </p>
          <div className="mt-6 flex justify-end gap-2">
            <Button
              type="button"
              variant="ghost"
              onClick={() => setIsConfirmModalOpen(false)}
              disabled={isImporting}
            >
              انصراف
            </Button>
            <Button
              type="button"
              variant="primary"
              onClick={handleConfirmImport}
              disabled={isImporting}
              className="bg-rose-600 hover:bg-rose-700 focus-visible:ring-rose-200"
            >
              تأیید و جایگزینی دیتابیس
            </Button>
          </div>
        </div>
      </Modal>
    </section>
  );
}
