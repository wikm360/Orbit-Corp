import { useCallback, useEffect, useRef, useState } from "react";

import { friendlyErrorMessage } from "@/shared/lib/errorMessages";
import { generateUUID } from "@/shared/lib/uuid";
import { useAuthStore } from "@/features/auth/hooks/useAuthStore";
import { Document } from "@/features/documents/types";

import { attachToTurn, chatApi, streamChat, type ChatStreamHandlers, type ReasoningEffort } from "../api/chatApi";
import {
  completeAgentSteps,
  failAgentSteps,
  hydrateAgentSteps,
  normalizeAgentStatus,
  recordAgentStep,
} from "../lib/agentStatus";
import { ConversationDocumentTracker, pendingDocuments } from "../lib/conversationDocuments";
import { AgentActivity, AgentStatus, AgentStep, ChatMessage, Conversation, GroupEvent, MessageAttachment, MessageStatus } from "../types";
import type { RecordedVoice } from "./useVoiceRecorder";

function addMessage(current: ChatMessage[], message: ChatMessage): ChatMessage[] {
  const pendingId = message.sender_type === "assistant" && message.reply_to_message_id ? `pending-${message.reply_to_message_id}` : null;
  const index = current.findIndex((item) => item.id === message.id || item.id === pendingId);
  if (index < 0) return [...current, message];
  // Replace in place so another assistant's ongoing response keeps its position.
  return current.flatMap((item, position) => position === index ? [message] : item.id === message.id || item.id === pendingId ? [] : [item]);
}

function pendingMessage(replyId: string): ChatMessage {
  return { id: `pending-${replyId}`, sender_type: "assistant", sender_id: null, content: "", sources: [], artifacts: [], reply_to_message_id: replyId, created_at: new Date().toISOString() };
}

function toAttachment({ id, filename, content_type, status, error_message, created_at }: Document): MessageAttachment {
  return { id, filename, content_type, status, error_message, created_at };
}

function settlePending(messages: ChatMessage[]) {
  return messages.filter((message) => !message.id.startsWith("pending-") || message.content).map((message) =>
    message.id.startsWith("pending-") ? { ...message, id: message.id.replace("pending-", "interrupted-") } : message
  );
}

interface ActivityEntry {
  status: AgentStatus | null;
  steps: AgentStep[];
}

export function useChat() {
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [conversationDocuments, setConversationDocuments] = useState<Document[]>([]);
  const [documentsSyncPending, setDocumentsSyncPending] = useState(false);
  const [isDocumentStatusLoading, setIsDocumentStatusLoading] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [activities, setActivities] = useState<Record<string, ActivityEntry>>({});
  const [connectionState, setConnectionState] = useState<"connecting" | "connected" | "reconnecting">("connecting");
  const [isLoadingConversation, setIsLoadingConversation] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const streamControllerRef = useRef<AbortController | null>(null);
  const socketRef = useRef<WebSocket | null>(null);
  const sessionRef = useRef(0);
  const mountedRef = useRef(true);
  const sendingRef = useRef(false);
  const latestMessageIdRef = useRef<string | undefined>(undefined);
  const documentsRef = useRef(new ConversationDocumentTracker());
  const activeConversationIdRef = useRef<string | null>(null);
  const audioUrlCacheRef = useRef(new Map<string, string>());
  const token = useAuthStore((state) => state.token);
  const userId = useAuthStore((state) => state.user?.id);
  const conversationType = conversation?.type;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      streamControllerRef.current?.abort();
      socketRef.current?.close();
    };
  }, []);

  const reset = useCallback(() => {
    sessionRef.current += 1;
    streamControllerRef.current?.abort();
    streamControllerRef.current = null;
    socketRef.current?.close();
    socketRef.current = null;
    sendingRef.current = false;
    latestMessageIdRef.current = undefined;
    activeConversationIdRef.current = null;
    audioUrlCacheRef.current.forEach((url) => URL.revokeObjectURL(url));
    audioUrlCacheRef.current.clear();
    documentsRef.current = new ConversationDocumentTracker();
    setConversation(null);
    setConversationId(null);
    setMessages([]);
    setConversationDocuments([]);
    setDocumentsSyncPending(false);
    setIsDocumentStatusLoading(false);
    setError(null);
    setIsSending(false);
    setActivities({});
    setConnectionState("connecting");
    setIsLoadingConversation(false);
    return sessionRef.current;
  }, []);

  /**
   * Event handlers shared by a turn this tab started (`streamChat`) and a turn it re-attached to (`attachToTurn`).
   * `pendingId` is the id of the in-progress assistant message in `messages`; `replyId` keys its agent activity.
   */
  const buildStreamHandlers = useCallback((
    replyId: string,
    pendingId: string,
    active: () => boolean,
    targetIdRef: { current: string | null },
  ): ChatStreamHandlers => ({
    onStart: (id) => {
      if (!active()) return;
      targetIdRef.current = id;
      setConversationId(id);
      activeConversationIdRef.current = id;
    },
    onSnapshot: (snapshot) => {
      if (!active()) return;
      const steps = hydrateAgentSteps(snapshot.steps) ?? [];
      const running = [...steps].reverse().find((step) => step.state === "running");
      setActivities((current) => ({
        ...current,
        [replyId]: { status: running ? { status: running.status, tool: running.tool, args: running.args } : null, steps },
      }));
      setMessages((current) => current.map((item) => item.id === pendingId ? { ...item, content: snapshot.content, artifacts: snapshot.artifacts } : item));
    },
    onStatus: (status) => {
      if (!active()) return;
      setActivities((current) => {
        const prev = current[replyId];
        const nextSteps = recordAgentStep(prev?.steps ?? [], status);
        return { ...current, [replyId]: { status, steps: nextSteps } };
      });
    },
    onArtifact: (artifact) => {
      if (!active()) return;
      setMessages((current) => current.map((item) => {
        if (item.id !== pendingId) return item;
        const known = item.artifacts ?? [];
        const id = (artifact as { query_id?: string }).query_id;
        const idx = id ? known.findIndex((a) => (a as { query_id?: string }).query_id === id) : -1;
        if (idx === -1) return { ...item, artifacts: [...known, artifact] };
        // Same query_id re-streamed (present_accounting_result flipped role to "final"): update in place.
        const next = known.slice();
        next[idx] = artifact;
        return { ...item, artifacts: next };
      }));
    },
    onDelta: (delta) => {
      if (!active()) return;
      setActivities((current) => {
        const prev = current[replyId];
        if (!prev) return current;
        const genStatus: AgentStatus = { status: "generating" };
        return { ...current, [replyId]: { status: genStatus, steps: recordAgentStep(prev.steps, genStatus) } };
      });
      setMessages((current) => current.map((item) => item.id === pendingId ? { ...item, content: item.content + delta } : item));
    },
    onDone: (sources, messageId, artifacts, unverifiedNumbers, status) => {
      if (!active()) return;
      let finalSteps: AgentStep[] = [];
      setActivities((current) => {
        const prev = current[replyId];
        finalSteps = completeAgentSteps(prev?.steps ?? []);
        const next = { ...current };
        delete next[replyId];
        return next;
      });
      setMessages((current) => current.map((item) =>
        item.id === pendingId ? { ...item, id: messageId, sources, artifacts, steps: finalSteps, unverified_numbers: unverifiedNumbers, status: (status as MessageStatus | undefined) ?? "completed" } : item
      ));
      const targetId = targetIdRef.current;
      if (targetId) void chatApi.getConversation(targetId).then((detail) => { if (active()) setConversation(detail); }).catch(() => {});
      window.dispatchEvent(new Event("orbit:conversations-changed"));
    },
    onError: (message) => {
      if (!active()) return;
      setError(message);
      setActivities((current) => {
        const prev = current[replyId];
        if (!prev) return current;
        return { ...current, [replyId]: { status: prev.status, steps: failAgentSteps(prev.steps) } };
      });
    },
  }), []);

  /**
   * The server is still writing this reply (we left the page, reloaded, or opened the chat from another tab).
   * Show it as the pending message and follow it live; if the connection drops, retry before giving up and re-syncing.
   */
  const attachToRunningReply = useCallback(async (id: string, reply: ChatMessage, session: number) => {
    const controller = new AbortController();
    streamControllerRef.current = controller;
    const active = () => mountedRef.current && session === sessionRef.current && !controller.signal.aborted;
    const pendingId = `pending-${reply.id}`;
    const steps = reply.steps ?? [];
    setMessages((current) => current.map((item) => item.id === reply.id ? { ...item, id: pendingId } : item));
    setActivities({ [reply.id]: { status: null, steps } });
    const targetIdRef = { current: id as string | null };
    let settled = false;
    let dropped = false;
    const base = buildStreamHandlers(reply.id, pendingId, active, targetIdRef);
    const handlers: ChatStreamHandlers = {
      ...base,
      onDone: (...args) => { settled = true; base.onDone?.(...args); },
      onIdle: () => { settled = true; },
      onError: () => { dropped = true; }, // a dropped connection is retried below, not shown as an error
    };
    for (let attempt = 0; attempt < 4 && active() && !settled; attempt += 1) {
      dropped = false;
      await attachToTurn(id, reply.id, handlers, controller.signal);
      if (!settled && active()) await new Promise((resolve) => setTimeout(resolve, 1500));
    }
    if (!active()) return;
    if (streamControllerRef.current === controller) streamControllerRef.current = null;
    if (!settled || dropped) {
      // Could not follow it live: fall back to whatever the server has saved.
      try {
        const detail = await chatApi.getConversation(id);
        if (active()) { setConversation(detail); setMessages(detail.messages); }
      } catch { /* keep what is shown */ }
    }
    if (active()) {
      setActivities({});
      setMessages((current) => current.some((item) => item.id === pendingId) ? settlePending(current) : current);
    }
  }, [buildStreamHandlers]);

  const loadConversation = useCallback(async (id: string) => {
    const session = reset();
    setIsLoadingConversation(true);
    try {
      const [detail, documents] = await Promise.all([
        chatApi.getConversation(id),
        chatApi.listDocuments(id).catch(() => null),
      ]);
      if (!mountedRef.current || session !== sessionRef.current) return;
      setConversation(detail);
      setConversationId(detail.id);
      activeConversationIdRef.current = detail.id;
      setMessages(detail.messages);
      const running = detail.type === "personal" ? detail.messages.findLast((message) => message.sender_type === "assistant" && message.status === "generating") : undefined;
      if (running) void attachToRunningReply(detail.id, running, session);
      setConversationDocuments(documentsRef.current.merge(documents ?? []));
      setDocumentsSyncPending(documents === null);
      setIsDocumentStatusLoading(documents === null);
      latestMessageIdRef.current = detail.messages.at(-1)?.id;
    } catch (err) {
      if (mountedRef.current && session === sessionRef.current) setError(friendlyErrorMessage(err, "بارگذاری گفتگو ناموفق بود."));
    } finally {
      if (mountedRef.current && session === sessionRef.current) setIsLoadingConversation(false);
    }
  }, [attachToRunningReply, reset]);

  const startNewConversation = useCallback(() => { reset(); }, [reset]);

  const syncDocuments = useCallback(async (id: string, session: number) => {
    const active = () => mountedRef.current && session === sessionRef.current;
    try {
      const documents = await chatApi.listDocuments(id);
      if (active()) {
        setConversationDocuments(documentsRef.current.merge(documents));
        setDocumentsSyncPending(false);
        setIsDocumentStatusLoading(false);
      }
    } catch {
      // Retry even if the initial list or error-detail request failed and no
      // processing document is currently known.
      if (active()) setDocumentsSyncPending(true);
    }
  }, []);

  /** Ready files waiting in the composer: they leave with the next message. */
  const takeAttachments = useCallback(
    () => documentsRef.current.pending(userId).filter((document) => document.status === "ready"),
    [userId],
  );
  const markSent = useCallback((ids: string[], messageId: string) => {
    if (ids.length) setConversationDocuments(documentsRef.current.markSent(ids, messageId));
  }, []);
  const unmarkSent = useCallback((ids: string[]) => {
    if (ids.length) setConversationDocuments(documentsRef.current.unmarkSent(ids));
  }, []);

  useEffect(() => {
    if (!conversationId || !conversationType || !token) return;
    const isGroupConversation = conversationType === "project_group";
    const session = sessionRef.current;
    let stopped = false;
    let retryTimer: ReturnType<typeof setTimeout> | undefined;
    let socket: WebSocket;
    const active = () => mountedRef.current && !stopped && session === sessionRef.current;
    const receiveMessage = (message: ChatMessage) => {
      latestMessageIdRef.current = message.id;
      if (message.attachments?.length) {
        const known = new Set(documentsRef.current.snapshot.map((document) => document.id));
        const ids = message.attachments.map((attachment) => attachment.id);
        markSent(ids, message.id);
        if (ids.some((id) => !known.has(id))) void syncDocuments(conversationId, session);
      }
      if (message.sender_type === "assistant" && message.reply_to_message_id) {
        let finalSteps: AgentStep[] = [];
        setActivities((current) => {
          const prev = current[message.reply_to_message_id!];
          finalSteps = completeAgentSteps(prev?.steps ?? []);
          const next = { ...current };
          delete next[message.reply_to_message_id!];
          return next;
        });
        setMessages((current) => addMessage(current, { ...message, steps: hydrateAgentSteps(message.steps) ?? finalSteps }));
        return;
      }
      setMessages((current) => addMessage(current, message));
    };
    const connect = () => {
      if (!active()) return;
      try {
        const currentToken = localStorage.getItem("auth_token") ?? token;
        socket = new WebSocket(chatApi.websocketUrl(conversationId, currentToken));
        socketRef.current = socket;
        socket.onopen = async () => {
          if (!active()) return;
          setConnectionState("connected");
          const documentSync = syncDocuments(conversationId, session);
          if (isGroupConversation) {
            try {
              const missed = await chatApi.listMessages(conversationId, latestMessageIdRef.current);
              if (active()) missed.forEach(receiveMessage);
            } catch (err) {
              if (active()) setError(friendlyErrorMessage(err, "همگام‌سازی پیام‌ها ناموفق بود."));
            }
          }
          await documentSync;
        };
        socket.onmessage = (event) => {
          if (!active()) return;
          let payload: GroupEvent;
          try { payload = JSON.parse(event.data) as GroupEvent; } catch { return; }
          if (!payload || typeof payload !== "object") return;
          if (payload.event === "document_status") {
            const known = documentsRef.current.snapshot.some((document) => document.id === payload.document_id);
            if (!documentsRef.current.receive(payload)) return;
            setConversationDocuments(documentsRef.current.snapshot);
            if (payload.status === "failed" || !known) {
              void syncDocuments(conversationId, session);
            }
          } else if (isGroupConversation && payload.event === "message" && payload.message) {
            receiveMessage(payload.message);
          } else if (isGroupConversation && payload.event === "message_updated" && payload.message) {
            // A voice message's transcript filled in after a retry: swap the row in place.
            setMessages((current) => current.map((item) => item.id === payload.message.id ? payload.message : item));
          } else if (isGroupConversation && payload.event === "assistant_start") {
            const initialStatus: AgentStatus = { status: "preparing" };
            const initialSteps = recordAgentStep([], initialStatus);
            setActivities((current) => ({
              ...current,
              [payload.reply_to_message_id]: { status: initialStatus, steps: initialSteps },
            }));
            setMessages((current) => current.some((item) => item.id === `pending-${payload.reply_to_message_id}`) ? current : [...current, pendingMessage(payload.reply_to_message_id)]);
          } else if (isGroupConversation && payload.event === "assistant_status") {
            const status = normalizeAgentStatus(payload);
            if (status) {
              setActivities((current) => {
                const prev = current[payload.reply_to_message_id];
                const nextSteps = recordAgentStep(prev?.steps ?? [], status);
                return { ...current, [payload.reply_to_message_id]: { status, steps: nextSteps } };
              });
            }
          } else if (isGroupConversation && payload.event === "assistant_delta") {
            setActivities((current) => {
              const prev = current[payload.reply_to_message_id];
              if (!prev) return current;
              const genStatus: AgentStatus = { status: "generating" };
              const nextSteps = recordAgentStep(prev.steps, genStatus);
              return { ...current, [payload.reply_to_message_id]: { status: genStatus, steps: nextSteps } };
            });
            setMessages((current) => {
              const pending = pendingMessage(payload.reply_to_message_id);
              return current.some((item) => item.id === pending.id)
                ? current.map((item) => item.id === pending.id ? { ...item, content: item.content + payload.delta } : item)
                : [...current, { ...pending, content: payload.delta }];
            });
          }
        };
        socket.onclose = () => {
          if (!active()) return;
          setConnectionState("reconnecting");
          if (isGroupConversation) {
            setActivities({});
            // Catch-up will restore final messages after reconnection.
            setMessages((current) => current.filter((message) => !message.id.startsWith("pending-")));
          }
          retryTimer = setTimeout(connect, 2500);
        };
      } catch (err) {
        if (active()) {
          setConnectionState("reconnecting");
          setError(friendlyErrorMessage(err, "اتصال گفتگو ناموفق بود."));
          retryTimer = setTimeout(connect, 2500);
        }
      }
    };
    connect();
    return () => {
      stopped = true;
      if (retryTimer) clearTimeout(retryTimer);
      socket?.close();
    };
  }, [conversationId, conversationType, token, syncDocuments, markSent]);

  const isAnyDocumentProcessing = conversationDocuments.some((document) => document.status === "processing");
  // Only the files about to be sent hold the composer back.
  const hasProcessingDocuments = pendingDocuments(conversationDocuments, userId).some((document) => document.status === "processing");

  useEffect(() => {
    if (!conversationId || (!isAnyDocumentProcessing && !documentsSyncPending)) return;
    const session = sessionRef.current;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const poll = async () => {
      await syncDocuments(conversationId, session);
      if (!cancelled) timer = setTimeout(poll, 3000);
    };
    timer = setTimeout(poll, 3000);
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [conversationId, isAnyDocumentProcessing, documentsSyncPending, syncDocuments]);

  const registerDocument = useCallback((document: Document) => {
    if (!mountedRef.current || document.conversation_id !== activeConversationIdRef.current) return;
    setConversationDocuments(documentsRef.current.merge([document]));
  }, []);

  const removeDocument = useCallback(async (document: Document) => {
    const id = activeConversationIdRef.current;
    if (!id) return;
    const session = sessionRef.current;
    setConversationDocuments(documentsRef.current.remove(document.id));
    try {
      await chatApi.removeDocument(id, document.id);
    } catch (err) {
      if (!mountedRef.current || session !== sessionRef.current) return;
      setConversationDocuments(documentsRef.current.restore(document));
      setError(friendlyErrorMessage(err, "حذف فایل ناموفق بود."));
    }
  }, []);

  const sendMessage = useCallback(async (text: string, linkedProjectId: string | null = null, reasoningEffort?: ReasoningEffort) => {
    if (sendingRef.current || isLoadingConversation || isDocumentStatusLoading) return;
    if (documentsRef.current.pending(userId).some((document) => document.status === "processing")) return;
    const attached = takeAttachments();
    const attachmentIds = attached.map((document) => document.id);
    if (!text.trim() && !attached.length) return;
    const session = sessionRef.current;
    sendingRef.current = true;
    setIsSending(true);
    setError(null);
    if (conversation?.type === "project_group" && conversationId) {
      try {
        const message = await chatApi.postGroupMessage(conversationId, text, reasoningEffort, attachmentIds);
        if (!mountedRef.current || session !== sessionRef.current) return;
        latestMessageIdRef.current = message.id;
        markSent(attachmentIds, message.id);
        setMessages((current) => addMessage(current, message));
      } catch (err) {
        if (mountedRef.current && session === sessionRef.current) setError(friendlyErrorMessage(err, "ارسال پیام ناموفق بود."));
      } finally {
        if (mountedRef.current && session === sessionRef.current) { sendingRef.current = false; setIsSending(false); }
      }
      return;
    }
    const controller = new AbortController();
    streamControllerRef.current = controller;
    const active = () => mountedRef.current && session === sessionRef.current && !controller.signal.aborted;
    let targetId = conversationId;
    try {
      if (!targetId && linkedProjectId) {
        const created = await chatApi.createPersonal(linkedProjectId);
        if (!active()) return;
        targetId = created.id;
        setConversation(created);
        setConversationId(created.id);
        activeConversationIdRef.current = created.id;
        window.dispatchEvent(new Event("orbit:conversations-changed"));
      }
      const replyId = generateUUID();
      const userMessage: ChatMessage = { id: `local-${replyId}`, sender_type: "user", sender_id: null, content: text, sources: [], artifacts: [], attachments: attached.map(toAttachment), reply_to_message_id: null, created_at: new Date().toISOString() };
      markSent(attachmentIds, userMessage.id);
      const assistantMessage = { ...pendingMessage(replyId), reply_to_message_id: null };
      setMessages((current) => [...current, userMessage, assistantMessage]);
      const initialStatus: AgentStatus = { status: "preparing" };
      const initialSteps = recordAgentStep([], initialStatus);
      setActivities({ [replyId]: { status: initialStatus, steps: initialSteps } });
      const targetIdRef = { current: targetId };
      let accepted = false;
      const base = buildStreamHandlers(replyId, assistantMessage.id, active, targetIdRef);
      await streamChat(text, targetId, { ...base, onStart: (...args) => { accepted = true; base.onStart?.(...args); } }, controller.signal, reasoningEffort, attachmentIds);
      if (!accepted && attachmentIds.length && targetId && mountedRef.current && session === sessionRef.current) {
        // Not acknowledged: give the files back, then let the server say whether it did take them.
        unmarkSent(attachmentIds);
        setMessages((current) => current.flatMap((item) => item.id !== userMessage.id ? [item] : item.content ? [{ ...item, attachments: [] }] : []));
        void syncDocuments(targetId, session);
      }
    } catch (err) {
      if (active()) setError(friendlyErrorMessage(err, "ارسال پیام ناموفق بود."));
    } finally {
      if (mountedRef.current && session === sessionRef.current && streamControllerRef.current === controller) {
        streamControllerRef.current = null;
        sendingRef.current = false;
        setIsSending(false);
        setActivities({});
        setMessages(settlePending);
      }
    }
  }, [buildStreamHandlers, conversation, conversationId, isLoadingConversation, isDocumentStatusLoading, userId, takeAttachments, markSent, unmarkSent, syncDocuments]);

  /** Attaches this tab to a personal turn the server just started for a voice message (or its retry). */
  const followPersonalReply = useCallback(async (targetId: string, assistantMessageId: string, session: number) => {
    const replyId = generateUUID();
    const pending = pendingMessage(replyId);
    pending.reply_to_message_id = null;
    setMessages((current) => [...current, pending]);
    const initialStatus: AgentStatus = { status: "preparing" };
    setActivities({ [replyId]: { status: initialStatus, steps: recordAgentStep([], initialStatus) } });
    const controller = new AbortController();
    streamControllerRef.current = controller;
    const active = () => mountedRef.current && session === sessionRef.current && !controller.signal.aborted;
    const targetIdRef = { current: targetId };
    await attachToTurn(targetId, assistantMessageId, buildStreamHandlers(replyId, pending.id, active, targetIdRef), controller.signal);
  }, [buildStreamHandlers]);

  const sendVoice = useCallback(async (voice: RecordedVoice, linkedProjectId: string | null = null, reasoningEffort?: ReasoningEffort) => {
    if (sendingRef.current || isLoadingConversation || isDocumentStatusLoading) return;
    if (documentsRef.current.pending(userId).some((document) => document.status === "processing")) return;
    const attached = takeAttachments();
    const attachmentIds = attached.map((document) => document.id);
    const session = sessionRef.current;
    const isGroup = conversation?.type === "project_group";
    sendingRef.current = true;
    setIsSending(true);
    setError(null);
    const optimisticId = `local-voice-${generateUUID()}`;
    // Telegram-style: the voice bubble appears instantly (playable from the local blob) with a
    // shimmering transcript placeholder until the server's STT round-trip replaces it.
    const optimistic: ChatMessage = {
      id: optimisticId,
      sender_type: "user",
      sender_id: null,
      content: "",
      sources: [],
      artifacts: [],
      attachments: attached.map(toAttachment),
      reply_to_message_id: null,
      created_at: new Date().toISOString(),
      audio_duration_seconds: voice.durationSeconds,
      audio_peaks: voice.peaks,
      transcription_status: null,
      isTranscribing: true,
      localAudioUrl: voice.localUrl,
    };
    setMessages((current) => [...current, optimistic]);
    markSent(attachmentIds, optimisticId);
    let uploaded = false;
    let controller: AbortController | null = null;
    try {
      let targetId = conversationId;
      if (!targetId && !isGroup) {
        // Like the document-upload flow: recording from a fresh chat screen
        // auto-creates the personal conversation (optionally project-linked).
        const created = await chatApi.createPersonal(linkedProjectId);
        if (!mountedRef.current || session !== sessionRef.current) return;
        targetId = created.id;
        setConversation(created);
        setConversationId(created.id);
        activeConversationIdRef.current = created.id;
        window.dispatchEvent(new Event("orbit:conversations-changed"));
      }
      if (!targetId) throw new Error("no conversation");

      const response = await chatApi.uploadVoice(targetId, voice.wav, voice.durationSeconds, voice.peaks, reasoningEffort, attachmentIds);
      uploaded = true;
      if (!mountedRef.current || session !== sessionRef.current) return;
      audioUrlCacheRef.current.set(response.message.id, voice.localUrl);
      setMessages((current) => current.map((item) => item.id === optimisticId ? response.message : item));

      if (isGroup) {
        // The websocket echo (and any @bot reply) arrives over the existing socket; ids dedupe.
        latestMessageIdRef.current = response.message.id;
        window.dispatchEvent(new Event("orbit:conversations-changed"));
        return;
      }
      if (!response.turn_started || !response.assistant_message_id) {
        // STT failed (retry chip on the bubble) or another turn was streaming: no reply to attach to.
        return;
      }
      controller = new AbortController();
      streamControllerRef.current = controller;
      await followPersonalReply(targetId, response.assistant_message_id, session);
    } catch (err) {
      if (mountedRef.current && session === sessionRef.current) {
        setError(friendlyErrorMessage(err, "ارسال پیام صوتی ناموفق بود."));
        setMessages((current) => current.filter((item) => item.id !== optimisticId));
        URL.revokeObjectURL(voice.localUrl);
        if (!uploaded) unmarkSent(attachmentIds);
      }
    } finally {
      if (mountedRef.current && session === sessionRef.current) {
        if (controller && streamControllerRef.current === controller) streamControllerRef.current = null;
        sendingRef.current = false;
        setIsSending(false);
        setActivities({});
        setMessages(settlePending);
      }
    }
  }, [conversation, conversationId, followPersonalReply, isLoadingConversation, isDocumentStatusLoading, userId, takeAttachments, markSent, unmarkSent]);

  const retryTranscription = useCallback(async (message: ChatMessage) => {
    const id = activeConversationIdRef.current;
    if (!id || sendingRef.current) return;
    const session = sessionRef.current;
    sendingRef.current = true;
    setIsSending(true);
    setError(null);
    try {
      const response = await chatApi.retryTranscription(id, message.id);
      if (!mountedRef.current || session !== sessionRef.current) return;
      setMessages((current) => current.map((item) => item.id === message.id ? response.message : item));
      if (conversationType !== "project_group" && response.turn_started && response.assistant_message_id) {
        await followPersonalReply(id, response.assistant_message_id, session);
      }
    } catch (err) {
      if (mountedRef.current && session === sessionRef.current) setError(friendlyErrorMessage(err, "تبدیل مجدد پیام صوتی ناموفق بود."));
    } finally {
      if (mountedRef.current && session === sessionRef.current) {
        sendingRef.current = false;
        setIsSending(false);
        setActivities({});
        setMessages(settlePending);
      }
    }
  }, [conversationType, followPersonalReply]);

  /** Playable URL for a voice clip: the local blob for optimistic sends, fetched+blob-cached otherwise. */
  const getAudioUrl = useCallback(async (message: ChatMessage): Promise<string> => {
    if (message.localAudioUrl) return message.localAudioUrl;
    const cached = audioUrlCacheRef.current.get(message.id);
    if (cached) return cached;
    const id = activeConversationIdRef.current;
    if (!id) throw new Error("no conversation");
    const blob = await chatApi.fetchMessageAudio(id, message.id);
    const url = URL.createObjectURL(blob);
    audioUrlCacheRef.current.set(message.id, url);
    return url;
  }, []);

  const stopResponse = useCallback(() => {
    const detach = () => {
      streamControllerRef.current?.abort();
      setActivities({});
      setMessages(settlePending);
    };
    const id = activeConversationIdRef.current;
    if (!id || conversationType === "project_group") { detach(); return; }
    // The server owns the turn now: ask it to stop and keep the stream open, it delivers the saved partial answer as `done`.
    chatApi.stopTurn(id).then((result) => { if (!result.stopped) detach(); }).catch(detach);
  }, [conversationType]);

  const linkProject = useCallback(async (projectId: string | null) => {
    if (!conversationId) return;
    const session = sessionRef.current;
    const updated = await chatApi.linkProject(conversationId, projectId);
    if (mountedRef.current && session === sessionRef.current) setConversation(updated);
    window.dispatchEvent(new Event("orbit:conversations-changed"));
  }, [conversationId]);

  const renameConversation = useCallback(async (title: string) => {
    if (!conversation) return;
    const session = sessionRef.current;
    const updated = await chatApi.renameConversation(conversation, title);
    if (mountedRef.current && session === sessionRef.current) setConversation(updated);
    window.dispatchEvent(new Event("orbit:conversations-changed"));
  }, [conversation]);

  const agentActivities: AgentActivity[] = Object.entries(activities).map(([replyId, data]) => ({
    replyId,
    status: data.status,
    steps: data.steps,
  }));
  return {
    conversation, conversationId, messages, conversationDocuments, hasProcessingDocuments, isDocumentStatusLoading, isStreaming: isSending || agentActivities.length > 0,
    isSending, agentActivities, connectionState, isLoadingConversation, error, setError,
    sendMessage, sendVoice, retryTranscription, getAudioUrl, loadConversation, startNewConversation, linkProject, renameConversation, stopResponse, registerDocument, removeDocument,
  };
}
