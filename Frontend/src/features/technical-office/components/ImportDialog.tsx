"use client";

/** Excel/CSV import dialog: pick a file → see the dry-run report (new/duplicate/error rows and
 *  project matches) → apply. The template download keeps export ↔ import in the same format. */

import { useRef, useState } from "react";

import { downloadTechnicalOfficeFile, technicalOfficeApi } from "../api/technicalOfficeApi";
import type { ImportReport } from "../types";
import { Button, Modal } from "./ui";

const CONFIDENCE_LABEL: Record<string, string> = {
  confident: "مطمئن",
  suspicious: "مشکوک",
  unsure: "نامطمئن",
};

export function ImportDialog({
  kind,
  onClose,
  onImported,
}: {
  kind: "contracts" | "statements" | "incomes";
  onClose: () => void;
  onImported: () => void;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [report, setReport] = useState<ImportReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const title =
    kind === "contracts" ? "ورود قراردادها از اکسل" : kind === "incomes" ? "ورود نامه‌های درآمد از اکسل" : "ورود صورت‌وضعیت‌ها از اکسل";

  async function runPreview() {
    const file = fileRef.current?.files?.[0];
    if (!file) {
      setError("ابتدا یک فایل CSV یا XLSX انتخاب کنید");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setReport(
        kind === "contracts"
          ? await technicalOfficeApi.importContracts(file, true)
          : kind === "incomes"
            ? await technicalOfficeApi.importIncomes(file, true)
            : await technicalOfficeApi.importStatements(file, true)
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "خواندن فایل ناموفق بود");
    } finally {
      setBusy(false);
    }
  }

  async function apply() {
    const file = fileRef.current?.files?.[0];
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const applied =
        kind === "contracts"
          ? await technicalOfficeApi.importContracts(file, false)
          : kind === "incomes"
            ? await technicalOfficeApi.importIncomes(file, false)
            : await technicalOfficeApi.importStatements(file, false);
      onImported();
      onClose();
      window.alert(
        `ورود گروهی انجام شد: ${applied.new_count.toLocaleString("fa-IR")} رکورد جدید، ${applied.duplicate_count.toLocaleString("fa-IR")} تکراری، ${applied.error_count.toLocaleString("fa-IR")} خطا`
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "ثبت نهایی ناموفق بود");
    } finally {
      setBusy(false);
    }
  }

  async function downloadTemplate(format: "csv" | "xlsx") {
    try {
      await downloadTechnicalOfficeFile(`/technical-office/import/template/${kind}?format=${format}`, `template-${kind}.${format}`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "دانلود قالب ناموفق بود");
    }
  }

  return (
    <Modal title={title} onClose={onClose} wide>
      <div className="space-y-4">
        <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
          <p className="mb-2 text-[11px] leading-5 text-slate-600">
            ستون‌های فایل باید با قالب نمونه یکی باشد. ابتدا «گزارش پیش‌نمایش» را ببینید؛ هیچ ردیفی قبل از «ثبت نهایی» نوشته نمی‌شود.
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <input ref={fileRef} type="file" accept=".csv,.xlsx,.xls,.xlsm,text/csv,application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" className="text-xs" aria-label="انتخاب فایل" />
            <Button variant="soft" onClick={() => downloadTemplate("xlsx")}>
              دانلود قالب نمونه (XLSX)
            </Button>
            <Button variant="soft" onClick={() => downloadTemplate("csv")}>
              قالب CSV
            </Button>
          </div>
        </div>

        {!report && (
          <div className="flex justify-end">
            <Button onClick={runPreview} disabled={busy}>
              {busy ? "در حال بررسی…" : "گزارش پیش‌نمایش"}
            </Button>
          </div>
        )}

        {report && (
          <div className="space-y-3">
            <div className="grid grid-cols-3 gap-2 text-center">
              <div className="rounded-lg border border-emerald-100 bg-emerald-50 p-2">
                <p className="text-[10px] text-emerald-700">ردیف جدید</p>
                <p className="text-lg font-bold text-emerald-700">{report.new_count.toLocaleString("fa-IR")}</p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-2">
                <p className="text-[10px] text-slate-500">تکراری (نادیده گرفته می‌شود)</p>
                <p className="text-lg font-bold text-slate-600">{report.duplicate_count.toLocaleString("fa-IR")}</p>
              </div>
              <div className="rounded-lg border border-red-100 bg-red-50 p-2">
                <p className="text-[10px] text-red-600">خطادار</p>
                <p className="text-lg font-bold text-red-600">{report.error_count.toLocaleString("fa-IR")}</p>
              </div>
            </div>

            {report.errors.length > 0 && (
              <div className="max-h-32 overflow-y-auto rounded-lg border border-red-100">
                <table className="w-full text-right text-[11px]">
                  <thead className="bg-red-50 text-red-700">
                    <tr>
                      <th className="p-2">سطر</th>
                      <th className="p-2">خطا</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.errors.slice(0, 50).map((item) => (
                      <tr key={item.row} className="border-t border-red-50">
                        <td className="p-2">{item.row.toLocaleString("fa-IR")}</td>
                        <td className="p-2 text-slate-600">{item.error}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {report.project_matches.length > 0 && (
              <div className="max-h-40 overflow-y-auto rounded-lg border border-slate-100">
                <table className="w-full text-right text-[11px]">
                  <thead className="bg-slate-50 text-slate-500">
                    <tr>
                      <th className="p-2">سطر</th>
                      <th className="p-2">نام پروژه</th>
                      <th className="p-2">تطبیق</th>
                      <th className="p-2">پروژه پیشنهادی</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.project_matches.map((match) => (
                      <tr key={`${match.row}-${match.project_name}`} className="border-t border-slate-50">
                        <td className="p-2">{match.row.toLocaleString("fa-IR")}</td>
                        <td className="p-2">{match.project_name}</td>
                        <td className="p-2">
                          <span
                            className={
                              match.confidence === "confident"
                                ? "text-emerald-700"
                                : match.confidence === "suspicious"
                                  ? "text-amber-600"
                                  : "text-slate-400"
                            }
                          >
                            {CONFIDENCE_LABEL[match.confidence]}
                          </span>
                        </td>
                        <td className="p-2 text-slate-600">{match.matched_project_name ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="border-t border-slate-100 px-2 py-1.5 text-[10px] text-slate-400">
                  تطبیق «مطمئن» هنگام ثبت نهایی به‌صورت خودکار اعمال می‌شود؛ «مشکوک» فقط گزارش است و پروژه‌ای متصل نمی‌شود (بعداً از ویرایش رکورد قابل اتصال است).
                </p>
              </div>
            )}

            {error && <p className="text-xs text-red-600">{error}</p>}
            <div className="flex justify-between">
              <Button variant="ghost" onClick={() => setReport(null)} disabled={busy}>
                انتخاب فایل دیگر
              </Button>
              <Button onClick={apply} disabled={busy || report.new_count === 0} title={report.new_count === 0 ? "ردیف جدیدی برای ثبت وجود ندارد" : undefined}>
                {busy ? "در حال ثبت…" : `ثبت نهایی (${report.new_count.toLocaleString("fa-IR")} ردیف)`}
              </Button>
            </div>
          </div>
        )}

        {!report && error && <p className="text-xs text-red-600">{error}</p>}
      </div>
    </Modal>
  );
}
