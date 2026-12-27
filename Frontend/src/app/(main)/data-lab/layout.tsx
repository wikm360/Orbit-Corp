import { Suspense } from "react";
import type { ReactNode } from "react";

import "@/features/data-lab/data-lab.css";

/** Shared frame of the data lab; Suspense because the overview keeps its tab and filters in the URL. */
export default function DataLabLayout({ children }: { children: ReactNode }) {
  return (
    <main className="lab-shell">
      <Suspense fallback={<p className="lab-loading">در حال بارگذاری…</p>}>{children}</Suspense>
    </main>
  );
}
