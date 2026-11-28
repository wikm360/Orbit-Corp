"use client";

import { ChangeEvent, useRef, useState } from "react";
import { Button } from "@/shared/components/ui/Button";
import { Modal } from "@/shared/components/ui/Modal";
import { OrbitIcon } from "@/shared/components/ui/OrbitIcon";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";
import { adminApi } from "../api/adminApi";

export function BackupAdminPanel() {
  const [isExporting, setIsExporting] = useState(false);
  const [isImporting, setIsImporting] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isConfirmModalOpen, setIsConfirmModalOpen] = useState(false);
  const [feedback, setFeedback] = useState<{ ok: boolean; message: string } | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  async function handleExport() {
    setIsExporting(true);
    setFeedback(null);
    try {
      await adminApi.exportBackup();
      setFeedback({
        ok: true,
        message: "فایل پشتیبان پایگاه داده با موفقیت ایجاد و دانلود شد.",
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
              <OrbitIcon name="download" className="ml-2 h-4 w-4" />
              {isExporting ? "در حال آماده‌سازی و دانلود بکاپ..." : "دانلود فایل بکاپ کامل"}
            </Button>
          </div>
        </div>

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
