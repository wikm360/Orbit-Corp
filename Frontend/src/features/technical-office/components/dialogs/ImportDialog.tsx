"use client";

/** Excel/CSV import in three steps: pick a file → dry-run report (nothing is written yet) → apply → result. */

import { Tabs } from "antd";
import { FileSpreadsheet } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Modal } from "@/shared/components/ui/Modal";

import { downloadTechnicalOfficeFile, technicalOfficeApi } from "../../api/technicalOfficeApi";
import { useToast } from "@/shared/records/hooks/useToast";
import { toFa } from "../../lib/format";
import type { ImportReport } from "../../types";

const CONFIDENCE_LABEL: Record<string, string> = { confident: "مطمئن", suspicious: "مشکوک", unsure: "نامطمئن" };
const TITLES = { contracts: "ورود قراردادها از اکسل", statements: "ورود صورت‌وضعیت‌ها از اکسل", incomes: "ورود نامه‌های درآمد از اکسل" } as const;

type Kind = keyof typeof TITLES;

function run(kind: Kind, file: File, dryRun: boolean): Promise<ImportReport> {
  return kind === "contracts" ? technicalOfficeApi.importContracts(file, dryRun) : kind === "incomes" ? technicalOfficeApi.importIncomes(file, dryRun) : technicalOfficeApi.importStatements(file, dryRun);
}

const n = (value: number) => toFa(value.toLocaleString("en-US"));

function Counts({ report }: { report: ImportReport }) {
  return (
    <div className="to-import__counts">
      <div data-tone="good"><strong>{n(report.new_count)}</strong><span>ردیف جدید</span></div>
      <div><strong>{n(report.duplicate_count)}</strong><span>تکراری (نادیده)</span></div>
      <div data-tone={report.error_count ? "bad" : undefined}><strong>{n(report.error_count)}</strong><span>خطادار</span></div>
    </div>
  );
}

export function ImportDialog({ kind, onClose, onImported }: { kind: Kind; onClose: () => void; onImported: () => void }) {
  const toast = useToast();
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [report, setReport] = useState<ImportReport | null>(null);
  const [applied, setApplied] = useState<ImportReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function preview(selected: File) {
    setFile(selected);
    setReport(null);
    setError(null);
    setBusy(true);
    try {
      setReport(await run(kind, selected, true));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "خواندن فایل ناموفق بود");
    } finally {
      setBusy(false);
    }
  }

  async function apply() {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      setApplied(await run(kind, file, false));
      toast.success("ورود گروهی انجام شد");
      onImported();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "ثبت نهایی ناموفق بود");
    } finally {
      setBusy(false);
    }
  }

  async function template(format: "csv" | "xlsx") {
    try {
      await downloadTechnicalOfficeFile(`/technical-office/import/template/${kind}?format=${format}`, `template-${kind}.${format}`);
    } catch (caught) {
      toast.error(caught, "دانلود قالب ناموفق بود");
    }
  }

  if (applied) {
    return (
      <Modal isOpen onClose={onClose} title={TITLES[kind]} maxWidthClassName="max-w-xl">
        <div className="to-import">
          <p className="to-import__done">ورود گروهی انجام شد.</p>
          <Counts report={applied} />
          <div className="to-dialog__footer"><Button onClick={onClose}>بستن</Button></div>
        </div>
      </Modal>
    );
  }

  return (
    <Modal isOpen onClose={onClose} title={TITLES[kind]} maxWidthClassName="max-w-3xl">
      <div className="to-import">
        <div className="to-import__drop">
          <FileSpreadsheet className="h-6 w-6" aria-hidden="true" />
          <div>
            <p>{file ? file.name : "فایل CSV یا XLSX را انتخاب کنید"}</p>
            <p className="to-import__hint">ستون‌ها باید با قالب نمونه یکی باشد. تا «ثبت نهایی» هیچ ردیفی نوشته نمی‌شود.</p>
          </div>
          <input ref={inputRef} type="file" hidden accept=".csv,.xlsx,.xls,.xlsm,text/csv,application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" aria-label="انتخاب فایل" onChange={(event) => { const picked = event.target.files?.[0]; if (picked) void preview(picked); }} />
          <Button variant="secondary" onClick={() => inputRef.current?.click()} disabled={busy}>{file ? "فایل دیگر" : "انتخاب فایل"}</Button>
        </div>
        <p className="to-import__templates">
          قالب نمونه:
          <button type="button" className="to-link" onClick={() => void template("xlsx")}>XLSX</button>
          <button type="button" className="to-link" onClick={() => void template("csv")}>CSV</button>
        </p>

        {busy && !report && <p className="to-import__status">در حال بررسی فایل…</p>}
        {error && <p className="to-dialog__error" role="alert">{error}</p>}

        {report && (
          <>
            <Counts report={report} />
            {(report.errors.length > 0 || report.project_matches.length > 0) && (
              <Tabs
                size="small"
                items={[
                  ...(report.errors.length > 0
                    ? [{
                        key: "errors",
                        label: `خطاها (${n(report.error_count)})`,
                        children: (
                          <div className="to-import__table">
                            <table>
                              <thead><tr><th>سطر</th><th>خطا</th></tr></thead>
                              <tbody>{report.errors.slice(0, 100).map((item) => <tr key={item.row}><td>{n(item.row)}</td><td>{item.error}</td></tr>)}</tbody>
                            </table>
                          </div>
                        ),
                      }]
                    : []),
                  ...(report.project_matches.length > 0
                    ? [{
                        key: "matches",
                        label: `تطبیق پروژه (${n(report.project_matches.length)})`,
                        children: (
                          <div className="to-import__table">
                            <table>
                              <thead><tr><th>سطر</th><th>نام پروژه</th><th>تطبیق</th><th>پروژهٔ پیشنهادی</th></tr></thead>
                              <tbody>
                                {report.project_matches.map((match) => (
                                  <tr key={`${match.row}-${match.project_name}`}>
                                    <td>{n(match.row)}</td>
                                    <td>{match.project_name}</td>
                                    <td data-confidence={match.confidence}>{CONFIDENCE_LABEL[match.confidence]}</td>
                                    <td>{match.matched_project_name ?? "—"}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                            <p className="to-import__hint">تطبیق «مطمئن» هنگام ثبت نهایی خودکار اعمال می‌شود؛ «مشکوک» فقط گزارش است.</p>
                          </div>
                        ),
                      }]
                    : []),
                ]}
              />
            )}
            <div className="to-dialog__footer">
              <Button variant="ghost" onClick={onClose} disabled={busy}>انصراف</Button>
              <Button onClick={apply} isLoading={busy} disabled={report.new_count === 0} title={report.new_count === 0 ? "ردیف جدیدی برای ثبت وجود ندارد" : undefined}>
                ثبت نهایی ({n(report.new_count)} ردیف)
              </Button>
            </div>
          </>
        )}
      </div>
    </Modal>
  );
}
