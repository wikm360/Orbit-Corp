import { AgentTrace } from "@/shared/ui";
import { agentStatusDetail, agentStatusLabel } from "../lib/agentStatus";
import { AgentStatus, AgentStep } from "../types";

export interface AgentActivityBannerProps {
  status?: AgentStatus | null;
  steps?: AgentStep[];
  isCompleted?: boolean;
  defaultExpanded?: boolean;
  /** True when rendered inside an answer (it already has the start-side rule); otherwise the trace draws its own. */
  inline?: boolean;
}

/** Chat adapter over the shared `AgentTrace`: synthesizes the first step from a bare status
 *  (before the stream has emitted any step) and hands rendering to the shared pattern. */
export function AgentActivityBanner({
  status,
  steps,
  isCompleted = false,
  defaultExpanded,
  inline = false,
}: AgentActivityBannerProps) {
  // Synthesize steps from status if steps array is empty
  const allSteps: AgentStep[] =
    steps && steps.length > 0
      ? steps
      : status
      ? [
          {
            id: "initial",
            status: status.status,
            tool: status.tool,
            args: status.args,
            label: agentStatusLabel(status),
            detail: agentStatusDetail(status),
            state: isCompleted ? "completed" : "running",
            timestamp: 0,
          },
        ]
      : [];

  return <AgentTrace steps={allSteps} isCompleted={isCompleted} defaultExpanded={defaultExpanded} inline={inline} />;
}
