"use client";

/** Deletion confirm: the cascading impact is fetched and shown BEFORE the user decides. */

import { Checkbox } from "antd";
import { useEffect, useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Modal } from "@/shared/components/ui/Modal";

import { technicalOfficeApi } from "../../api/technicalOfficeApi";
import { useToast } from "@/shared/records/hooks/useToast";
import { toFa } from "../../lib/format";

type Kind = "contract" | "statement" | "income";

async function loadImpact(kind: Kind, id: string): Promise<string[]> {
  if (kind === "contract") {
    const [detail, incomes] = await Promise.all([technicalOfficeApi.getContract(id), technicalOfficeApi.contractIncomeSummary(id)]);
    return [
      ...(detail.statement_count > 0 ? [`${toFa(String(detail.statement_count))} صورت‌وضعیت`] : []),
      ...(incomes.total_count > 0 ? [`${toFa(String(incomes.total_count))} نامهٔ درآمد`] : []),
    ];
  }
  if (kind === "statement") {
    const incomes = await technicalOfficeApi.listStatementIncomes(id);
    return incomes.length > 0 ? [`${toFa(String(incomes.length))} نامهٔ درآمد`] : [];
  }
  return [];
}

export function DeleteDialog({ kind, target, onClose, onDeleted }: { kind: Kind; target: { id: string; label: string }; onClose: () => void; onDeleted: () => void }) {
  const toast = useToast();
  const [impact, setImpact] = useState<string[] | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [acknowledged, setAcknowledged] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    loadImpact(kind, target.id)
      .then((value) => live && setImpact(value))
      .catch(() => live && setLoadError(true));
    return () => {
      live = false;
    };
  }, [kind, target.id]);

  const hasDependents = (impact?.length ?? 0) > 0;
  const ready = impact !== null && (!hasDependents || acknowledged);

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      if (kind === "contract") await technicalOfficeApi.deleteContract(target.id);
      else if (kind === "statement") await technicalOfficeApi.deleteStatement(target.id);
      else await technicalOfficeApi.deleteIncome(target.id);
      toast.success("حذف شد");
      onDeleted();
      onClose();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "حذف ناموفق بود");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal isOpen onClose={onClose} title="حذف" maxWidthClassName="max-w-md">
      <div className="to-delete">
        <p className="to-delete__question">«{target.label}» حذف شود؟</p>
        {loadError ? (
          <p className="to-delete__box" data-tone="warn">بررسی وابستگی‌ها ممکن نشد؛ حذف ممکن است موارد مرتبط را هم پاک کند.</p>
        ) : impact === null ? (
          <p className="to-delete__box">در حال بررسی موارد وابسته…</p>
        ) : hasDependents ? (
          <div className="to-delete__box" data-tone="danger">
            <p>با حذف، این موارد هم برای همیشه پاک می‌شوند:</p>
            <ul>{impact.map((item) => <li key={item}>{item}</li>)}</ul>
          </div>
        ) : (
          <p className="to-delete__box">مورد وابسته‌ای ندارد. این کار بازگشت‌پذیر نیست.</p>
        )}
        {hasDependents && (
          <Checkbox checked={acknowledged} onChange={(event) => setAcknowledged(event.target.checked)}>می‌دانم؛ همه را حذف کن</Checkbox>
        )}
        {error && <p className="to-dialog__error" role="alert">{error}</p>}
        <div className="to-dialog__footer">
          <Button variant="ghost" onClick={onClose} disabled={busy}>انصراف</Button>
          <Button variant="danger" onClick={confirm} isLoading={busy} disabled={!ready && !loadError}>حذف</Button>
        </div>
      </div>
    </Modal>
  );
}
