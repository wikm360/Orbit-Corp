"use client";

/** یک فایل: همه‌ی شیت‌ها (مخفی‌ها هم)، وضعیت خواندن و تطبیق جمع هرکدام. */

import { App, Popconfirm } from "antd";
import type { ColumnsType } from "antd/es/table";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { DataTable } from "@/shared/components/DataTable";
import { PageCard } from "@/shared/components/PageCard";
import { PageHeader } from "@/shared/components/PageHeader";
import { Button } from "@/shared/components/ui/Button";
import { Modal } from "@/shared/components/ui/Modal";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";

import { formatInt, formatQuantity } from "../../volume-reports/lib/format";
import { jalaliInputFromIso, parseJalaliInput } from "../../volume-reports/lib/jalali";
import { dataLabApi } from "../api/dataLabApi";
import { CoverageBar, Crumbs, ErrorNote, LabGate, Pill } from "../components/LabFrame";
import { useLoad } from "../hooks/useLoad";
import { BLOCK_STATUS, CHECK_STATUS, coverageRatio, FILE_STATUS, formatPeriod, SHEET_KIND } from "../lib/labels";
import type { FileDetail, LabSheet } from "../types";

export function LabFileScreen({ fileId }: { fileId: string }) {
  return <LabGate>{(status) => <FileView fileId={fileId} canAnalyze={status.can_analyze} />}</LabGate>;
}

function FileView({ fileId, canAnalyze }: { fileId: string; canAnalyze: boolean }) {
  const router = useRouter();
  const { message } = App.useApp();
  const [editing, setEditing] = useState(false);
  const file = useLoad(() => dataLabApi.file(fileId), `file:${fileId}`, (data) => data.status === "queued" || data.status === "processing");
  const data = file.data;

  async function act(run: () => Promise<unknown>, done: string, after: () => void) {
    try {
      await run();
      message.success(done);
      after();
    } catch (error) {
      message.error(friendlyErrorMessage(error));
    }
  }

  const columns: ColumnsType<LabSheet> = [
    {
      title: "شیت",
      render: (_, sheet) => (
        <span>
          <Link className="lab-link" href={`/data-lab/sheets/${sheet.id}`}><bdi>{sheet.name}</bdi></Link>
          {sheet.visibility !== "visible" && <span className="lab-tag">مخفی</span>}
          {sheet.basis === "planned" && <span className="lab-tag">برنامه</span>}
          {sheet.warnings.length > 0 && <span className="lab-tag" title={sheet.warnings.map((item) => item.detail).join("\n")}>{formatInt(sheet.warnings.length)} هشدار</span>}
        </span>
      ),
    },
    { title: "نوع", width: 130, render: (_, sheet) => SHEET_KIND[sheet.kind] ?? sheet.kind },
    { title: "پروژه", width: 180, render: (_, sheet) => sheet.project ?? <span className="lab-muted">—</span> },
    { title: "وضعیت", width: 120, render: (_, sheet) => <span title={sheet.reason ?? undefined}><Pill value={BLOCK_STATUS[sheet.status]} /></span> },
    {
      title: "تطبیق جمع",
      width: 160,
      render: (_, sheet) => sheet.reconciliation
        ? <span title={sheet.reconciliation.reason ?? undefined}><Pill value={CHECK_STATUS[sheet.reconciliation.status]} /></span>
        : <span className="lab-muted">—</span>,
    },
    {
      title: "جمع محاسبه‌شده (ریال)",
      width: 160,
      render: (_, sheet) => <span className="lab-num">{sheet.reconciliation ? formatQuantity(sheet.reconciliation.computed, 0) : "—"}</span>,
    },
    { title: "پوشش", width: 140, render: (_, sheet) => <CoverageBar value={coverageRatio(sheet.coverage)} /> },
  ];

  return (
    <div className="lab-page">
      <PageHeader
        breadcrumb={<Crumbs items={[{ label: "آزمایشگاه", href: "/data-lab" }, { label: "فایل" }]} />}
        title={<bdi>{data?.filename ?? "…"}</bdi>}
        description={data ? `${data.company ?? "بدون شرکت"} — ${formatPeriod(data.period_start, data.period_end)}` : undefined}
        actions={data && (
          <>
            <Pill value={FILE_STATUS[data.status]} />
            {canAnalyze && (
              <>
                <Button variant="secondary" onClick={() => setEditing(true)}>شرکت و دوره</Button>
                <Button variant="secondary" disabled={data.status === "queued" || data.status === "processing"}
                  onClick={() => act(() => dataLabApi.reprocess(fileId), "فایل دوباره به صف رفت.", file.reload)}>خواندن دوباره</Button>
                <Popconfirm title="حذف فایل و همه‌ی داده‌های استخراج‌شده‌ی آن؟" okText="حذف" cancelText="انصراف"
                  onConfirm={() => act(() => dataLabApi.remove(fileId), "فایل حذف شد.", () => router.replace("/data-lab?tab=files"))}>
                  <Button variant="danger">حذف</Button>
                </Popconfirm>
              </>
            )}
          </>
        )}
      />

      {file.error && <ErrorNote message={file.error} onRetry={file.reload} />}
      {data?.error && <ErrorNote message={data.error} />}

      <PageCard title={data ? `${formatInt(data.sheets.length)} شیت` : "شیت‌ها"}>
        <DataTable<LabSheet> rowKey="id" columns={columns} dataSource={data?.sheets ?? []} loading={!data && !file.error} scroll={{ x: 1100 }} />
      </PageCard>

      {editing && data && (
        <IdentityDialog file={data} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); file.reload(); }} />
      )}
    </div>
  );
}

/** A value saved here is kept when the file is read again. */
function IdentityDialog({ file, onClose, onSaved }: { file: FileDetail; onClose: () => void; onSaved: () => void }) {
  const [company, setCompany] = useState(file.company ?? "");
  const [start, setStart] = useState(file.period_start ? jalaliInputFromIso(file.period_start) : "");
  const [end, setEnd] = useState(file.period_end ? jalaliInputFromIso(file.period_end) : "");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const companies = useLoad(() => dataLabApi.companies(), "companies");

  async function save() {
    const body: { company?: string; period_start?: string; period_end?: string } = {};
    if (company.trim() && company.trim() !== file.company) body.company = company.trim();
    if (start.trim() || end.trim()) {
      const from = parseJalaliInput(start);
      const to = parseJalaliInput(end);
      if (!from || !to || to < from) return setError("هر دو تاریخ دوره را به‌ترتیب و به شکل ۱۴۰۵/۰۸/۰۱ بنویسید.");
      if (from !== file.period_start || to !== file.period_end) Object.assign(body, { period_start: from, period_end: to });
    }
    if (!Object.keys(body).length) return onClose();
    setSaving(true);
    try {
      await dataLabApi.updateFile(file.id, body);
      onSaved();
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "ذخیره نشد."));
      setSaving(false);
    }
  }

  return (
    <Modal isOpen onClose={onClose} title="شرکت و دوره‌ی فایل">
      <div className="lab-form">
        <label className="lab-field">
          <span>شرکت</span>
          <input list="lab-file-companies" value={company} onChange={(event) => setCompany(event.target.value)} />
          <datalist id="lab-file-companies">{(companies.data ?? []).map((item) => <option key={item.id} value={item.name} />)}</datalist>
        </label>
        <div className="lab-field-row">
          <label className="lab-field"><span>شروع دوره</span><input dir="ltr" value={start} onChange={(event) => setStart(event.target.value)} /></label>
          <label className="lab-field"><span>پایان دوره</span><input dir="ltr" value={end} onChange={(event) => setEnd(event.target.value)} /></label>
        </div>
        {error && <div className="hp-inline-alert" role="alert">{error}</div>}
        <div className="lab-form__actions">
          <Button variant="secondary" onClick={onClose}>انصراف</Button>
          <Button onClick={save} isLoading={saving}>ذخیره</Button>
        </div>
      </div>
    </Modal>
  );
}
