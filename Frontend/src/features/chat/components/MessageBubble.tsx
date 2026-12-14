import { Markdown } from "@/shared/components/ui/Markdown";
import { toFaDigits } from "@/shared/lib/utils";
import { Button } from "@/shared/components/ui/Button";

import { VolumeTableCard } from "@/features/volume-reports/components/VolumeTableCard";
import { AgentStep, ChatMessage, SqlResultArtifact, VolumeTableArtifact } from "../types";
import { AgentActivityBanner } from "./AgentActivityBanner";
import { SourceCitationList } from "./SourceCitation";
import { SqlResultCard } from "./SqlResultCard";
import { downloadAnswerDocx } from "../lib/exportAnswerDocx";

export function MessageBubble({
  message,
  isPending = false,
  activeSteps,
  senderName,
  replyPreview,
}: {
  message: ChatMessage;
  isPending?: boolean;
  activeSteps?: AgentStep[];
  senderName?: string;
  replyPreview?: string;
}) {
  const isUser = message.sender_type === "user";

  if (isUser) {
    return (
      <div className="flex justify-start py-1.5">
        <div className="max-w-[88%] rounded-lg border border-[#4d8dff]/20 bg-[#4d8dff]/[0.10] px-4 py-2.5 text-[14px] leading-7 text-slate-100 sm:max-w-[75%]">
          {senderName && <p className="mb-1 text-xs font-semibold text-[#85adff]">{senderName}</p>}
          <p className="whitespace-pre-wrap break-words">{message.content}</p>
        </div>
      </div>
    );
  }

  // The server swaps accounting replies for a placeholder (and drops the artifacts) for readers without accounting access.
  // The server swaps accounting replies for a placeholder (and drops the artifacts) for readers without accounting access.
  const withheldFinancial = Boolean((message as unknown as { contains_financial?: boolean }).contains_financial) && (message.artifacts ?? []).length === 0;
  const stepsToRender = isPending ? activeSteps : message.steps;
  // Phase 2: the marked "final" table opens highlighted; the other queries of the turn collapse as sources.
  // Legacy artifacts (no role, pre-v2 messages) keep rendering open in order, as before.
  const sqlArtifacts = (message.artifacts ?? [])
    .filter((artifact): artifact is SqlResultArtifact => artifact.type === "sql_result");
  const hasRoles = sqlArtifacts.some((artifact) => artifact.role);
  const finalArtifacts = hasRoles ? sqlArtifacts.filter((artifact) => artifact.role === "final") : [];
  const sourceArtifacts = hasRoles ? sqlArtifacts.filter((artifact) => artifact.role === "source") : [];
  const legacyArtifacts = hasRoles ? [] : sqlArtifacts;


  return (
    <div className="flex gap-3 py-2.5">
      <div className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-lg border border-[#2bb8b4]/20 bg-[#2bb8b4]/[0.08] text-[#61d1cb] shadow-sm">
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="currentColor" className="h-4 w-4">
          <path d="M12 2.75 14.1 9.9 21.25 12l-7.15 2.1L12 21.25 9.9 14.1 2.75 12 9.9 9.9 12 2.75Z" />
        </svg>
      </div>
      <div className={`assistant-answer-card min-w-0 flex-1 rounded-[9px] border border-white/[0.09] bg-[#101b3b]/75 px-4 py-3 text-[14px] leading-8 text-slate-200 shadow-[0_8px_24px_-18px_rgba(0,0,0,.8)] ${isPending ? "assistant-answer-card--pending" : ""}`}>
          {replyPreview && <p className="mb-2 border-r-2 border-[#4d8dff]/50 pr-2 text-xs leading-5 text-slate-400">در پاسخ به: {replyPreview}</p>}
          {stepsToRender && stepsToRender.length > 0 && (
            <div className="mb-3">
              <AgentActivityBanner steps={stepsToRender} isCompleted={!isPending} />
            </div>
          )}
          {withheldFinancial ? (
            <p className="py-1 text-sm text-gray-500">🔒 این پاسخ شامل اطلاعات مالی است و برای مشاهده‌ی آن مجوز دسترسی مالی لازم است.</p>
          ) : message.content ? (
            <Markdown content={message.content} />
          ) : isPending ? (
            <span className="inline-flex gap-1 py-2" aria-label="در حال آماده‌سازی پاسخ">
              {[0, 1, 2].map((item) => (
                <span
                  key={item}
                  className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#67a0ff]"
                  style={{ animationDelay: `${item * 150}ms` }}
                />
              ))}
            </span>
          ) : (
            <p className="py-1 text-sm text-slate-400">پاسخی دریافت نشد.</p>
          )}
          {!isPending && !withheldFinancial && message.content && (
            <div className="mt-3 border-t border-white/[0.08] pt-2">
              <Button type="button" variant="ghost" size="sm" onClick={() => downloadAnswerDocx(message.content)} aria-label="دانلود پاسخ به صورت فایل ورد">
                <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" className="h-4 w-4"><path strokeLinecap="round" strokeLinejoin="round" d="M12 3v12m0 0 4-4m-4 4-4-4M5 17v3h14v-3" /></svg>
                دانلود نسخهٔ ورد
              </Button>
            </div>
          )}
          {legacyArtifacts.map((artifact) => <SqlResultCard key={artifact.query_id} artifact={artifact} />)}
          {finalArtifacts.map((artifact) => <SqlResultCard key={artifact.query_id} artifact={artifact} />)}
          {sourceArtifacts.length > 0 && finalArtifacts.length > 0 && (
            <p className="mt-3 text-[11px] font-medium text-slate-400">
              کوئری‌های پشتیبان این پاسخ ({toFaDigits(sourceArtifacts.length)}):
            </p>
          )}
          {sourceArtifacts.map((artifact) => <SqlResultCard key={artifact.query_id} artifact={artifact} />)}
          {message.unverified_numbers && message.unverified_numbers.length > 0 && (
            <p className="mt-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs text-amber-800">
              ⚠️ این اعداد در خروجی کوئری‌ها پیدا نشدند و ممکن است نادرست باشند: {message.unverified_numbers.join("، ")}
            </p>
          )}
          {(message.artifacts ?? [])
            .filter((artifact): artifact is VolumeTableArtifact => artifact.type === "volume_table")
            .map((artifact) => <VolumeTableCard key={`${artifact.report_id}-${artifact.columns.join("")}-${artifact.rows.length}`} artifact={artifact} />)}
          <SourceCitationList sources={message.sources} />
      </div>
    </div>
  );
}
