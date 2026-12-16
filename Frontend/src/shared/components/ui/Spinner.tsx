import { Spin } from "antd";
import { cn } from "@/shared/lib/utils";

export function Spinner({ className }: { className?: string }) {
  return (
    <span role="status" aria-label="در حال انجام" className={cn("orbit-spinner", className)}>
      <Spin size="small" />
    </span>
  );
}
