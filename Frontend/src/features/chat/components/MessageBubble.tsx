import { Markdown } from "@/shared/components/ui/Markdown";
import { toFaDigits } from "@/shared/lib/utils";
import { Button } from "@/shared/components/ui/Button";

import { VolumeTableCard } from "@/features/volume-reports/components/VolumeTableCard";
import { AgentStep, ChatMessage, GeneratedFileArtifact, MessageAttachment, SqlResultArtifact, VolumeTableArtifact } from "../types";
import { MessageAttachments } from "./MessageAttachments";
import { GeneratedFileCard } from "./GeneratedFileCard";
import { AgentActivityBanner } from "./AgentActivityBanner";
import { SourceCitationList } from "./SourceCitation";
import { SqlResultCard } from "./SqlResultCard";
import { VoiceMessage } from "./VoiceMessage";
import { downloadAnswerDocx } from "../lib/exportAnswerDocx";

export function MessageBubble({
  message,
  isPending = false,
  activeSteps,
  senderName,
  replyPreview,
  voice,
  onOpenAttachment,
  onDownloadFile,
}: {
  message: ChatMessage;
  onOpenAttachment?: (attachment: MessageAttachment) => void;
  onDownloadFile?: (artifact: GeneratedFileArtifact) => Promise<void>;
  isPending?: boolean;
  activeSteps?: AgentStep[];
  senderName?: string;
  replyPreview?: string;
  voice?: { getAudioUrl: (message: ChatMessage) => Promise<string>; onRetry: (message: ChatMessage) => void };
}) {
  const isUser = message.sender_type === "user";
  const isVoice = isUser && Boolean(message.audio_path || message.localAudioUrl);

  if (isUser) {
    const attachments = message.attachments ?? [];
    return (
      <div className={`flex justify-start py-1.5${isVoice ? " chat-voice-bubble" : ""}`}>
        <div data-user-message data-message-id={message.id} className="flex min-w-0 max-w-[88%] flex-col items-start gap-1.5 sm:max-w-[75%]">
          {attachments.length > 0 && <MessageAttachments attachments={attachments} onOpen={onOpenAttachment} />}
          {(isVoice || message.content) && (
            <div data-user-bubble data-message-id={message.id} className="max-w-full rounded-[var(--r-md)] bg-[var(--bg-panel-2)] px-3.5 py-2 text-[14px] leading-7 text-[var(--text-primary)]">
              {senderName && <p className="mb-0.5 text-xs font-semibold text-[var(--text-muted)]">{senderName}</p>}
              {isVoice && voice ? (
                <VoiceMessage message={message} getAudioUrl={voice.getAudioUrl} onRetry={voice.onRetry} />
              ) : (
                <p className="whitespace-pre-wrap break-words">{message.content}</p>
              )}
            </div>
          )}
          {senderName && !isVoice && !message.content && <p className="text-xs font-semibold text-[var(--text-muted)]">{senderName}</p>}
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
    <div className="py-2.5">
      <div className={`assistant-answer-card min-w-0 ps-4 text-[14px] leading-8 text-[var(--text-primary)] ${isPending ? "assistant-answer-card--pending" : ""}`}>
          {replyPreview && <p className="mb-2 border-r-2 border-[var(--border-strong)] pr-2 text-xs leading-5 text-[var(--text-muted)]">در پاسخ به: {replyPreview}</p>}
          {stepsToRender && stepsToRender.length > 0 && (
            <div className="mb-3">
              <AgentActivityBanner steps={stepsToRender} isCompleted={!isPending} inline />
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
                  className="h-1.5 w-1.5 animate-pulse rounded-full bg-[var(--text-muted)]"
                  style={{ animationDelay: `${item * 150}ms` }}
                />
              ))}
            </span>
          ) : (
            <p className="py-1 text-sm text-[var(--text-muted)]">پاسخی دریافت نشد.</p>
          )}
          {onDownloadFile && (message.artifacts ?? [])
            .filter((artifact): artifact is GeneratedFileArtifact => artifact.type === "generated_file")
            .map((artifact) => <GeneratedFileCard key={artifact.file_id} artifact={artifact} onDownload={onDownloadFile} />)}
          {!isPending && !withheldFinancial && message.content && (
            <div className="mt-3 border-t border-[var(--divider)] pt-2">
              <Button type="button" variant="ghost" size="sm" onClick={() => downloadAnswerDocx(message.content)} aria-label="دانلود پاسخ به صورت فایل ورد">
                <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" className="h-4 w-4"><path strokeLinecap="round" strokeLinejoin="round" d="M12 3v12m0 0 4-4m-4 4-4-4M5 17v3h14v-3" /></svg>
                دانلود نسخهٔ ورد
              </Button>
            </div>
          )}
          {legacyArtifacts.map((artifact) => <SqlResultCard key={artifact.query_id} artifact={artifact} />)}
          {finalArtifacts.map((artifact) => <SqlResultCard key={artifact.query_id} artifact={artifact} />)}
          {sourceArtifacts.length > 0 && finalArtifacts.length > 0 && (
            <p className="mt-3 text-[11px] font-medium text-[var(--text-muted)]">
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
