"use client";

/** ویرایش دستی یک ردیف در پیش‌نمایش: وصل کردن کد سطح ۴، پذیرش پیشنهاد هوش، شبا/شرح، تأیید تطبیق و ذخیره alias. */

import { useState } from "react";

import { Button } from "@/shared/components/ui/Button";

import { dailyPaymentsApi } from "../api/dailyPaymentsApi";
import { formatRial, toFa } from "../lib/format";
import type { DpRow, ProjectCandidate } from "../types";
import { Dialog, inputClass, labelClass } from "./ui";

interface Props {
  batchId: string;
  row: DpRow;
  onClose: () => void;
  onSaved: () => void;
}

/** پاک‌سازی شبا: حذف فاصله/خط‌تیره و تبدیل ارقام فارسی؛ خالی = پاک کردن مقدار فعلی. */
function cleanSheba(value: string): string | null {
  const cleaned = value.replace(/[\s\u200c\-_.]/g, "").toUpperCase().replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)));
  return cleaned ? cleaned : null;
}

export function RowEditDialog({ batchId, row, onClose, onSaved }: Props) {
  const [level4, setLevel4] = useState(row.level4_code ?? "");
  const [matchedName, setMatchedName] = useState(row.matched_name ?? "");
  const [sheba, setSheba] = useState(row.sheba ?? "");
  const [description, setDescription] = useState(row.description ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [projectCode, setProjectCode] = useState("");
  const [projectBusy, setProjectBusy] = useState(false);
  const [projectInfo, setProjectInfo] = useState<string | null>(null);
  const needsProjectCode = Boolean(row.project_name) && !row.project_code;
  const candidates = row.project_candidates ?? [];

  const cleanedSheba = cleanSheba(sheba) ?? "";
  const shebaValid = !cleanedSheba || /^IR\d{24}$/.test(cleanedSheba);

  async function save(overrides: Record<string, unknown> = {}) {
    setBusy(true);
    setError(null);
    try {
      await dailyPaymentsApi.updateRow(batchId, row.id, {
        level4_code: level4 || null,
        matched_name: matchedName || null,
        sheba: cleanedSheba || null,
        description: description || null,
        ...overrides,
      });
      onSaved();
      onClose();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "ذخیره ناموفق بود");
    } finally {
      setBusy(false);
    }
  }

  async function acceptSuggestion() {
    if (!row.suggested_level4_code) return;
    setBusy(true);
    setError(null);
    try {
      await dailyPaymentsApi.updateRow(batchId, row.id, { accept_suggestion: true, sheba: cleanedSheba || null, description: description || null });
      onSaved();
      onClose();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "پذیرش پیشنهاد ناموفق بود");
    } finally {
      setBusy(false);
    }
  }

  /** ثبت نگاشت «نام پروژه ← کد سطح ۵» (همان endpoint صفحهٔ «کدهای پروژه»)؛ اعمال روی سند با اجرای دوباره. */
  async function registerProject(code: string) {
    setProjectBusy(true);
    setError(null);
    setProjectInfo(null);
    try {
      await dailyPaymentsApi.createProjectCode({ project_name: row.project_name, code: code.trim() });
      setProjectInfo(`نگاشت «${row.project_name}» ← ${code.trim()} ثبت شد. برای اعمال روی سند، «اجرای کامل و ساخت سند» را دوباره بزنید.`);
      onSaved();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "ثبت نگاشت ناموفق بود");
    } finally {
      setProjectBusy(false);
    }
  }

  async function saveAlias() {
    setBusy(true);
    setError(null);
    setInfo(null);
    try {
      const alias = await dailyPaymentsApi.saveAlias(batchId, {
        alias: row.raw_name,
        level4_code: level4,
        person_name: matchedName || row.raw_name,
      });
      setInfo(`نام مستعار «${alias.alias_norm}» ذخیره شد (استفاده‌های بعدی خودکار تطبیق می‌خورند).`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "ذخیره نام مستعار ناموفق بود");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog title={`ویرایش ردیف ${toFa(String(row.row_no))} · ${row.raw_name}`} onClose={onClose} wide>
      <dl className="dp-summary">
        <div>
          <dt>پروژه</dt>
          <dd>
            {row.project_name || "—"}
            {row.project_code && (
              <span className="dp-code" dir="ltr">
                {row.project_code}
              </span>
            )}
          </dd>
        </div>
        <div>
          <dt>تاریخ</dt>
          <dd>
            <bdi dir="ltr">{toFa(row.voucher_date)}</bdi>
          </dd>
        </div>
        <div>
          <dt>مبلغ</dt>
          <dd>{formatRial(row.amount)}</dd>
        </div>
      </dl>

      {row.suggested_name && (
        <div className="dp-callout">
          <span>
            پیشنهاد هوش: <b>{row.suggested_name}</b> (کد {row.suggested_level4_code})
          </span>
          <Button variant="secondary" size="sm" onClick={acceptSuggestion} disabled={busy}>
            پذیرش پیشنهاد
          </Button>
        </div>
      )}

      {needsProjectCode && (
        <section className="dp-section" aria-label="کد پروژه">
          <h3 className="dp-section__title">کد سطح ۵ پروژه «{row.project_name}»</h3>
          <p className="dp-section__hint">
            {candidates.length
              ? "تطبیق خودکار نتوانست یک کد قطعی بدهد. اگر یکی از نامزدها درست است انتخاب کنید؛ نگاشت برای همهٔ آپلودهای بعدی هم ثبت می‌شود."
              : "برای این نام پروژه کدی ثبت یا پیدا نشد. کد سطح ۵ را وارد کنید تا برای آپلودهای بعدی هم استفاده شود."}
          </p>
          {candidates.length > 0 && (
            <ul className="dp-cands">
              {candidates.map((candidate: ProjectCandidate) => (
                <li key={candidate.code} className="dp-cand">
                  <span className="dp-cand__text">
                    <span className="dp-cand__code">{candidate.code}</span>
                    <span className="dp-cand__title">{candidate.title}</span>
                  </span>
                  <Button variant="secondary" size="sm" onClick={() => registerProject(candidate.code)} disabled={projectBusy}>
                    انتخاب
                  </Button>
                </li>
              ))}
            </ul>
          )}
          <div className="dp-inline">
            <div>
              <label className={labelClass} htmlFor="dp-project-manual">کد دلخواه</label>
              <input id="dp-project-manual" dir="ltr" value={projectCode} onChange={(event) => setProjectCode(event.target.value)} className={`${inputClass} text-left`} placeholder="661265" />
            </div>
            <Button size="sm" onClick={() => registerProject(projectCode)} disabled={projectBusy || !projectCode.trim()} isLoading={projectBusy}>
              ثبت کد پروژه
            </Button>
          </div>
          {projectInfo && <p className="dp-note dp-note--ok">{projectInfo}</p>}
        </section>
      )}

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <div>
          <label className={labelClass} htmlFor="dp-level4">کد تفصیلی سطح ۴ (شخص در راهکاران)</label>
          <input id="dp-level4" dir="ltr" value={level4} onChange={(event) => setLevel4(event.target.value)} className={`${inputClass} text-left`} placeholder="مثلاً 251001" />
        </div>
        <div>
          <label className={labelClass} htmlFor="dp-matched">نام رسمی شخص</label>
          <input id="dp-matched" value={matchedName} onChange={(event) => setMatchedName(event.target.value)} className={inputClass} />
        </div>
        <div>
          <label className={labelClass} htmlFor="dp-sheba">شماره شبا (اختیاری — IR + ۲۴ رقم)</label>
          <input id="dp-sheba" dir="ltr" value={sheba} onChange={(event) => setSheba(event.target.value)} className={`${inputClass} text-left ${!shebaValid ? "dp-input--invalid" : ""}`} placeholder="IR..." aria-invalid={!shebaValid} />
          {!shebaValid && <p className="dp-error">قالب شبا معتبر نیست.</p>}
        </div>
        <div>
          <label className={labelClass} htmlFor="dp-desc">شرح دلخواه (خالی = قالب استاندارد سند)</label>
          <input id="dp-desc" value={description} onChange={(event) => setDescription(event.target.value)} className={inputClass} />
        </div>
      </div>

      {error && <p className="dp-note dp-note--error" role="alert">{error}</p>}
      {info && <p className="dp-note dp-note--ok">{info}</p>}

      <div className="dp-dialog__foot">
        <Button size="sm" onClick={() => save({ confirm_match: true })} disabled={busy || !shebaValid} isLoading={busy}>
          ذخیره و تأیید تطبیق
        </Button>
        <Button variant="secondary" size="sm" onClick={() => save()} disabled={busy || !shebaValid}>
          ذخیره بدون تأیید
        </Button>
        <Button variant="ghost" size="sm" onClick={saveAlias} disabled={busy || !level4} title="این نام در آینده خودکار به همین کد وصل می‌شود">
          ذخیره به‌عنوان نام مستعار
        </Button>
      </div>
    </Dialog>
  );
}
