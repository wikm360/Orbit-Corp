import type { ReactNode } from "react";
import { SuiteShell } from "@/features/analytics-suite/components/SuiteShell";

export default function InsightsSuiteLayout({ children }: { children: ReactNode }) {
  return <SuiteShell>{children}</SuiteShell>;
}
