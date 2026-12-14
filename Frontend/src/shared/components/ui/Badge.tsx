import { Tag } from "antd";
import type { ReactNode } from "react";

type Tone = "gray" | "green" | "red" | "yellow";

const tagColor: Record<Tone, string | undefined> = {
  gray: undefined,
  green: "success",
  red: "error",
  yellow: "warning",
};

export function Badge({ tone = "gray", children }: { tone?: Tone; children: ReactNode }) {
  return <Tag bordered className="orbit-badge" color={tagColor[tone]}>{children}</Tag>;
}
