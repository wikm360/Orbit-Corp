"use client";

/** کالاها و طرف‌حساب‌ها — the two pick lists behind the forms. */

import { Input, Table, Tabs } from "antd";
import { Plus } from "lucide-react";
import { useState, type FormEvent } from "react";

import { PageHeader } from "@/shared/components/PageHeader";
import { Button } from "@/shared/components/ui/Button";
import { Modal } from "@/shared/components/ui/Modal";
import { Field } from "@/shared/records/form/FormField";

import { commerceApi } from "../api/commerceApi";
import { ConfirmDialog } from "../components/dialogs";
import { useBasics, useCanWrite } from "../hooks/useCommerce";

type Kind = "product" | "party";
interface Item {
  id: string;
  name: string;
  used: boolean;
  unit?: string;
}

const LABEL: Record<Kind, string> = { product: "کالا", party: "طرف‌حساب" };

function EditDialog({ kind, item, onClose, onSaved }: { kind: Kind; item?: Item; onClose: () => void; onSaved: () => void }) {
  const [name, setName] = useState(item?.name ?? "");
  const [unit, setUnit] = useState(item?.unit ?? "کیلو");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!name.trim() || (kind === "product" && !unit.trim())) return setError("نام و واحد را وارد کنید");
    setSaving(true);
    setError(null);
    try {
      if (kind === "product") await commerceApi.saveProduct({ name, unit }, item?.id);
      else await commerceApi.saveParty({ name }, item?.id);
      onSaved();
      onClose();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "ثبت ناموفق بود");
    } finally {
      setSaving(false);
    }
  }
  return (
    <Modal isOpen onClose={onClose} title={`${item ? "ویرایش" : "افزودن"} ${LABEL[kind]}`}>
      <form onSubmit={submit} noValidate>
        <div className="to-form-grid">
          <Field label="نام" htmlFor="b-name" required className="to-field--wide">
            <Input id="b-name" autoFocus value={name} maxLength={300} onChange={(event) => setName(event.target.value)} />
          </Field>
          {kind === "product" && (
            <Field label="واحد" htmlFor="b-unit" required>
              <Input id="b-unit" value={unit} maxLength={30} onChange={(event) => setUnit(event.target.value)} />
            </Field>
          )}
        </div>
        {error && <p className="to-dialog__error" role="alert">{error}</p>}
        <div className="to-dialog__footer">
          <Button variant="ghost" onClick={onClose} disabled={saving}>انصراف</Button>
          <Button type="submit" isLoading={saving}>ذخیره</Button>
        </div>
      </form>
    </Modal>
  );
}

export function BasicsScreen() {
  const canWrite = useCanWrite();
  const { products, parties, loading, error, reload } = useBasics();
  const [editing, setEditing] = useState<{ kind: Kind; item?: Item } | null>(null);
  const [deleting, setDeleting] = useState<{ kind: Kind; item: Item } | null>(null);

  const table = (kind: Kind, items: Item[]) => (
    <div className="to-block">
      {canWrite && (
        <div className="to-toolbar__row">
          <span className="to-toolbar__spacer" />
          <Button onClick={() => setEditing({ kind })}><Plus className="h-4 w-4" aria-hidden="true" />{LABEL[kind]} جدید</Button>
        </div>
      )}
      <div className="to-table">
        <Table<Item>
          rowKey="id"
          loading={loading}
          dataSource={items}
          pagination={items.length > 50 ? { pageSize: 50, size: "small" } : false}
          locale={{ emptyText: <div className="to-empty"><p className="to-empty__title">{error ?? "موردی ثبت نشده است."}</p></div> }}
          columns={[
            { title: "نام", dataIndex: "name" },
            ...(kind === "product" ? [{ title: "واحد", dataIndex: "unit" }] : []),
            {
              title: "",
              key: "actions",
              align: "left" as const,
              render: (_: unknown, item: Item) =>
                canWrite && (
                  <span className="to-inline-actions">
                    <button type="button" className="to-link" onClick={() => setEditing({ kind, item })}>ویرایش</button>
                    {!item.used && <button type="button" className="to-link" onClick={() => setDeleting({ kind, item })}>حذف</button>}
                  </span>
                ),
            },
          ]}
        />
      </div>
    </div>
  );

  return (
    <div className="to-page">
      <PageHeader title="کالاها و طرف‌حساب‌ها" description="فروشنده‌ها و خریدارها یک فهرست مشترک دارند. موردی که در خرید یا فروش استفاده شده حذف نمی‌شود." />
      <Tabs
        className="to-tabs"
        items={[
          { key: "products", label: "کالاها", children: table("product", products) },
          { key: "parties", label: "طرف‌حساب‌ها", children: table("party", parties) },
        ]}
      />
      {editing && <EditDialog kind={editing.kind} item={editing.item} onClose={() => setEditing(null)} onSaved={() => void reload()} />}
      {deleting && (
        <ConfirmDialog
          title={`حذف ${LABEL[deleting.kind]}`}
          question={`«${deleting.item.name}» حذف شود؟`}
          confirmLabel="حذف"
          run={() => (deleting.kind === "product" ? commerceApi.deleteProduct(deleting.item.id) : commerceApi.deleteParty(deleting.item.id))}
          onClose={() => setDeleting(null)}
          onDone={() => void reload()}
        />
      )}
    </div>
  );
}
