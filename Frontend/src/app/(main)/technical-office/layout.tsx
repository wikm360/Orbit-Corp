import { Suspense } from "react";
import type { ReactNode } from "react";

import "@/features/technical-office/technical-office.css";

/** Shared frame of every technical-office page; Suspense because the tables keep their state in the URL. */
export default function TechnicalOfficeLayout({ children }: { children: ReactNode }) {
  return (
    <main className="to-shell">
      <Suspense fallback={<p className="to-page__loading">در حال بارگذاری…</p>}>{children}</Suspense>
    </main>
  );
}
