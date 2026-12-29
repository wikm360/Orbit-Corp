import { KeyboardEvent, ReactNode, useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { Document } from "@/features/documents/types";
import { useBatchUpload, type BatchUploadHandler } from "@/features/documents/hooks/useBatchUpload";
import { BatchUploadSummary } from "@/features/documents/components/BatchUploadSummary";
import { DOCUMENT_ACCEPT } from "@/features/documents/lib/batchUpload";
import { AgentActivity, ChatMessage, GeneratedFileArtifact, MessageAttachment } from "../types";
import { pendingDocuments } from "../lib/conversationDocuments";
import { ComposerAttachments } from "./ComposerAttachments";
import type { ReasoningEffort } from "../api/chatApi";
import { MessageBubble } from "./MessageBubble";
import { MentionDropdown, MentionItem } from "./MentionDropdown";
import { AgentActivityBanner } from "./AgentActivityBanner";
import { VoiceRecorderBar } from "./VoiceRecorderBar";
import { ListSkeleton } from "@/shared/components/Skeletons";
import { useSendFlight } from "../hooks/useSendFlight";
import { useVoiceRecorder, type RecordedVoice } from "../hooks/useVoiceRecorder";
import { useCalmGrid } from "../hooks/useCalmGrid";

export interface AvailableDoc {
  id: string;
  filename: string;
}

export interface VoiceBubbleHelpers {
  getAudioUrl: (message: ChatMessage) => Promise<string>;
  onRetry: (message: ChatMessage) => void;
}

interface ChatWindowProps {
  messages: ChatMessage[];
  isStreaming: boolean;
  isLoadingConversation?: boolean;
  error: string | null;
  onSend: (text: string) => void;
  /** Current choice ("" = model default, nothing is sent). */
  reasoningEffort?: ReasoningEffort | "";
  /** Present only when the server lets the user choose (LLM_REASONING_EFFORT is empty); absent = control hidden. */
  onReasoningEffortChange?: (effort: ReasoningEffort | "") => void;
  /** Present when the backend exposes voice messages: hold-to-record mic + playback helpers. */
  onSendVoice?: (voice: RecordedVoice) => void;
  onVoiceError?: (message: string) => void;
  voiceHelpers?: VoiceBubbleHelpers;
  senderNames?: Record<string, string>;
  group?: boolean;
  onUpload?: BatchUploadHandler;
  availableDocuments?: AvailableDoc[];
  agentActivities?: AgentActivity[];
  isSending?: boolean;
  isUploadingDocument?: boolean;
  isDocumentProcessing?: boolean;
  isDocumentStatusLoading?: boolean;
  conversationDocuments?: Document[];
  /** Whose unsent uploads sit in the composer. */
  userId?: string;
  onRemoveDocument?: (document: Document) => void;
  onOpenAttachment?: (attachment: MessageAttachment) => void;
  onDownloadFile?: (artifact: GeneratedFileArtifact) => Promise<void>;
  onStop?: () => void;
  userName?: string;
  activeProjectName?: string;
  projectOptions?: { value: string; label: string }[];
  selectedProjectId?: string;
  onProjectChange?: (projectId: string) => void;
}

const MAX_TEXTAREA_HEIGHT_PX = 200;
const AI_TRIGGER_TOKEN = process.env.NEXT_PUBLIC_AI_TRIGGER_TOKEN ?? "@bot";

const REASONING_OPTIONS: { value: ReasoningEffort | ""; label: string; description: string }[] = [
  { value: "", label: "پیش‌فرض مدل", description: "تنظیمی به مدل ارسال نمی‌شود" },
  { value: "none", label: "خاموش", description: "بدون تفکر؛ سریع‌ترین پاسخ" },
  { value: "minimal", label: "خیلی کم", description: "مناسب پرسش‌های ساده" },
  { value: "low", label: "کم", description: "تفکر کوتاه، پاسخ سریع" },
  { value: "medium", label: "متوسط", description: "تعادل سرعت و دقت" },
  { value: "high", label: "زیاد", description: "دقیق‌تر برای مسئله‌های سخت" },
  { value: "xhigh", label: "خیلی زیاد", description: "تحلیل عمیق، کندتر" },
  { value: "max", label: "حداکثری", description: "بیشترین تفکر؛ کندترین پاسخ" },
];

function ProjectPicker({
  value,
  options,
  placeholder,
  onChange,
  disabled = false,
  ariaLabel = "اتصال اختیاری به پروژه",
  prefix,
  icon,
  alwaysSelected = false,
}: {
  value: string;
  options: { value: string; label: string; description?: string }[];
  placeholder: string;
  onChange: (value: string) => void;
  disabled?: boolean;
  ariaLabel?: string;
  /** Muted label before the selected text in the trigger (e.g. «تفکر:»). */
  prefix?: string;
  icon?: ReactNode;
  /** Treat even the empty value as a real selection (options list has an explicit "default" entry). */
  alwaysSelected?: boolean;
}) {
  const id = useId();
  const buttonRef = useRef<HTMLButtonElement>(null);
  const popupRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [position, setPosition] = useState<{ top?: number; bottom?: number; left: number; width: number; maxHeight?: number }>({ top: 0, left: 0, width: 220 });
  const selected = options.find((option) => option.value === value);

  const placePopup = useCallback(() => {
    const rect = buttonRef.current?.getBoundingClientRect();
    if (!rect) return;
    const width = Math.min(Math.max(rect.width, 220), window.innerWidth - 24);
    const wanted = options.some((option) => option.description) ? 440 : 256;
    const spaceBelow = window.innerHeight - rect.bottom - 12;
    const spaceAbove = rect.top - 12;
    const openAbove = spaceBelow < Math.min(wanted, 220) && spaceAbove > spaceBelow;
    const left = Math.max(12, Math.min(rect.right - width, window.innerWidth - width - 12));
    // Anchor to the trigger's edge (top/bottom) instead of guessing the popup's height, so there is never a gap.
    setPosition(openAbove
      ? { bottom: window.innerHeight - rect.top + 6, left, width, maxHeight: Math.min(wanted, spaceAbove - 6) }
      : { top: rect.bottom + 6, left, width, maxHeight: Math.min(wanted, spaceBelow - 6) });
  }, [options]);

  useLayoutEffect(() => {
    if (!open) return;
    placePopup();
    const onOutside = (event: PointerEvent) => {
      if (!buttonRef.current?.contains(event.target as Node) && !popupRef.current?.contains(event.target as Node)) setOpen(false);
    };
    const onEscape = (event: globalThis.KeyboardEvent) => { if (event.key === "Escape") setOpen(false); };
    const updatePosition = () => placePopup();
    document.addEventListener("pointerdown", onOutside);
    document.addEventListener("keydown", onEscape);
    window.addEventListener("resize", updatePosition);
    window.addEventListener("scroll", updatePosition, true);
    return () => {
      document.removeEventListener("pointerdown", onOutside);
      document.removeEventListener("keydown", onEscape);
      window.removeEventListener("resize", updatePosition);
      window.removeEventListener("scroll", updatePosition, true);
    };
  }, [open, placePopup]);

  return <>
    <button
      ref={buttonRef}
      type="button"
      role="combobox"
      aria-label={ariaLabel}
      aria-expanded={open}
      aria-controls={id}
      aria-haspopup="listbox"
      disabled={disabled || options.length === 0}
      onClick={() => setOpen((current) => !current)}
      onKeyDown={(event) => { if (event.key === "ArrowDown" || event.key === "Enter") { event.preventDefault(); setOpen(true); } }}
      data-selected={value || alwaysSelected ? "true" : undefined}
      className="chat-project-picker__trigger"
    >
      {icon}
      {prefix && <span className="chat-project-picker__prefix">{prefix}</span>}
      <span className="truncate">{((value || alwaysSelected) ? selected?.label : null) || placeholder}</span>
      <span aria-hidden="true" className={`chat-project-picker__chevron ${open ? "chat-project-picker__chevron--open" : ""}`} />
    </button>
    {open && typeof document !== "undefined" && createPortal(
      <div ref={popupRef} id={id} role="listbox" aria-label={ariaLabel} className="chat-project-dropdown" style={position}>
        {options.map((option) => <button
          key={option.value === "" ? "__empty__" : option.value}
          type="button"
          role="option"
          aria-selected={value === option.value}
          onClick={() => { onChange(option.value); setOpen(false); }}
          className="chat-project-dropdown__option"
        >{option.description
          ? <span className="chat-project-dropdown__text"><span>{option.label}</span><span className="chat-project-dropdown__hint">{option.description}</span></span>
          : option.label}</button>)}
      </div>,
      document.body,
    )}
  </>;
}

export function ChatWindow({
  messages,
  isStreaming,
  isLoadingConversation = false,
  error,
  onSend,
  reasoningEffort = "",
  onReasoningEffortChange,
  onSendVoice,
  onVoiceError,
  voiceHelpers,
  senderNames = {},
  group = false,
  onUpload,
  availableDocuments = [],
  agentActivities = [],
  isSending = false,
  isUploadingDocument = false,
  isDocumentProcessing = false,
  isDocumentStatusLoading = false,
  conversationDocuments = [],
  userId,
  onRemoveDocument,
  onOpenAttachment,
  onDownloadFile,
  onStop,
  activeProjectName,
  projectOptions = [],
  selectedProjectId = "",
  onProjectChange,
}: ChatWindowProps) {
  const [draft, setDraft] = useState("");
  const { report, isUploading: uploading, run: uploadFiles, clear: clearReport } = useBatchUpload(onUpload ?? (async () => { throw new Error("آپلود در دسترس نیست."); }));
  const [uploadMenuOpen, setUploadMenuOpen] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const folderRef = useRef<HTMLInputElement>(null);
  const attachmentPickerRef = useRef<HTMLDivElement>(null);
  const scrollAreaRef = useRef<HTMLDivElement>(null);

  const stickToBottomRef = useRef(true);
  const launchSendFlight = useSendFlight(messages, scrollAreaRef);
  useCalmGrid(messages.length > 0 || isLoadingConversation);
  const composerBusy = isSending || (!group && isStreaming) || isLoadingConversation || uploading || isUploadingDocument;
  const sendBlocked = composerBusy || isDocumentProcessing || isDocumentStatusLoading;
  const attachments = pendingDocuments(conversationDocuments, userId);
  const readyAttachments = attachments.filter((document) => document.status === "ready");
  const failedDocuments = attachments.filter((document) => document.status === "failed");
  const documentsById = new Map(conversationDocuments.map((document) => [document.id, document]));
  // A sent file's status can still change (e.g. a retry elsewhere): show the live one.
  const withLiveAttachments = (message: ChatMessage) => message.attachments?.length
    ? { ...message, attachments: message.attachments.map((item) => documentsById.get(item.id) ?? item) }
    : message;
  const previewOf = (message: ChatMessage | undefined) => message && (message.content || message.attachments?.[0]?.filename)?.slice(0, 90);
  // The batch report only earns its space while a multi-file upload runs, or when something was left out.
  const showReport = report && ((uploading && report.total > 1) || report.skipped.length > 0 || report.items.some((item) => item.status === "rejected"));

  const recorder = useVoiceRecorder(
    useCallback(
      (voice: RecordedVoice) => {
        if (onSendVoice) onSendVoice(voice);
        else URL.revokeObjectURL(voice.localUrl);
      },
      [onSendVoice],
    ),
    useCallback((message: string) => onVoiceError?.(message), [onVoiceError]),
  );

  useEffect(() => {
    if (!uploadMenuOpen) return;
    const closeOutside = (event: PointerEvent) => {
      if (!attachmentPickerRef.current?.contains(event.target as Node)) setUploadMenuOpen(false);
    };
    const closeOnEscape = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") {
        setUploadMenuOpen(false);
        attachmentPickerRef.current?.querySelector<HTMLButtonElement>("button[aria-expanded]")?.focus();
      }
    };
    document.addEventListener("pointerdown", closeOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [uploadMenuOpen]);

  // Mention State
  const [mentionQuery, setMentionQuery] = useState<string | null>(null);
  const [mentionStartIndex, setMentionStartIndex] = useState<number>(-1);
  const [selectedMentionIndex, setSelectedMentionIndex] = useState(0);

  // Generate mention suggestions
  const mentionItems: MentionItem[] = [];
  if (mentionQuery !== null) {
    const q = mentionQuery.toLowerCase();
    if ("bot".includes(q) || "بات".includes(q) || "دستیار".includes(q)) {
      mentionItems.push({
        id: "bot",
        label: AI_TRIGGER_TOKEN,
        type: "bot",
        subtitle: "صدا زدن دستیار هوشمند",
      });
    }
    availableDocuments.forEach((doc) => {
      if (doc.filename.toLowerCase().includes(q)) {
        mentionItems.push({
          id: doc.id,
          label: `@${doc.filename}`,
          type: "project_doc",
          subtitle: "سند سازمانی پروژه",
        });
      }
    });
  }

  function handleDraftChange(text: string) {
    setDraft(text);
    const cursor = textareaRef.current?.selectionStart ?? text.length;
    const textBeforeCursor = text.slice(0, cursor);
    const lastAtIndex = textBeforeCursor.lastIndexOf("@");

    if (lastAtIndex !== -1) {
      const charBeforeAt = lastAtIndex > 0 ? textBeforeCursor[lastAtIndex - 1] : " ";
      if (charBeforeAt === " " || charBeforeAt === "\n") {
        const query = textBeforeCursor.slice(lastAtIndex + 1);
        if (!query.includes(" ")) {
          setMentionQuery(query);
          setMentionStartIndex(lastAtIndex);
          setSelectedMentionIndex(0);
          return;
        }
      }
    }
    setMentionQuery(null);
    setMentionStartIndex(-1);
  }

  function applyMention(item: MentionItem) {
    if (mentionStartIndex === -1 || !textareaRef.current) return;
    const cursor = textareaRef.current.selectionStart;
    const before = draft.slice(0, mentionStartIndex);
    const after = draft.slice(cursor);
    const insertion = `${item.label} `;
    const newText = `${before}${insertion}${after}`;
    setDraft(newText);
    setMentionQuery(null);
    setMentionStartIndex(-1);

    setTimeout(() => {
      if (textareaRef.current) {
        textareaRef.current.focus();
        const newCursorPos = before.length + insertion.length;
        textareaRef.current.setSelectionRange(newCursorPos, newCursorPos);
      }
    }, 0);
  }

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    const resizeTextarea = () => {
      const expandFully = window.matchMedia("(max-width: 520px)").matches;
      el.style.height = "auto";
      el.style.maxHeight = expandFully ? "none" : `${MAX_TEXTAREA_HEIGHT_PX}px`;
      el.style.overflowY = expandFully ? "hidden" : "auto";
      el.style.height = expandFully ? `${el.scrollHeight}px` : `${Math.min(el.scrollHeight, MAX_TEXTAREA_HEIGHT_PX)}px`;
    };
    resizeTextarea();
    window.addEventListener("resize", resizeTextarea);
    return () => window.removeEventListener("resize", resizeTextarea);
  }, [draft]);

  useEffect(() => {
    const area = scrollAreaRef.current;
    if (!area || !stickToBottomRef.current) return;
    area.scrollTo({ top: area.scrollHeight, behavior: "auto" });
  }, [messages, isStreaming, agentActivities]);

  function submit() {
    if ((!draft.trim() && !readyAttachments.length) || sendBlocked) return;
    stickToBottomRef.current = true;
    const chips = textareaRef.current?.closest("form")?.querySelectorAll<HTMLElement>("[data-tray-attachment]");
    launchSendFlight(
      draft,
      textareaRef.current?.getBoundingClientRect(),
      new Map(Array.from(chips ?? [], (chip) => [chip.dataset.trayAttachment!, chip.getBoundingClientRect()])),
      readyAttachments.map((document) => document.id),
    );
    clearReport();
    onSend(draft.trim());
    setDraft("");
    setMentionQuery(null);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.nativeEvent.isComposing) return;
    if (mentionQuery !== null && mentionItems.length > 0) {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        setSelectedMentionIndex((prev) => (prev + 1) % mentionItems.length);
        return;
      }
      if (event.key === "ArrowUp") {
        event.preventDefault();
        setSelectedMentionIndex((prev) => (prev - 1 + mentionItems.length) % mentionItems.length);
        return;
      }
      if (event.key === "Enter" || event.key === "Tab") {
        event.preventDefault();
        const item = mentionItems[selectedMentionIndex];
        if (item) applyMention(item);
        return;
      }
      if (event.key === "Escape") {
        event.preventDefault();
        setMentionQuery(null);
        return;
      }
    }

    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div
        ref={scrollAreaRef}
        onScroll={() => { const area = scrollAreaRef.current; if (area) stickToBottomRef.current = area.scrollHeight - area.scrollTop - area.clientHeight < 100; }}
        role="log"
        aria-live="polite"
        aria-busy={isStreaming || isLoadingConversation}
        className="flex-1 overflow-y-auto overscroll-contain px-4 pt-4 sm:px-8"
      >
        <div className="mx-auto flex min-h-full w-full max-w-[820px] flex-col space-y-3 pb-6">
          {isLoadingConversation ? (
            <div className="m-auto w-full max-w-2xl"><ListSkeleton rows={3} /></div>
          ) : messages.length === 0 ? (
            <div className="m-auto w-full max-w-[760px] py-5 sm:py-8">
              {!group && <button type="button" className="chat-accessibility-action" aria-label="خلاصهٔ یک سند" onClick={() => { setDraft("خلاصهٔ یک سند را آماده کن."); textareaRef.current?.focus(); }}>خلاصهٔ یک سند</button>}
              {group && <span className="sr-only">برای کمک دستیار، {AI_TRIGGER_TOKEN} را در پیام بنویسید.</span>}
            </div>
          ) : (
            messages.map((message) => {
              const activity = agentActivities.find((item) => `pending-${item.replyId}` === message.id);
              return (
                <div key={message.id}>
                  <MessageBubble
                    message={withLiveAttachments(message)}
                    onOpenAttachment={onOpenAttachment}
                    onDownloadFile={onDownloadFile}
                    isPending={message.id.startsWith("pending-")}
                    activeSteps={activity?.steps}
                    senderName={group && message.sender_id ? senderNames[message.sender_id] ?? "عضو پروژه" : undefined}
                    replyPreview={group && message.reply_to_message_id ? previewOf(messages.find((item) => item.id === message.reply_to_message_id)) : undefined}
                    voice={voiceHelpers ? { getAudioUrl: voiceHelpers.getAudioUrl, onRetry: voiceHelpers.onRetry } : undefined}
                  />
                </div>
              );
            })
          )}
          {agentActivities
            .filter((activity) => activity.status && !messages.some((message) => message.id === `pending-${activity.replyId}`))
            .map((activity) => (
              <AgentActivityBanner key={activity.replyId} status={activity.status!} steps={activity.steps} />
            ))}
          {error && (
            <div role="alert" className="mx-auto w-full max-w-2xl rounded-xl border border-red-100 bg-red-50 px-4 py-3 text-center text-sm text-red-700">
              {error}
            </div>
          )}
          {failedDocuments.map((document) => (
            <div key={document.id} role="alert" className="mx-auto w-full max-w-2xl rounded-xl border border-red-100 bg-red-50 px-4 py-2.5 text-center text-xs leading-6 text-red-700">
              پردازش سند «{document.filename}» ناموفق بود{document.error_message ? `: ${document.error_message}` : "."}
            </div>
          ))}
        </div>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
        className="relative shrink-0 px-3 pb-3 pt-3 sm:px-8 sm:pb-5"
      >
        {mentionQuery !== null && mentionItems.length > 0 && (
          <MentionDropdown
            items={mentionItems}
            selectedIndex={selectedMentionIndex}
            onSelect={applyMention}
            onClose={() => setMentionQuery(null)}
          />
        )}

        {showReport && <div className="mx-auto mb-2 max-h-48 max-w-3xl overflow-y-auto"><BatchUploadSummary report={report} documents={conversationDocuments} isUploading={uploading} /></div>}
        {((!group && onProjectChange) || onReasoningEffortChange) && (
          <div className="chat-context">
            {!group && onProjectChange && <ProjectPicker
              ariaLabel="محدودهٔ دانش"
              value={selectedProjectId}
              onChange={onProjectChange}
              options={projectOptions}
              placeholder={activeProjectName || "بدون پروژه"}
              disabled={composerBusy || isLoadingConversation}
            />}
            {onReasoningEffortChange && <ProjectPicker
              ariaLabel="میزان تفکر مدل"
              prefix="تفکر:"
              icon={<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-3.5 w-3.5 shrink-0"><path strokeLinecap="round" strokeLinejoin="round" d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1" /><circle cx="12" cy="12" r="2.6" /></svg>}
              value={reasoningEffort}
              onChange={(value) => onReasoningEffortChange(value as ReasoningEffort | "")}
              options={REASONING_OPTIONS}
              placeholder="پیش‌فرض مدل"
              alwaysSelected
            />}
          </div>
        )}
        <div className="mx-auto w-full max-w-[820px]">
          {recorder.isBusy && onSendVoice ? (
            <VoiceRecorderBar recorder={recorder} />
          ) : (
            <div className="ocean-composer hp-chat-composer flex w-full flex-col">
          <ComposerAttachments documents={attachments} disabled={isSending} onRemove={onRemoveDocument} onOpen={onOpenAttachment} />
          <div className="hp-chat-composer__row flex w-full items-end gap-2">
          <div ref={attachmentPickerRef} className="relative shrink-0">
          {uploadMenuOpen && !composerBusy && <div className="hp-chat-composer__menu absolute bottom-full right-0 z-20 mb-2 w-[250px] max-w-[80vw] p-1">
            <button type="button" className="hp-chat-composer__menu-item" onClick={() => { setUploadMenuOpen(false); fileRef.current?.click(); }}>انتخاب فایل‌ها</button>
            <button type="button" className="hp-chat-composer__menu-item" onClick={() => { setUploadMenuOpen(false); folderRef.current?.click(); }}>انتخاب پوشه</button>
          </div>}
          <button
            type="button"
            onClick={() => setUploadMenuOpen((current) => !current)}
            aria-expanded={uploadMenuOpen}
            disabled={composerBusy || !onUpload}
            className="ocean-composer__tool ocean-composer__tool--square hp-chat-composer__attach"
            aria-label="افزودن سند به این گفتگو"
            title="افزودن سند به این گفتگو"
          >
            {uploading || isUploadingDocument ? (
              <span className="hp-chat-composer__spinner h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" />
            ) : (
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5">
                <path strokeLinecap="round" d="M12 5v14M5 12h14" />
              </svg>
            )}
          </button>
          </div>
          <input
            ref={fileRef} type="file" multiple accept={DOCUMENT_ACCEPT} className="hidden" aria-label="فایل پیوست گفتگو" disabled={composerBusy || !onUpload}
            onChange={async (event) => {
              setUploadMenuOpen(false);
              const input = event.currentTarget;
              const files = Array.from(input.files ?? []);
              await uploadFiles(files);
              input.value = "";
            }}
          />
          <input
            ref={folderRef} type="file" {...{ webkitdirectory: "" }} className="hidden" aria-label="پوشهٔ پیوست گفتگو" disabled={composerBusy || !onUpload}
            onChange={async (event) => {
              setUploadMenuOpen(false);
              const input = event.currentTarget;
              await uploadFiles(Array.from(input.files ?? []));
              input.value = "";
            }}
          />
          <textarea
            ref={textareaRef}
            rows={1}
            aria-label="پیام"
            className="ocean-composer__input hp-chat-composer__input min-w-0 flex-1 resize-none px-3 py-1.5 text-[14px] leading-7 disabled:cursor-not-allowed disabled:opacity-60"
            placeholder={
              group
                ? `پیام پروژه؛ برای دستیار با ${AI_TRIGGER_TOKEN} شروع کنید یا با @ سندی منشن کنید...`
                : attachments.length > 0
                ? "درباره سند پیوست‌شده بپرسید..."
                : "بنویسید..."
            }
            value={draft}
            onChange={(e) => handleDraftChange(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={composerBusy}
          />
          {onSendVoice && (
            <button
              type="button"
              aria-label="ضبط پیام صوتی (نگه دارید)"
              aria-pressed={recorder.isRecording}
              disabled={composerBusy}
              title="ضبط پیام صوتی: نگه دارید و رها کنید تا ارسال شود"
              className={`hp-chat-composer__attach hp-chat-composer__mic${recorder.isRecording ? " hp-chat-composer__mic--active" : ""}`}
              onContextMenu={(event) => event.preventDefault()}
              {...recorder.pointerHandlers}
            >
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5">
                <path strokeLinecap="round" strokeLinejoin="round" d="M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3Z" />
                <path strokeLinecap="round" d="M5 11a7 7 0 0 0 14 0M12 18v3" />
              </svg>
            </button>
          )}
          <button
            type={!group && isStreaming ? "button" : "submit"}
            onClick={!group && isStreaming ? onStop : undefined}
            disabled={!group && isStreaming ? false : (!draft.trim() && !readyAttachments.length) || sendBlocked}
            aria-label={!group && isStreaming ? "توقف دریافت پاسخ" : isDocumentProcessing ? "در حال پردازش فایل‌ها" : isDocumentStatusLoading ? "در حال دریافت وضعیت فایل‌ها" : "ارسال پیام"}
            className={`ocean-send hp-chat-composer__send${!group && isStreaming ? " hp-chat-composer__send--stop" : ""}`}
          >
            {!group && isStreaming ? (
              <span className="h-3 w-3 rounded-sm bg-white" />
            ) : (
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4">
                <path strokeLinecap="round" strokeLinejoin="round" d="m7 11 5-5 5 5M12 18V6" />
              </svg>
            )}
          </button>
          </div>
            </div>
          )}
        </div>
        {(isDocumentProcessing || isDocumentStatusLoading) && <p role="status" className="mx-auto mt-2 max-w-3xl text-center text-[10px] leading-5 text-[var(--text-muted)]">{isDocumentProcessing ? "فایل در حال پردازش است" : "در حال دریافت وضعیت فایل"}</p>}
      </form>
    </div>
  );
}
