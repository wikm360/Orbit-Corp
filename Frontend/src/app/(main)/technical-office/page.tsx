import { redirect } from "next/navigation";

/** The «دفتر فنی» root lands on the contracts page (first submenu). */
export default function TechnicalOfficeIndex() {
  redirect("/technical-office/contracts");
}
