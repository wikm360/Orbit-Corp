"use client";

import { Input } from "antd";
import { useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Modal } from "@/shared/components/ui/Modal";
import { useToast } from "@/shared/records/hooks/useToast";
import { toFa } from "@/shared/records/lib/format";

/** Confirm voiding / deleting; the server's refusal (e.g. «already sold») is shown in place. */
export function ConfirmDialog({ title, question, confirmLabel, run, onClose, onDone }: { title: string; question: string; confirmLabel: string; run: () => Promise<unknown>; onClose: () => void; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      await run();
      onDone();
      onClose();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "انجام نشد");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal isOpen onClose={onClose} title={title}>
      <div className="to-delete">
        <p className="to-delete__question">{question}</p>
        {error && <p className="to-dialog__error" role="alert">{error}</p>}
        <div className="to-dialog__footer">
          <Button variant="ghost" onClick={onClose} disabled={busy}>انصراف</Button>
          <Button variant="danger" onClick={confirm} isLoading={busy}>{confirmLabel}</Button>
        </div>
      </div>
    </Modal>
  );
}

/** Bar shown while rows are ticked: put one accounting voucher number on all of them. */
export function DocNumberBar({ count, onApply, onClear }: { count: number; onApply: (docNo: string) => Promise<unknown>; onClear: () => void }) {
  const toast = useToast();
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  async function apply() {
    setBusy(true);
    try {
      await onApply(value.trim());
      setValue("");
      onClear();
    } catch (caught) {
      toast.error(caught, "ثبت شماره سند ناموفق بود");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="to-bulk">
      <span>{toFa(String(count))} ردیف انتخاب شده</span>
      <Input className="com-bulk__input" value={value} maxLength={60} placeholder="شماره سند" aria-label="شماره سند" onChange={(event) => setValue(event.target.value)} onPressEnter={() => value.trim() && void apply()} />
      <Button size="sm" onClick={apply} isLoading={busy} disabled={!value.trim()}>ثبت شماره سند</Button>
      <Button size="sm" variant="ghost" onClick={onClear}>لغو انتخاب</Button>
    </div>
  );
}
