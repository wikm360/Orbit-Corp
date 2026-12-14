import {
  ArrowLeft,
  Brain,
  BriefcaseBusiness,
  Check,
  ChevronDown,
  Copy,
  Database,
  Download,
  ExternalLink,
  Eye,
  FileText,
  FileChartColumnIncreasing,
  Folder,
  ChartNoAxesCombined,
  Pencil,
  Plus,
  Search,
  Sparkles,
  Upload,
  Users,
} from "lucide-react";

import { cn } from "@/shared/lib/utils";

const icons = {
  spark: Sparkles,
  document: FileText,
  chart: ChartNoAxesCombined,
  fileChart: FileChartColumnIncreasing,
  briefcase: BriefcaseBusiness,
  search: Search,
  memory: Brain,
  people: Users,
  edit: Pencil,
  arrow: ArrowLeft,
  check: Check,
  folder: Folder,
  plus: Plus,
  chevron: ChevronDown,
  database: Database,
  eye: Eye,
  download: Download,
  upload: Upload,
  externalLink: ExternalLink,
  copy: Copy,
} as const;

export type OrbitIconName = keyof typeof icons;

export function OrbitIcon({ name, className }: { name: OrbitIconName; className?: string }) {
  const Icon = icons[name];
  return <Icon aria-hidden="true" className={cn("h-5 w-5 shrink-0", className)} strokeWidth={1.7} />;
}
