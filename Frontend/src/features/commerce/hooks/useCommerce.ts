"use client";

import { useAuthStore } from "@/features/auth/hooks/useAuthStore";
import { useRemoteList } from "@/shared/records/hooks/useRemoteList";
import { useToast } from "@/shared/records/hooks/useToast";
import type { ListParams } from "@/shared/records/lib/params";

import { commerceApi, downloadCommerceExport } from "../api/commerceApi";

export function useCanWrite(): boolean {
  return useAuthStore((s) => s.user?.capabilities?.includes("commerce.write") === true);
}

/** Products and counterparties, for selects and column filters. */
export function useBasics() {
  const { data, loading, error, reload } = useRemoteList(() => Promise.all([commerceApi.products(), commerceApi.parties()]), "basics");
  return { products: data?.[0] ?? [], parties: data?.[1] ?? [], loading, error, reload };
}

export function useExport() {
  const toast = useToast();
  return async (kind: "purchases" | "sales" | "stock" | "workbook", params: ListParams, filename: string) => {
    const hide = toast.loading("در حال آماده‌سازی فایل…");
    try {
      await downloadCommerceExport(kind, params, `${filename}.xlsx`);
    } catch (caught) {
      toast.error(caught, "دریافت فایل ناموفق بود");
    } finally {
      hide();
    }
  };
}
