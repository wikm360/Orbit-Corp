import { cn } from "@/shared/lib/utils";

export function ProgressBar({
  value,
  label,
  className,
  tone = "mint",
}: {
  value: number;
  label: string;
  className?: string;
  tone?: "mint" | "violet" | "danger";
}) {
  const percent = Math.max(0, Math.min(100, Math.round(value)));
  return (
    <div
      className={cn("hp-progress", `hp-progress--${tone}`, className)}
      role="progressbar"
      aria-label={label}
      aria-valuenow={percent}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <span className="hp-progress__value" style={{ inlineSize: `${percent}%` }} />
    </div>
  );
}
