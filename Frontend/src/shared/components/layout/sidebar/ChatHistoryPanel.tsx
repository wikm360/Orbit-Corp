"use client";

import { Pencil, Users } from "lucide-react";
import { useRouter, useSearchParams, usePathname } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { chatApi } from "@/features/chat/api/chatApi";
import type { Conversation } from "@/features/chat/types";
import { cn } from "@/shared/lib/utils";
import { loadWorkspace } from "@/shared/lib/workspaceApi";
import type { Project, User } from "@/shared/types";

import { Icon } from "./icons";

interface ChatHistoryPanelProps {
  user: User | null;
  onClose: () => void;
  /** Load the history even when the current page is not /chat (the mobile drawer lists it from any section). */
  loadEverywhere?: boolean;
}

/**
 * Sub-sidebar content for the chat section: new-chat actions, search, and the conversation history grouped by
 * project. Owns its own data loading, so it only fetches while the chat section is on screen.
 */
export function ChatHistoryPanel({ user, onClose, loadEverywhere = false }: ChatHistoryPanelProps) {
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();
  const activeConversationId = searchParams.get("conversation");
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [openProjectIds, setOpenProjectIds] = useState<Set<string>>(new Set());
  const [isLoading, setIsLoading] = useState(false);
  const [hasError, setHasError] = useState(false);
  const [search, setSearch] = useState("");
  const normalizedSearch = search.trim().toLocaleLowerCase("fa-IR");

  const { projectSections, otherConversations, hasVisibleResult } = useMemo(() => {
    const projectIds = new Set(projects.map((project) => project.id));
    const matchesConversation = (conversation: Conversation) =>
      !normalizedSearch || conversation.title.toLocaleLowerCase("fa-IR").includes(normalizedSearch);
    const sections = projects.map((project) => {
      const conversationsForProject = conversations.filter(
        (conversation) => (conversation.project_id || conversation.linked_project_id) === project.id
      );
      const projectMatches = project.name.toLocaleLowerCase("fa-IR").includes(normalizedSearch);
      const visibleConversations = projectMatches
        ? conversationsForProject
        : conversationsForProject.filter(matchesConversation);
      return {
        project,
        conversations: conversationsForProject,
        visibleConversations,
        isVisible: !normalizedSearch || projectMatches || visibleConversations.length > 0,
      };
    });
    const other = conversations.filter((conversation) => {
      const projectId = conversation.project_id || conversation.linked_project_id;
      return (!projectId || !projectIds.has(projectId)) && matchesConversation(conversation);
    });
    return {
      projectSections: sections,
      otherConversations: other,
      hasVisibleResult: sections.some((section) => section.isVisible) || other.length > 0,
    };
  }, [conversations, normalizedSearch, projects]);

  const loadConversations = useCallback(async () => {
    if (!loadEverywhere && pathname !== "/chat") return;
    setIsLoading(true);
    try {
      const [items, workspace] = await Promise.all([
        chatApi.listConversations(),
        user ? loadWorkspace(user) : Promise.resolve(null),
      ]);
      setConversations(items);
      setProjects(workspace?.projects ?? []);
      const activeConversation = items.find((item) => item.id === activeConversationId);
      const activeProjectId = activeConversation?.project_id || activeConversation?.linked_project_id;
      if (activeProjectId) {
        setOpenProjectIds((current) => {
          if (current.has(activeProjectId)) return current;
          const next = new Set(current);
          next.add(activeProjectId);
          return next;
        });
      }
      setHasError(false);
    } catch {
      setHasError(true);
    } finally {
      setIsLoading(false);
    }
  }, [activeConversationId, loadEverywhere, pathname, user]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadConversations(), 0);
    return () => window.clearTimeout(timer);
  }, [activeConversationId, loadConversations]);

  useEffect(() => {
    const refresh = () => void loadConversations();
    window.addEventListener("orbit:conversations-changed", refresh);
    return () => window.removeEventListener("orbit:conversations-changed", refresh);
  }, [loadConversations]);

  // While any reply is still being written server-side (possibly in a chat we left), keep the list's live dots fresh.
  const hasActiveTurn = conversations.some((conversation) => conversation.has_active_turn);
  useEffect(() => {
    if (!hasActiveTurn || (!loadEverywhere && pathname !== "/chat")) return;
    const timer = window.setInterval(() => void loadConversations(), 5000);
    return () => window.clearInterval(timer);
  }, [hasActiveTurn, loadConversations, loadEverywhere, pathname]);

  function startNewConversation() {
    router.push(`/chat?new=${Date.now()}`);
    onClose();
  }

  function toggleProject(projectId: string) {
    setOpenProjectIds((current) => {
      const next = new Set(current);
      if (next.has(projectId)) next.delete(projectId);
      else next.add(projectId);
      return next;
    });
  }

  function selectConversation(conversationId: string) {
    router.push(`/chat?conversation=${conversationId}`);
    onClose();
  }

  function conversationButton(conversation: Conversation) {
    return (
      <div key={conversation.id} className={cn("orbit-conversation-row", conversation.id === activeConversationId && "orbit-conversation-row--active")}>
        <button type="button" aria-label={conversation.title} onClick={() => selectConversation(conversation.id)} className="orbit-conversation-row__open">
          <Icon name={conversation.type === "project_group" ? "workspace" : "chat"} className="h-3.5 w-3.5 text-slate-500" />
          <span className="min-w-0 flex-1 truncate">{conversation.title}</span>
          {conversation.type === "project_group" && <span aria-hidden="true" className="h-1.5 w-1.5 shrink-0 rounded-full bg-teal-400" />}
          {conversation.has_active_turn && <span role="status" aria-label="دستیار در حال پاسخ‌گویی است" title="در حال پاسخ‌گویی…" className="orbit-conversation-row__live" />}
        </button>
        {conversation.id === activeConversationId && <button type="button" aria-label="ویرایش عنوان گفتگو" title="ویرایش عنوان گفتگو" onClick={() => window.dispatchEvent(new Event("orbit:rename-conversation"))} className="orbit-conversation-row__edit"><Pencil className="h-3 w-3" /></button>}
      </div>
    );
  }

  return (
    <>
      <div className="mb-4 mt-0 flex gap-2">
        <button type="button" onClick={startNewConversation} className="hp-chat-new-button">
          <Icon name="plus" className="h-4 w-4" />
          <span>گفتگوی جدید</span>
        </button>
        <button type="button" onClick={() => window.dispatchEvent(new Event("orbit:create-group"))} className="orbit-sidebar-icon-action" aria-label="گفتگوی گروهی جدید" title="گفتگوی گروهی جدید"><Users className="h-4 w-4" /></button>
      </div>

      <div className="my-5 h-px bg-white/10" />

      <div className="min-h-0 flex-1">
        <div className="flex h-full min-h-0 flex-col">
          <div className="flex items-center justify-between px-3 pb-2">
            <span className="text-xs font-medium text-slate-400">گفتگوها</span>
          </div>
          <label className="mx-1 mb-3 flex items-center gap-2 rounded-lg border border-white/10 bg-white/[0.03] px-2.5 py-2 text-slate-400">
            <Icon name="search" className="h-3.5 w-3.5" />
            <input aria-label="جست‌وجوی گفتگوها" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="جست‌وجو" className="min-w-0 flex-1 bg-transparent text-[11px] text-slate-200 outline-none placeholder:text-slate-500" />
          </label>
          <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-1 pb-2">
            {isLoading && conversations.length === 0 && projects.length === 0 && (
              <div className="space-y-2 px-2 py-1" aria-label="در حال دریافت گفتگوها">
                {[0, 1, 2].map((item) => <div key={item} className="h-8 animate-pulse rounded-lg bg-black/[0.045]" />)}
              </div>
            )}
            {!isLoading && hasError && (
              <button type="button" onClick={() => void loadConversations()} className="w-full rounded-xl px-3 py-3 text-right text-xs leading-5 text-red-600 hover:bg-red-50">
                دریافت تاریخچه ناموفق بود؛ تلاش دوباره
              </button>
            )}
            {!isLoading && !hasError && conversations.length === 0 && projects.length === 0 && (
              <p className="px-3 py-3 text-xs leading-6 text-slate-400">پروژه‌ها و گفتگوهای شما اینجا نمایش داده می‌شوند.</p>
            )}
            {!isLoading && !hasError && normalizedSearch && !hasVisibleResult && <p className="px-3 py-4 text-xs text-slate-400">پروژه یا گفتگویی با این عنوان پیدا نشد.</p>}

            {!hasError && projectSections.some((section) => section.isVisible) && (
              <div className="mb-3">
                <p className="px-2 pb-1.5 text-[10px] font-medium tracking-wide text-slate-500">پروژه‌ها</p>
                <div className="space-y-1">
                  {projectSections.filter((section) => section.isVisible).map(({ project, conversations: projectConversations, visibleConversations }) => {
                    const isExpanded = Boolean(normalizedSearch) || openProjectIds.has(project.id);
                    const regionId = `project-conversations-${project.id}`;
                    return (
                      <section key={project.id} className="rounded-xl border border-white/[0.04] bg-black/[0.04]">
                        <button
                          type="button"
                          aria-expanded={isExpanded}
                          aria-controls={regionId}
                          onClick={() => toggleProject(project.id)}
                          className={cn(
                            "flex w-full items-center gap-2 rounded-xl px-2.5 py-2.5 text-right text-xs font-medium text-slate-300 transition hover:bg-white/[0.06] hover:text-white",
                            isExpanded && "text-white"
                          )}
                        >
                          <span className={cn("grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-white/[0.06] text-slate-400", isExpanded && "bg-teal-500/15 text-teal-300")}>
                            <Icon name="folder" className="h-4 w-4" />
                          </span>
                          <span className="min-w-0 flex-1 truncate">{project.name}</span>
                          <span className="min-w-5 rounded-full bg-white/[0.06] px-1.5 py-0.5 text-center text-[9px] text-slate-500">{projectConversations.length.toLocaleString("fa-IR")}</span>
                          <Icon name="chevron" className={cn("h-3.5 w-3.5 text-slate-500 transition-transform", isExpanded && "rotate-180")} />
                        </button>
                        {isExpanded && (
                          <div id={regionId} className="mx-2 mb-2 border-r border-white/10 pr-2">
                            {visibleConversations.length > 0
                              ? visibleConversations.map(conversationButton)
                              : <p className="px-2 py-2 text-[11px] leading-5 text-slate-500">هنوز گفتگویی برای این پروژه ثبت نشده است.</p>}
                          </div>
                        )}
                      </section>
                    );
                  })}
                </div>
              </div>
            )}

            {!hasError && otherConversations.length > 0 && (
              <div>
                <div className="flex items-center justify-between px-2 pb-1.5">
                  <span className="text-[10px] font-medium tracking-wide text-slate-500">گفتگوهای بدون پروژه</span>
                  <span className="text-[9px] text-slate-600">{otherConversations.length.toLocaleString("fa-IR")}</span>
                </div>
                {otherConversations.map(conversationButton)}
              </div>
            )}
          </div>
        </div>
      </div>
    </>
  );
}
