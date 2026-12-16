"use client";

import type { FormEvent, ReactNode } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Modal } from "@/shared/components/ui/Modal";

/** Shared shell of the form dialogs: title, scrollable body, sticky footer with the two standard buttons. */
export function FormDialog({ title, onClose, onSubmit, saving, error, width = "max-w-3xl", submitLabel = "ذخیره", children, side }: { title: string; onClose: () => void; onSubmit: (event: FormEvent) => void; saving: boolean; error?: string | null; width?: string; submitLabel?: string; children: ReactNode; side?: ReactNode }) {
  return (
    <Modal isOpen onClose={onClose} title={title} maxWidthClassName={width}>
      <form onSubmit={onSubmit} className="to-dialog" noValidate>
        <div className={side ? "to-dialog__body to-dialog__body--split" : "to-dialog__body"}>
          <div className="to-dialog__main">{children}</div>
          {side && <aside className="to-dialog__side">{side}</aside>}
        </div>
        {error && <p className="to-dialog__error" role="alert">{error}</p>}
        <div className="to-dialog__footer">
          <Button variant="ghost" onClick={onClose} disabled={saving}>انصراف</Button>
          <Button type="submit" isLoading={saving}>{submitLabel}</Button>
        </div>
      </form>
    </Modal>
  );
}
