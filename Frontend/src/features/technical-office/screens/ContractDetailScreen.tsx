"use client";

/** جزئیات قرارداد — سرتیتر، پیشرفت مالی و سه تب: صورت‌وضعیت‌ها (با نامه‌های هر کدام)، نامه‌های درآمد و مشخصات. */

import { Tabs } from "antd";
import { Pencil } from "lucide-react";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/shared/components/ui/Button";

import { technicalOfficeApi } from "../api/technicalOfficeApi";
import { ContractFormDialog } from "../components/dialogs/ContractFormDialog";
import { DeleteDialog } from "../components/dialogs/DeleteDialog";
import { IncomesTable } from "../components/IncomesTable";
import { ContractStatusTag, KpiStrip } from "../components/kit";
import { PageTitle } from "../components/PageTitle";
import { StatementsTable } from "../components/StatementsTable";
import { useRemoteList } from "@/shared/records/hooks/useRemoteList";
import { formatRialSummary, formatJalaliDate, formatNumber, toFa } from "../lib/format";
import type { ContractDetail, IncomeSummary, IncomeTypeSummary, Statement } from "../types";

interface DetailData {
  contract: ContractDetail;
  income: IncomeSummary;
  statements: Statement[];
}

const dash = (value: string | number | null | undefined) => (value === null || value === undefined || value === "" ? "—" : String(value));

export function ContractDetailScreen() {
  const { id: contractId } = useParams<{ id: string }>();
  const router = useRouter();
  const [revision, setRevision] = useState(0);
  const { data, loading, error, reload } = useRemoteList<DetailData>(async () => {
    const [contract, incomePage, statements] = await Promise.all([
      technicalOfficeApi.getContract(contractId),
      // The global list's summary also carries the per-statement-type split the headline figures show.
      technicalOfficeApi.listIncomes({ contract_id: contractId, limit: 1 }),
      technicalOfficeApi.listContractStatements(contractId),
    ]);
    const income = incomePage.summary ?? (await technicalOfficeApi.contractIncomeSummary(contractId));
    return { contract, income, statements };
  }, `${contractId}:${revision}`);
  const [editOpen, setEditOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);

  // Child tables edit statements/letters; refresh the headline figures too.
  const changed = () => setRevision((value) => value + 1);

  if (loading && !data) return <p className="to-page__loading">در حال بارگذاری…</p>;
  if (error || !data) {
    return (
      <div className="to-empty">
        <p className="to-empty__title" data-tone="error">{error ?? "قرارداد پیدا نشد"}</p>
        <Button variant="secondary" size="sm" onClick={() => (error ? void reload() : router.push("/technical-office/contracts"))}>{error ? "تلاش دوباره" : "بازگشت به قراردادها"}</Button>
      </div>
    );
  }

  const { contract, income, statements } = data;
  const contractAmount = Number(contract.amount) || 0;
  // Progress against the contract amount counts the base «وضعیت» statements; تعدیل/مابه‌التفاوت are adjustments on top.
  const baseTotal = statements.filter((statement) => statement.type === "وضعیت").reduce((sum, statement) => sum + (Number(statement.amount) || 0), 0);
  const progress = contractAmount > 0 ? baseTotal / contractAmount : null;
  const over = progress !== null && progress > 1;
  const amount = formatRialSummary(contract.amount);
  const finalGross = formatRialSummary(contract.final_gross_total);
  const finalNet = formatRialSummary(contract.final_net_total);
  const receivable = formatRialSummary(income.net_receivable_total);

  // Per statement type (وضعیت / تعدیل / مابه‌التفاوت) rows under the headline figures.
  const TYPES = ["وضعیت", "تعدیل", "مابه‌التفاوت"] as const;
  const statementsByType = TYPES.map((type) => {
    const rows = statements.filter((statement) => statement.type === type);
    return { type, count: rows.length, amount: rows.reduce((sum, statement) => sum + (Number(statement.amount) || 0), 0) };
  });
  const incomeByType = (value: (row: IncomeTypeSummary) => string, title?: (row: IncomeTypeSummary) => string) =>
    TYPES.map((type) => {
      const row = income.by_type?.find((item) => item.type === type);
      return { label: type, value: row ? value(row) : "—", title: row ? title?.(row) : undefined };
    });

  return (
    <div className="to-page">
      <PageTitle
        title={<span className="to-title-row">{contract.display_name}<ContractStatusTag status={contract.status} /></span>}
        description={<span dir="ltr" className="to-title-meta">{contract.contract_no} · {contract.contractor_company}{contract.contract_date ? ` · ${toFa(contract.contract_date)}` : ""}</span>}
        crumbs={[{ label: "دفتر فنی", href: "/technical-office/contracts" }, { label: "قراردادها", href: "/technical-office/contracts" }, { label: contract.display_name }]}
        actions={<Button variant="secondary" onClick={() => setEditOpen(true)}><Pencil className="h-4 w-4" aria-hidden="true" />ویرایش قرارداد</Button>}
      />

      <KpiStrip
        items={[
          { label: "مبلغ قرارداد", value: amount.display, title: amount.full },
          {
            label: "صورت‌وضعیت‌ها",
            value: toFa(String(contract.statement_count)),
            hint: progress !== null ? `«وضعیت»: ${toFa(Math.round(progress * 100).toString())}٪ مبلغ قرارداد` : undefined,
            tone: over ? "warn" : "default",
            breakdown: statementsByType.map((row) => ({ label: `${row.type} (${toFa(String(row.count))})`, value: formatRialSummary(row.amount).display, title: formatRialSummary(row.amount).full })),
          },
          { label: "ناخالص قطعی‌ها", value: finalGross.display, title: finalGross.full, breakdown: incomeByType((row) => formatRialSummary(row.final_gross_total ?? "0").display, (row) => formatRialSummary(row.final_gross_total ?? "0").full) },
          { label: "خالص بستانکاری قطعی", value: finalNet.display, title: finalNet.full, tone: "good", breakdown: incomeByType((row) => formatRialSummary(row.final_net_receivable_total).display, (row) => formatRialSummary(row.final_net_receivable_total).full) },
          { label: "نامه‌های درآمد", value: toFa(String(income.total_count)), hint: `${toFa(String(income.draft_count))} پیش‌نویس · جمع بستانکاری ${receivable.display}`, tone: income.draft_count > 0 ? "warn" : "default", breakdown: incomeByType((row) => `${toFa(String(row.total_count))}${row.draft_count ? ` (${toFa(String(row.draft_count))} پیش‌نویس)` : ""}`) },
        ]}
      />
      {progress !== null && (
        <div className="to-progress" role="img" aria-label={`صورت‌وضعیت‌های «وضعیت» ${toFa(Math.round(progress * 100).toString())} درصد مبلغ قرارداد`} data-over={over || undefined}>
          <span style={{ width: `${Math.min(100, progress * 100)}%` }} />
          {over && <p>مجموع صورت‌وضعیت‌های «وضعیت» از مبلغ قرارداد بیشتر شده؛ الحاقیهٔ قرارداد را بررسی کنید.</p>}
        </div>
      )}

      <Tabs
        className="to-tabs"
        items={[
          { key: "statements", label: `صورت‌وضعیت‌ها (${toFa(String(contract.statement_count))})`, children: <StatementsTable fixed={{ contract_id: contract.id }} embedded onChanged={changed} /> },
          { key: "incomes", label: `نامه‌های درآمد (${toFa(String(income.total_count))})`, children: <IncomesTable fixed={{ contract_id: contract.id }} embedded onChanged={changed} /> },
          {
            key: "info",
            label: "مشخصات",
            children: (
              <dl className="to-facts">
                {[
                  ["نام پروژه", contract.project_name],
                  ["عنوان کامل", contract.name],
                  ["شمارهٔ قرارداد", contract.contract_no],
                  ["پیمانکار", contract.contractor_company],
                  ["کارفرما", contract.employer],
                  ["دستگاه نظارت", contract.supervisor],
                  ["استان", contract.province],
                  ["رشته کار", contract.discipline],
                  ["زمینه اجرایی", contract.executive_field],
                  ["تاریخ قرارداد", contract.contract_date ? toFa(contract.contract_date) : null],
                  ["مدت پیمان", contract.duration_months != null ? `${toFa(String(contract.duration_months))} ماه` : null],
                  ["کد طرح", contract.plan_code],
                  ["مبلغ قرارداد", contract.amount ? `${formatNumber(contract.amount)} ریال` : null],
                  ["ثبت در سامانه", formatJalaliDate(contract.created_at)],
                ].map(([label, value]) => (
                  <div key={label} className="to-facts__row"><dt>{label}</dt><dd>{dash(value)}</dd></div>
                ))}
                <div className="to-facts__danger"><Button variant="danger" size="sm" onClick={() => setDeleteOpen(true)}>حذف قرارداد</Button></div>
              </dl>
            ),
          },
        ]}
      />

      {editOpen && <ContractFormDialog contract={contract} onClose={() => setEditOpen(false)} onSaved={() => { void reload(); }} />}
      {deleteOpen && <DeleteDialog kind="contract" target={{ id: contract.id, label: contract.display_name }} onClose={() => setDeleteOpen(false)} onDeleted={() => router.push("/technical-office/contracts")} />}
    </div>
  );
}
