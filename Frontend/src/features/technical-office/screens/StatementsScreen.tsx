"use client";

/** صورت‌وضعیت‌ها — دفتر کل (هر ردیف یک صورت‌وضعیت) با فیلتر روی هر ستون و گردش تأیید. */

import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { StatementsTable } from "../components/StatementsTable";
import { PageTitle } from "../components/PageTitle";

export function StatementsScreen() {
  const contractId = useSearchParams().get("contract_id");
  return (
    <div className="to-page">
      <PageTitle
        title="صورت‌وضعیت‌ها"
        description="وضعیت، تعدیل و مابه‌التفاوت همهٔ قراردادها با گردش تأیید پیمانکار ← مشاور ← کارفرما."
        crumbs={[{ label: "دفتر فنی", href: "/technical-office/contracts" }, { label: "صورت‌وضعیت‌ها" }]}
        actions={contractId ? <Link className="to-link" href={`/technical-office/contracts/${contractId}`}>بازگشت به قرارداد</Link> : undefined}
      />
      <StatementsTable />
    </div>
  );
}
