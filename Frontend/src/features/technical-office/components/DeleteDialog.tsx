"use client";

/** Deletion confirm dialog that spells out the cascading dependencies before the destructive action. */

import { ReactNode, useState } from "react";

import { technicalOfficeApi } from "../api/technicalOfficeApi";
import { Button, Modal } from "./ui";
import { toFa } from "../lib/format";

export function DeleteDialog({
  kind,
  target,
  onClose,
  onDeleted,
}: {
  kind: "contract" | "statement" | "income";
  target: { id: string; label: string };
  onClose: () => void;
  onDeleted: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dependencies, setDependencies] = useState<string | null>(null);

  const warnings: Record<string, string> = {
    contract: "با حذف این قرارداد، همهٔ صورت‌وضعیت‌ها و ثبت‌های درآمد آن نیز حذف می‌شود. این عمل بازگشت‌پذیر نیست.",
    statement: "با حذف این صورت‌وضعیت، ثبت‌های درآمد آن نیز حذف می‌شود. این عمل بازگشت‌پذیر نیست.",
    income: "این ثبت درآمد حذف خواهد شد. این عمل بازگشت‌پذیر نیست.",
  };

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      if (kind === "contract") {
        const detail = await technicalOfficeApi.getContract(target.id);
        const count = detail.statement_count;
        if (count > 0) setDependencies(`این قرارداد ${toFa(count.toLocaleString("en-US"))} صورت‌وضعیت دارد.`);
        await technicalOfficeApi.deleteContract(target.id);
      } else if (kind === "statement") {
        const incomes = await technicalOfficeApi.listStatementIncomes(target.id);
        if (incomes.length > 0) setDependencies(`این صورت‌وضعیت ${toFa(incomes.length.toLocaleString("en-US"))} ثبت درآمد دارد.`);
        await technicalOfficeApi.deleteStatement(target.id);
      } else {
        await technicalOfficeApi.deleteIncome(target.id);
      }
      onDeleted();
      onClose();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "حذف ناموفق بود");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="تایید حذف" onClose={onClose}>
      <div className="space-y-3 text-sm">
        <p className="text-slate-700">
          «{target.label}» حذف شود؟
        </p>
        <p className="rounded-lg border border-red-100 bg-red-50 p-3 text-xs leading-5 text-red-700">{dependencies ?? warnings[kind]}</p>
        {error && <p className="text-xs text-red-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <Button variant="soft" onClick={onClose} disabled={busy}>
            انصراف
          </Button>
          <Button variant="danger" onClick={confirm} disabled={busy}>
            {busy ? "در حال حذف…" : "حذف"}
          </Button>
        </div>
      </div>
    </Modal>
  );
}

/** Small row-action link button (نمایش جزئیات / ویرایش / حذف…). */
export function RowAction({ children, onClick, tone = "default" }: { children: ReactNode; onClick: () => void; tone?: "default" | "danger" }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={
        tone === "danger"
          ? "rounded-md px-1.5 py-1 text-[11px] text-red-600 transition hover:bg-red-50"
          : "rounded-md px-1.5 py-1 text-[11px] text-teal-700 transition hover:bg-teal-50"
      }
    >
      {children}
    </button>
  );
}
