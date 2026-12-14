import { cn } from "@/shared/lib/utils";

export function OrbitBackground({ className }: { className?: string }) {
  return (
    <div aria-hidden="true" className={cn("orbit-background", className)}>
      <div className="orbit-background__wash" />
      <div className="orbit-background__ray" />
      <div className="orbit-background__current" />
    </div>
  );
}
