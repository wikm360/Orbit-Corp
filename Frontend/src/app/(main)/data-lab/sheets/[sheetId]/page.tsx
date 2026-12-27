"use client";

import { useParams } from "next/navigation";

import { LabSheetScreen } from "@/features/data-lab/screens/LabSheetScreen";

export default function DataLabSheetPage() {
  const { sheetId } = useParams<{ sheetId: string }>();
  return <LabSheetScreen sheetId={sheetId} />;
}
