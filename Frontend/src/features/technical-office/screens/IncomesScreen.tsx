"use client";

/** ثبت درآمد — دفتر کل نامه‌ها با فیلتر روی هر ستون، جمع‌های کل نتایج و تأیید نهایی گروهی. */

import { IncomesTable } from "../components/IncomesTable";
import { PageTitle } from "../components/PageTitle";

export function IncomesScreen() {
  return (
    <div className="to-page">
      <PageTitle
        title="ثبت درآمد"
        crumbs={[{ label: "دفتر فنی", href: "/technical-office/contracts" }, { label: "ثبت درآمد" }]}
      />
      <IncomesTable />
    </div>
  );
}
