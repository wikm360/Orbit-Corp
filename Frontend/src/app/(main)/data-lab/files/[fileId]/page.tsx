"use client";

import { useParams } from "next/navigation";

import { LabFileScreen } from "@/features/data-lab/screens/LabFileScreen";

export default function DataLabFilePage() {
  const { fileId } = useParams<{ fileId: string }>();
  return <LabFileScreen fileId={fileId} />;
}
