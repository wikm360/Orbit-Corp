import { Suspense } from "react";
import type { ReactNode } from "react";

import "@/shared/records/records.css";
import "@/features/commerce/commerce.css";

/** Shared frame of the commerce pages; Suspense because the tables keep their state in the URL. */
export default function CommerceLayout({ children }: { children: ReactNode }) {
  return (
    <main className="to-shell">
      <Suspense fallback={<p className="to-page__loading">در حال بارگذاری…</p>}>{children}</Suspense>
    </main>
  );
}
