"use client";

import { useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Modal } from "@/shared/components/ui/Modal";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";

import { formatInt } from "../../volume-reports/lib/format";
import { parseJalaliInput } from "../../volume-reports/lib/jalali";
import { dataLabApi } from "../api/dataLabApi";
import type { UploadItem } from "../types";

const BATCH = 50;

const RESULT: Record<UploadItem["status"], string> = { accepted: "پذیرفته شد", duplicate: "قبلاً وارد شده", rejected: "رد شد" };

/** Company and period are optional: the reader takes them from the file when they are left empty. */
export function UploadDialog({ companies, onClose, onDone }: { companies: string[]; onClose: () => void; onDone: () => void }) {
  const [files, setFiles] = useState<File[]>([]);
  const [company, setCompany] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [progress, setProgress] = useState<number | null>(null);
  const [results, setResults] = useState<UploadItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const busy = progress !== null;

  async function submit() {
    setError(null);
    const period_start = start.trim() ? parseJalaliInput(start) : "";
    const period_end = end.trim() ? parseJalaliInput(end) : "";
    if (period_start === null || period_end === null) return setError("تاریخ را به شکل ۱۴۰۵/۰۸/۰۱ بنویسید.");
    if (Boolean(period_start) !== Boolean(period_end)) return setError("دوره را کامل بدهید: هم شروع و هم پایان.");
    if (period_start && period_end && period_end < period_start) return setError("پایان دوره قبل از شروع آن است.");
    const items: UploadItem[] = [];
    setProgress(0);
    try {
      for (let index = 0; index < files.length; index += BATCH) {
        const batch = files.slice(index, index + BATCH);
        const response = await dataLabApi.upload(batch, { company: company.trim(), period_start, period_end }, (fraction) =>
          setProgress((index + fraction * batch.length) / files.length),
        );
        items.push(...response.items);
        onDone();
      }
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "بارگذاری ناموفق بود."));
    } finally {
      setResults(items.length ? items : null);
      setProgress(null);
    }
  }

  return (
    <Modal isOpen onClose={busy ? () => {} : onClose} title="بارگذاری فایل در آزمایشگاه" maxWidthClassName="max-w-lg">
      <div className="lab-form">
        <label className="lab-field">
          <span>فایل‌ها (xlsx، xlsm، xls، xlsb، pdf)</span>
          <input type="file" multiple accept=".xlsx,.xlsm,.xls,.xlsb,.pdf" disabled={busy}
            onChange={(event) => { setFiles(Array.from(event.target.files ?? [])); setResults(null); setError(null); }} />
        </label>
        <label className="lab-field">
          <span>شرکت (اختیاری — اگر خالی بماند از خود فایل خوانده می‌شود)</span>
          <input list="lab-companies" value={company} disabled={busy} onChange={(event) => setCompany(event.target.value)} />
          <datalist id="lab-companies">{companies.map((name) => <option key={name} value={name} />)}</datalist>
        </label>
        <div className="lab-field-row">
          <label className="lab-field">
            <span>شروع دوره (اختیاری)</span>
            <input dir="ltr" placeholder="۱۴۰۵/۰۸/۰۱" value={start} disabled={busy} onChange={(event) => setStart(event.target.value)} />
          </label>
          <label className="lab-field">
            <span>پایان دوره</span>
            <input dir="ltr" placeholder="۱۴۰۵/۰۸/۰۷" value={end} disabled={busy} onChange={(event) => setEnd(event.target.value)} />
          </label>
        </div>
        {error && <div className="hp-inline-alert" role="alert">{error}</div>}
        {busy && <p className="lab-muted">در حال بارگذاری… {formatInt(Math.round(progress * 100))}٪</p>}
        {results && (
          <ul className="lab-results">
            {results.map((item, index) => (
              <li key={`${item.filename}-${index}`} data-status={item.status}>
                <bdi>{item.filename}</bdi> — {RESULT[item.status]}{item.error ? `: ${item.error}` : ""}
              </li>
            ))}
          </ul>
        )}
        <div className="lab-form__actions">
          <Button variant="secondary" onClick={onClose} disabled={busy}>بستن</Button>
          <Button onClick={submit} disabled={!files.length || Boolean(results)} isLoading={busy}>بارگذاری</Button>
        </div>
      </div>
    </Modal>
  );
}
