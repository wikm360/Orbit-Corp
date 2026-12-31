"use client";

/** کاردکس: every receipt and issue of one product with the running balance. */

import { Drawer, Spin } from "antd";

import { useRemoteList } from "@/shared/records/hooks/useRemoteList";
import { formatNumber, toFa } from "@/shared/records/lib/format";

import { commerceApi } from "../api/commerceApi";

export function LedgerDrawer({ productId, onClose }: { productId: string; onClose: () => void }) {
  const { data, loading, error } = useRemoteList(() => commerceApi.ledger(productId), productId);
  return (
    <Drawer open onClose={onClose} size="min(760px, 100vw)" title={data ? `کاردکس ${data.product.name} (${data.product.unit})` : "کاردکس"}>
      {error ? (
        <p className="to-dialog__error" role="alert">{error}</p>
      ) : loading && !data ? (
        <Spin />
      ) : data && data.entries.length === 0 ? (
        <p className="to-muted">هنوز گردشی ثبت نشده است.</p>
      ) : (
        <div className="com-lots__scroll">
          <table className="com-ledger">
            <thead>
              <tr><th>تاریخ</th><th>شرح</th><th>ورود</th><th>خروج</th><th>مانده</th><th>فی (ریال)</th><th>شماره سند</th></tr>
            </thead>
            <tbody>
              {data?.entries.map((entry) => (
                <tr key={`${entry.kind}-${entry.id}`} data-kind={entry.kind}>
                  <td>{toFa(entry.date)}</td>
                  <td>{entry.kind === "production" ? "تولید خودمان" : `${entry.kind === "purchase" ? "خرید از" : "فروش به"} ${entry.party_name}`}</td>
                  <td>{entry.kind !== "sale" ? formatNumber(entry.quantity_in) : ""}</td>
                  <td>{entry.kind === "sale" ? formatNumber(entry.quantity_out) : ""}</td>
                  <td><strong>{formatNumber(entry.balance)}</strong></td>
                  <td>{formatNumber(entry.unit_price)}</td>
                  <td>{entry.doc_no ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Drawer>
  );
}
