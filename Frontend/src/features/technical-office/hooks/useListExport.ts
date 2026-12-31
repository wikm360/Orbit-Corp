"use client";

import { downloadListExport } from "../api/technicalOfficeApi";
import type { ListParams } from "../api/technicalOfficeApi";
import { useToast } from "@/shared/records/hooks/useToast";

/** Export of the table as currently filtered/sorted; reports failures instead of failing silently. */
export function useListExport(kind: "contracts" | "statements" | "incomes", params: ListParams) {
  const toast = useToast();
  return async (format: "csv" | "xlsx" | "pdf") => {
    const hide = toast.loading("در حال آماده‌سازی فایل…");
    try {
      await downloadListExport(kind, format, params, `${kind}.${format}`);
    } catch (caught) {
      toast.error(caught, "دریافت فایل ناموفق بود");
    } finally {
      hide();
    }
  };
}
