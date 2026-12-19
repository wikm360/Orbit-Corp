"use client";

import { useCallback, useEffect, useState } from "react";
import { Badge } from "@/shared/components/ui/Badge";
import { Button } from "@/shared/components/ui/Button";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";
import { rahkaranSyncApi, type SyncRun, type SyncStatus } from "../api/rahkaranSyncApi";
import {
  RUN_STATUS, backupStampOf, formatBackupStamp, formatDateTime, formatDuration, formatInterval, formatIsoDateJalali, formatRelative,
} from "../lib/rahkaranSyncFormat";

const REFRESH_MS = 60_000;

function Fact({ label, value, sub, children }: { label: string; value?: string; sub?: string; children?: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-gray-100 bg-gray-50/60 p-3">
      <dt className="text-xs text-gray-500">{label}</dt>
      <dd className="mt-1 text-sm font-semibold text-gray-900">{value ?? children}</dd>
      {sub && <dd className="mt-0.5 text-xs text-gray-500">{sub}</dd>}
    </div>
  );
}

function FileName({ name }: { name: string | null }) {
  if (!name) return <span className="text-gray-400">—</span>;
  return <bdi dir="ltr" className="break-all font-mono text-xs font-normal text-gray-600">{name}</bdi>;
}

/** Admin-panel card: where the accounting database snapshot comes from, how fresh it is and when it is checked next. */
export function RahkaranDbPanel() {
  const [status, setStatus] = useState<SyncStatus | null>(null);
  const [runs, setRuns] = useState<SyncRun[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [showRuns, setShowRuns] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    try {
      const [nextStatus, nextRuns] = await Promise.all([rahkaranSyncApi.status(), rahkaranSyncApi.runs(8)]);
      setStatus(nextStatus);
      setRuns(nextRuns);
      setError(null);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "دریافت وضعیت دیتابیس راهکاران ناموفق بود."));
    } finally {
      setNow(Date.now());
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch on mount
    void load();
    const timer = window.setInterval(() => void load(), REFRESH_MS);
    return () => window.clearInterval(timer);
  }, [load]);

  if (!status) {
    return (
      <section className="rounded-2xl border border-gray-200 bg-white p-5" aria-label="دیتابیس حسابداری راهکاران">
        <h2 className="font-semibold text-gray-800">دیتابیس حسابداری راهکاران</h2>
        {error ? <p role="alert" className="mt-3 rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p> : <p className="mt-3 text-sm text-gray-500">در حال دریافت وضعیت…</p>}
      </section>
    );
  }

  const { config, latest_run: latest, latest_successful_restore: restore, latest_successful_check: check } = status;
  const failedNow = latest !== null && latest.status === "failed";
  const health: { label: string; tone: "green" | "gray" | "red" | "yellow" } =
    !config.enabled ? { label: "همگام‌سازی غیرفعال", tone: "gray" }
    : latest === null ? { label: "هنوز بررسی‌ای انجام نشده", tone: "yellow" }
    : status.overdue ? { label: "بررسی دوره‌ای با تأخیر", tone: "red" }
    : failedNow ? { label: "آخرین بررسی ناموفق بود", tone: "red" }
    : latest.status === "running" ? { label: "در حال بررسی", tone: "yellow" }
    : { label: "سالم", tone: "green" };

  const dataStamp = restore?.backup_timestamp ?? backupStampOf(restore?.selected_full);
  const freshness = Object.entries(status.data_as_of).find(([label]) => label.includes("آخرین تاریخ"));

  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-5" aria-labelledby="rahkaran-db-title">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <h2 id="rahkaran-db-title" className="font-semibold text-gray-800">دیتابیس حسابداری راهکاران</h2>
          <Badge tone={health.tone}>{health.label}</Badge>
        </div>
        <Button type="button" variant="ghost" size="sm" onClick={() => void load()} disabled={busy}>به‌روزرسانی وضعیت</Button>
      </div>

      {error && <p role="alert" className="mb-3 rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {status.overdue && (
        <p role="alert" className="mb-3 rounded-xl bg-red-50 p-3 text-sm text-red-700">
          زمان بررسی بعدی گذشته ولی بررسی تازه‌ای ثبت نشده است؛ سرویس <bdi dir="ltr">rahkaran-smb-sync</bdi> ممکن است متوقف شده باشد.
        </p>
      )}
      {failedNow && latest.error_message && (
        <p className="mb-3 rounded-xl bg-red-50 p-3 text-sm text-red-700">آخرین خطا: <bdi dir="ltr" className="break-all">{latest.error_message.slice(0, 300)}</bdi></p>
      )}

      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <Fact label="آخرین دریافت نسخه‌ی جدید" value={formatDateTime(restore?.restored_at)} sub={restore?.restored_at ? formatRelative(restore.restored_at, now) : "تاکنون نسخه‌ای جایگزین نشده"} />
        <Fact label="تاریخ ساخت آخرین نسخه‌ی FULL" value={formatBackupStamp(dataStamp)} sub="زمانی که شرکت از دیتابیس پشتیبان گرفته (ساعت سرور حسابداری)" />
        <Fact label="آخرین سند حسابداری در داده‌ها" value={freshness ? formatIsoDateJalali(freshness[1]) : "—"} sub={freshness ? `از خود دیتابیس راهکاران (${freshness[1]})` : "دیتابیس در دسترس نیست یا هنوز پر نشده"} />
        <Fact label="آخرین بررسی موفق" value={formatDateTime(check?.started_at)} sub={check ? formatRelative(check.started_at, now) : undefined} />
        <Fact label="آخرین تلاش" value={formatDateTime(latest?.started_at)} sub={latest ? `${RUN_STATUS[latest.status]?.label ?? latest.status} · ${formatDuration(latest.duration_ms)}` : undefined} />
        <Fact label="بررسی بعدی (تقریبی)" value={config.enabled ? formatDateTime(status.next_check_at) : "—"} sub={config.enabled && status.next_check_at ? formatRelative(status.next_check_at, now) : undefined} />
      </dl>

      <dl className="mt-3 grid gap-3 sm:grid-cols-2">
        <Fact label="نسخه‌ی فعال">
          <span className="block space-y-1.5">
            <span className="block text-xs font-normal text-gray-500">FULL: <FileName name={restore?.selected_full ?? null} /></span>
            <span className="block text-xs font-normal text-gray-500">DIFF: {restore?.selected_diff ? <FileName name={restore.selected_diff} /> : "بدون DIFF"}</span>
          </span>
        </Fact>
        <Fact label="زمان‌بندی بررسی دوره‌ای">
          <span className="block space-y-1 text-xs font-normal text-gray-600">
            <span className="block">فایل FULL: <b className="text-gray-900">{formatInterval(config.full_interval_seconds)}</b></span>
            <span className="block">فایل DIFF: <b className="text-gray-900">{formatInterval(config.diff_interval_seconds)}</b></span>
            <span className="block">بعد از خطا: <b className="text-gray-900">{formatInterval(Math.min(config.retry_interval_seconds, config.diff_interval_seconds))}</b> تلاش مجدد</span>
            <span className="block">منبع: <bdi dir="ltr" className="font-mono">\\{config.server}\{config.share}\{config.root}</bdi></span>
          </span>
        </Fact>
      </dl>

      <div className="mt-4">
        <Button type="button" variant="ghost" size="sm" aria-expanded={showRuns} onClick={() => setShowRuns((open) => !open)}>
          {showRuns ? "پنهان کردن تاریخچه" : "تاریخچه‌ی بررسی‌ها"}
        </Button>
        {showRuns && (
          <div className="mt-2 overflow-x-auto">
            <table className="w-full text-sm">
              <caption className="sr-only">آخرین بررسی‌های همگام‌سازی دیتابیس راهکاران</caption>
              <thead><tr className="text-xs text-gray-500">
                <th scope="col" className="py-2 text-start font-medium">زمان</th>
                <th scope="col" className="py-2 text-start font-medium">نتیجه</th>
                <th scope="col" className="py-2 text-start font-medium">مدت</th>
                <th scope="col" className="py-2 text-start font-medium">نسخه‌ی انتخابی / خطا</th>
              </tr></thead>
              <tbody>{runs.map((run) => {
                const meta = RUN_STATUS[run.status] ?? { label: run.status, tone: "gray" as const };
                return <tr key={run.id} className="border-t border-gray-100">
                  <td className="py-2 pe-3 whitespace-nowrap">{formatDateTime(run.started_at)}</td>
                  <td className="py-2 pe-3"><Badge tone={meta.tone}>{meta.label}</Badge></td>
                  <td className="py-2 pe-3 whitespace-nowrap text-gray-600">{formatDuration(run.duration_ms)}</td>
                  <td className="py-2 text-xs text-gray-600">{run.status === "failed" && run.error_message ? <bdi dir="ltr" className="break-all text-red-700">{run.error_message.slice(0, 160)}</bdi> : run.selected_full ? <FileName name={run.selected_full} /> : "—"}</td>
                </tr>;
              })}</tbody>
            </table>
            {runs.length === 0 && <p className="py-3 text-sm text-gray-500">هنوز بررسی‌ای ثبت نشده است.</p>}
          </div>
        )}
      </div>
    </section>
  );
}
