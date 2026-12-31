import { Brain, ChartNoAxesCombined, ChevronDown, FileText, FlaskConical, Folder, LayoutGrid, MessageCircle, Plus, Search, ShieldCheck, Store, Users, Wallet } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { cn } from "@/shared/lib/utils";

export type IconName =
  | "plus" | "chat" | "search" | "document" | "memory" | "workspace"
  | "folder" | "chevron" | "admin" | "users" | "chart" | "wallet" | "lab" | "store";

const icons: Record<IconName, LucideIcon> = {
  plus: Plus,
  chat: MessageCircle,
  search: Search,
  document: FileText,
  memory: Brain,
  workspace: LayoutGrid,
  folder: Folder,
  chevron: ChevronDown,
  admin: ShieldCheck,
  users: Users,
  chart: ChartNoAxesCombined,
  wallet: Wallet,
  lab: FlaskConical,
  store: Store,
};

export function Icon({ name, className }: { name: IconName; className?: string }) {
  const IconComponent = icons[name];
  return <IconComponent aria-hidden="true" className={cn("h-5 w-5 shrink-0", className)} strokeWidth={1.8} />;
}
