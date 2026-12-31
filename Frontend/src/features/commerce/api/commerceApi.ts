import { apiRequest, authorizedFetch } from "@/shared/lib/apiClient";
import { toQueryString, type ListParams } from "@/shared/records/lib/params";

import type { Ledger, Lot, Party, Product, Purchase, PurchaseInput, PurchasePage, Sale, SaleInput, SalePage, StockOverview } from "../types";

export const commerceApi = {
  products: () => apiRequest<Product[]>("/commerce/products"),
  saveProduct: (input: { name: string; unit: string }, id?: string) =>
    apiRequest<Product>(`/commerce/products${id ? `/${id}` : ""}`, { method: id ? "PUT" : "POST", body: input }),
  deleteProduct: (id: string) => apiRequest<void>(`/commerce/products/${id}`, { method: "DELETE" }),
  ledger: (productId: string) => apiRequest<Ledger>(`/commerce/products/${productId}/ledger`),

  parties: () => apiRequest<Party[]>("/commerce/parties"),
  saveParty: (input: { name: string }, id?: string) =>
    apiRequest<Party>(`/commerce/parties${id ? `/${id}` : ""}`, { method: id ? "PUT" : "POST", body: input }),
  deleteParty: (id: string) => apiRequest<void>(`/commerce/parties/${id}`, { method: "DELETE" }),

  purchases: (params: ListParams) => apiRequest<PurchasePage>(`/commerce/purchases${toQueryString(params)}`),
  savePurchase: (input: PurchaseInput, id?: string) =>
    apiRequest<Purchase>(`/commerce/purchases${id ? `/${id}` : ""}`, { method: id ? "PUT" : "POST", body: input }),
  voidPurchase: (id: string) => apiRequest<void>(`/commerce/purchases/${id}`, { method: "DELETE" }),

  sales: (params: ListParams) => apiRequest<SalePage>(`/commerce/sales${toQueryString(params)}`),
  saveSale: (input: SaleInput, id?: string) =>
    apiRequest<Sale>(`/commerce/sales${id ? `/${id}` : ""}`, { method: id ? "PUT" : "POST", body: input }),
  voidSale: (id: string) => apiRequest<void>(`/commerce/sales/${id}`, { method: "DELETE" }),

  stock: (params: ListParams) => apiRequest<StockOverview>(`/commerce/stock${toQueryString(params)}`),
  lots: (productId: string, saleId?: string) => apiRequest<Lot[]>(`/commerce/lots${toQueryString({ product_id: productId, sale_id: saleId })}`),
  setDocNumber: (kind: "purchase" | "sale", ids: string[], docNo: string) =>
    apiRequest<{ updated: number }>("/commerce/doc-number", { method: "POST", body: { kind, ids, doc_no: docNo } }),
};

/** Probe: the module answers (even with 403) only when the backend mounts it (COMMERCE_ENABLED). */
export async function probeCommerce(): Promise<boolean> {
  try {
    const response = await authorizedFetch("/commerce/parties");
    return response.status !== 404;
  } catch {
    return false;
  }
}

export async function downloadCommerceExport(kind: "purchases" | "sales" | "stock" | "workbook", params: ListParams, filename: string): Promise<void> {
  const { limit: _limit, offset: _offset, ...filters } = params;
  void _limit;
  void _offset;
  const response = await authorizedFetch(`/commerce/export/${kind}${toQueryString(filters)}`);
  if (!response.ok) throw new Error(`دانلود ناموفق بود (${response.status})`);
  const url = URL.createObjectURL(await response.blob());
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}
