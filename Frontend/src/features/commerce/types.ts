/** Amounts and quantities arrive as decimal strings; unit prices are Rial before VAT. */

export interface Product {
  id: string;
  name: string;
  unit: string;
  used: boolean;
}

export interface Party {
  id: string;
  name: string;
  used: boolean;
}

export type Source = "purchase" | "production";

/** A stock receipt: bought, or made in the company's own plant (no supplier/VAT, cost may be unknown). */
export interface Purchase {
  source: Source;
  id: string;
  product_id: string;
  product_name: string;
  unit: string;
  supplier_id: string | null;
  supplier_name: string;
  date: string;
  quantity: string;
  sold_quantity: string;
  remaining_quantity: string;
  unit_price: string | null;
  vat_rate: string;
  amount: string | null;
  vat_amount: string | null;
  total: string | null;
  doc_no: string | null;
  note: string | null;
}

export interface PurchaseInput {
  source: Source;
  product_id: string;
  supplier_id: string | null;
  date: string;
  quantity: string;
  unit_price: string | null;
  vat_rate: string;
  doc_no: string | null;
  note: string | null;
}

export interface Allocation {
  purchase_id: string;
  purchase_date: string;
  supplier_name: string;
  unit_cost: string | null;
  quantity: string;
}

export interface Sale {
  id: string;
  product_id: string;
  product_name: string;
  unit: string;
  buyer_id: string;
  buyer_name: string;
  date: string;
  quantity: string;
  unit_price: string;
  vat_rate: string;
  amount: string;
  vat_amount: string;
  total: string;
  cost: string | null;
  profit: string | null;
  doc_no: string | null;
  note: string | null;
  allocations: Allocation[];
}

export interface SaleInput {
  product_id: string;
  buyer_id: string;
  date: string;
  unit_price: string;
  vat_rate: string;
  doc_no: string | null;
  note: string | null;
  allocations: { purchase_id: string; quantity: string }[];
}

export interface PurchasePage {
  items: Purchase[];
  total: number;
  summary: { amount: string; vat_amount: string; total: string; missing_doc: number; missing_cost: number };
}

export interface SalePage {
  items: Sale[];
  total: number;
  summary: { amount: string; vat_amount: string; total: string; profit: string; missing_doc: number; unknown_cost: number };
}

export interface Lot {
  purchase_id: string;
  source: Source;
  date: string;
  supplier_name: string;
  unit_price: string | null;
  quantity: string;
  remaining_quantity: string;
}

export interface StockRow {
  product_id: string;
  product_name: string;
  unit: string;
  purchased_quantity: string;
  sold_quantity: string;
  remaining_quantity: string;
  stock_value: string;
  unpriced_quantity: string;
  lots: Lot[];
}

export interface StockOverview {
  items: StockRow[];
  stock_value: string;
  purchase_amount: string;
  sale_amount: string;
  profit: string;
  purchases_missing_doc: number;
  sales_missing_doc: number;
  sales_unknown_cost: number;
}

export interface LedgerEntry {
  kind: Source | "sale";
  id: string;
  date: string;
  party_name: string;
  quantity_in: string;
  quantity_out: string;
  balance: string;
  unit_price: string | null;
  doc_no: string | null;
}

export interface Ledger {
  product: Product;
  entries: LedgerEntry[];
}
