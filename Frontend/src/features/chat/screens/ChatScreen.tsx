"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState, useMemo } from "react";
import { useAuthStore } from "@/features/auth/hooks/useAuthStore";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";
import { loadWorkspace, workspaceApi } from "@/shared/lib/workspaceApi";
import { Button } from "@/shared/components/ui/Button";
import { Input } from "@/shared/components/ui/Input";
import { Modal } from "@/shared/components/ui/Modal";
import { Select } from "@/shared/components/ui/Select";
import { Project } from "@/shared/types";
import { Document } from "@/features/documents/types";
import type { BatchUploadHandler } from "@/features/documents/hooks/useBatchUpload";
import { summarizeBatch, uploadFileBatches, uploadFilename } from "@/features/documents/lib/batchUpload";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { DocumentViewerModal } from "@/features/documents/components/DocumentViewerModal";
import { chatApi, REASONING_EFFORTS, type ReasoningEffort } from "../api/chatApi";
import { ChatWindow } from "../components/ChatWindow";
import { ConversationFiles } from "../components/ConversationFiles";
import { TokenQuotaBanner } from "../components/TokenQuotaBanner";
import { useChat } from "../hooks/useChat";
import type { ChatMessage, MessageAttachment, GeneratedFileArtifact } from "../types";

const REASONING_STORAGE_KEY = "orbit-chat-reasoning-effort";

export function ChatScreen() {
  const { conversation, conversationId, messages, conversationDocuments, hasProcessingDocuments, isDocumentStatusLoading, isStreaming, isSending, agentActivities, connectionState, isLoadingConversation, error, setError, sendMessage, sendVoice, retryTranscription, getAudioUrl, loadConversation, startNewConversation, linkProject, renameConversation, stopResponse, registerDocument, removeDocument } = useChat();
  const voiceHelpers = useMemo(() => ({ getAudioUrl, onRetry: (message: ChatMessage) => void retryTranscription(message) }), [getAudioUrl, retryTranscription]);
  const user = useAuthStore((state) => state.user);
  const [viewedDocument, setViewedDocument] = useState<Document | null>(null);
  const viewerSource = useMemo(() => conversationId ? {
    getFileBlob: (documentId: string) => chatApi.getDocumentBlob(conversationId, documentId),
    getPreview: (documentId: string) => chatApi.getDocumentPreview(conversationId, documentId),
  } : undefined, [conversationId]);
  const openAttachment = useCallback((attachment: MessageAttachment) => {
    const known = conversationDocuments.find((document) => document.id === attachment.id);
    setViewedDocument(known ?? { ...attachment, project_id: null, conversation_id: conversationId, uploaded_by: null });
  }, [conversationDocuments, conversationId]);
  const downloadFile = useMemo(() => conversationId
    ? (artifact: GeneratedFileArtifact) => chatApi.downloadGeneratedFile(conversationId, artifact.file_id, artifact.filename)
    : undefined, [conversationId]);
  const router = useRouter();
  const searchParams = useSearchParams();
  const lastRouteAction = useRef<string | null>(null);
  const navigationVersion = useRef(0);
  const pendingUploadConversationId = useRef<string | null>(null);
  const [composerKey, setComposerKey] = useState("initial");
  const composerKeyTimer = useRef<number | null>(null);
  const selectedConversationId = searchParams.get("conversation");
  const newConversationKey = searchParams.get("new");
  const [projects, setProjects] = useState<Project[]>([]);
  const [readOnlyProjects, setReadOnlyProjects] = useState<Project[]>([]);
  const [groupProjectId, setGroupProjectId] = useState("");
  const [newLinkedProjectId, setNewLinkedProjectId] = useState("");
  const [senderNames, setSenderNames] = useState<Record<string, string>>({});
  const [actionError, setActionError] = useState<string | null>(null);
  const [creatingGroup, setCreatingGroup] = useState(false);
  const [isUploadingDocument, setIsUploadingDocument] = useState(false);
  // Default is "none" (thinking off). "" = model default (nothing is sent), stored as "default". The control only exists when the server leaves the choice to the user
  // (LLM_REASONING_EFFORT empty); when the server forces a value — or we can't tell yet — it is hidden and the
  // request carries no effort (the server applies its own value regardless).
  const [reasoningEffort, setReasoningEffort] = useState<ReasoningEffort | "">("none");
  const [effortSelectable, setEffortSelectable] = useState(false);

  useEffect(() => {
    let cancelled = false;
    chatApi.getRuntimeSettings().then((settings) => {
      if (cancelled || settings.forced_reasoning_effort) return;
      const saved = window.localStorage.getItem(REASONING_STORAGE_KEY);
      if (saved === "default") setReasoningEffort("");
      else if (saved && (REASONING_EFFORTS as readonly string[]).includes(saved)) setReasoningEffort(saved as ReasoningEffort);
      setEffortSelectable(true);
    }).catch(() => undefined);
    return () => { cancelled = true; };
  }, []);

  const updateReasoningEffort = (value: ReasoningEffort | "") => {
    setReasoningEffort(value);
    window.localStorage.setItem(REASONING_STORAGE_KEY, value || "default");
  };
  const effortToSend = effortSelectable && reasoningEffort ? reasoningEffort : undefined;

  const [groupTitle, setGroupTitle] = useState("");
  const [groupModalOpen, setGroupModalOpen] = useState(false);
  const [titleModalOpen, setTitleModalOpen] = useState(false);
  const [titleDraft, setTitleDraft] = useState("");
  const [savingTitle, setSavingTitle] = useState(false);
  const [linkingProject, setLinkingProject] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);
  const closeGroupModal = useCallback(() => { if (!creatingGroup) setGroupModalOpen(false); }, [creatingGroup]);
  const closeTitleModal = useCallback(() => { if (!savingTitle) setTitleModalOpen(false); }, [savingTitle]);

  useEffect(() => {
    const routeAction = selectedConversationId ? `conversation:${selectedConversationId}` : newConversationKey ? `new:${newConversationKey}` : "empty";
    if (lastRouteAction.current !== routeAction) {
      // Creating a personal conversation for a file upload updates the URL as
      // part of that upload. Keep its active request and composer report alive.
      if (
        selectedConversationId &&
        (pendingUploadConversationId.current === selectedConversationId ||
          (isUploadingDocument && conversationId === selectedConversationId))
      ) {
        pendingUploadConversationId.current = null;
        lastRouteAction.current = routeAction;
        return;
      }
      pendingUploadConversationId.current = null;
      navigationVersion.current += 1;
      lastRouteAction.current = routeAction;
      if (composerKeyTimer.current !== null) window.clearTimeout(composerKeyTimer.current);
      composerKeyTimer.current = window.setTimeout(() => setComposerKey(routeAction), 0);
      setGroupModalOpen(false);
      setTitleModalOpen(false);
      setViewedDocument(null);
      setActionError(null);
      if (selectedConversationId) void loadConversation(selectedConversationId);
      else startNewConversation();
      return;
    }
    if (conversationId && !selectedConversationId) {
      lastRouteAction.current = `conversation:${conversationId}`;
      router.replace(`/chat?conversation=${conversationId}`, { scroll: false });
    }
  }, [conversationId, isUploadingDocument, loadConversation, newConversationKey, selectedConversationId, startNewConversation, router]);

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    loadWorkspace(user).then((data) => {
      if (cancelled) return;
      setProjects(data.projects);
      setReadOnlyProjects(data.readOnlyProjects);
      setGroupProjectId((current) => data.projects.some((project) => project.id === current) ? current : data.projects[0]?.id ?? "");
    }).catch((err) => { if (!cancelled) setActionError(friendlyErrorMessage(err, "دریافت پروژه‌ها ناموفق بود.")); });
    return () => { cancelled = true; };
  }, [user]);

  useEffect(() => {
    const openGroup = () => { setModalError(null); setGroupModalOpen(true); };
    const editConversation = () => {
      if (!conversation || isStreaming || linkingProject || isUploadingDocument) return;
      setTitleDraft(conversation.title);
      setModalError(null);
      setTitleModalOpen(true);
    };
    window.addEventListener("orbit:create-group", openGroup);
    window.addEventListener("orbit:rename-conversation", editConversation);
    return () => {
      window.removeEventListener("orbit:create-group", openGroup);
      window.removeEventListener("orbit:rename-conversation", editConversation);
    };
  }, [conversation, isStreaming, linkingProject, isUploadingDocument]);

  const [projectDocs, setProjectDocs] = useState<Document[]>([]);

  // Load active project documents
  const activeProjectId = conversationId ? conversation?.project_id || conversation?.linked_project_id : newLinkedProjectId;
  const [loadedDocsProjectId, setLoadedDocsProjectId] = useState("");
  useEffect(() => {
    if (!activeProjectId) {
      return;
    }
    let cancelled = false;
    documentsApi.list(activeProjectId).then((items) => {
      if (!cancelled) { setProjectDocs(items); setLoadedDocsProjectId(activeProjectId); }
    }).catch(() => {});
    return () => { cancelled = true; };
  }, [activeProjectId]);

  useEffect(() => {
    if (conversation?.type !== "project_group" || !conversation.project_id) return;
    let cancelled = false;
    workspaceApi.projectMembers(conversation.project_id).then((members) => {
      if (!cancelled) setSenderNames(Object.fromEntries(members.map((member) => [member.user.id, member.user.full_name || member.user.email])));
    }).catch(() => {});
    return () => { cancelled = true; };
  }, [conversation?.type, conversation?.project_id]);

  async function createGroup() {
    if (!groupProjectId) return;
    setCreatingGroup(true);
    setModalError(null);
    try {
      const created = await chatApi.createGroup(groupProjectId, groupTitle);
      window.dispatchEvent(new Event("orbit:conversations-changed"));
      setGroupModalOpen(false);
      setGroupTitle("");
      router.push(`/chat?conversation=${created.id}`);
    } catch (err) { setModalError(friendlyErrorMessage(err, "ایجاد گفتگوی گروهی ناموفق بود.")); }
    finally { setCreatingGroup(false); }
  }

  async function changeLinkedProject(projectId: string | null) {
    setActionError(null);
    setLinkingProject(true);
    try { await linkProject(projectId); }
    catch (err) { setActionError(friendlyErrorMessage(err, "اتصال پروژه ناموفق بود.")); }
    finally { setLinkingProject(false); }
  }

  const handleUpload: BatchUploadHandler = async (files, onBatch) => {
    const firstFile = files[0];
    if (!firstFile) return summarizeBatch([]);
    const version = navigationVersion.current;
    const active = () => version === navigationVersion.current;
    const checkActive = () => {
      if (!active()) throw new Error("گفتگو هنگام آپلود تغییر کرد.");
    };
    setIsUploadingDocument(true);
    try {
      let targetId = conversationId;
      if (!targetId) {
        const created = await chatApi.createPersonal(newLinkedProjectId || null, uploadFilename(firstFile));
        checkActive();
        targetId = created.id;
        pendingUploadConversationId.current = created.id;
        await loadConversation(created.id);
        checkActive();
        window.dispatchEvent(new Event("orbit:conversations-changed"));
      }
      const id = targetId;
      return await uploadFileBatches(files, async (batch) => {
        checkActive();
        // Preserve the existing single-file endpoint for ordinary one-file selections.
        const response = files.length === 1 && !firstFile.webkitRelativePath
          ? summarizeBatch([{ filename: firstFile.name, status: "accepted", document: (await chatApi.uploadDocument(id, firstFile)).document, error: null }])
          : await chatApi.uploadBatch(id, batch);
        checkActive();
        for (const item of response.items) if (item.status === "accepted" && item.document) registerDocument(item.document);
        return response;
      }, onBatch, active);
    } finally {
      setIsUploadingDocument(false);
    }
  };
  const availableDocs = [
    ...conversationDocuments.filter((d) => d.status === "ready").map((d) => ({ id: d.id, filename: d.filename })),
    ...(activeProjectId === loadedDocsProjectId ? projectDocs : []).map((d) => ({ id: d.id, filename: d.filename })),
  ];

  async function saveTitle() {
    if (!titleDraft.trim() || savingTitle) return;
    setSavingTitle(true);
    setModalError(null);
    try { await renameConversation(titleDraft); setTitleModalOpen(false); }
    catch (err) { setModalError(friendlyErrorMessage(err, "ذخیرهٔ عنوان ناموفق بود.")); }
    finally { setSavingTitle(false); }
  }

  const group = conversation?.type === "project_group";
  const projectName = [...projects, ...readOnlyProjects].find((project) => project.id === activeProjectId)?.name;

  return <main className="chat-surface relative flex h-full min-h-0 flex-col overflow-hidden">
    <h1 className="chat-accessibility-anchor">{conversation?.title || "دانش سازمان"}</h1>
    {group && <p className="chat-accessibility-anchor" role="status">{projectName || "گفتگوی پروژه"} · {connectionState === "connected" ? "متصل" : connectionState === "reconnecting" ? "در حال اتصال مجدد…" : "در حال اتصال…"}</p>}
    <TokenQuotaBanner />
    <ConversationFiles key={conversationId ?? "new"} documents={conversationDocuments} userId={user?.id} onOpen={openAttachment} />
    {actionError && <p role="alert" className="mx-4 mt-3 rounded-xl bg-red-50 p-3 text-xs text-red-700">{actionError}</p>}
    <div className="min-h-0 flex-1"><ChatWindow key={composerKey} messages={messages} isStreaming={isStreaming} isSending={isSending} isUploadingDocument={isUploadingDocument} isDocumentProcessing={hasProcessingDocuments} isDocumentStatusLoading={isDocumentStatusLoading} conversationDocuments={conversationDocuments} isLoadingConversation={isLoadingConversation || linkingProject} error={error} reasoningEffort={reasoningEffort} onReasoningEffortChange={effortSelectable ? updateReasoningEffort : undefined} userId={user?.id} onRemoveDocument={(document) => void removeDocument(document)} onOpenAttachment={openAttachment} onDownloadFile={downloadFile} onSend={(text) => void sendMessage(text, newLinkedProjectId || null, effortToSend)} onSendVoice={(voice) => void sendVoice(voice, newLinkedProjectId || null, effortToSend)} onVoiceError={setError} voiceHelpers={voiceHelpers} group={group} senderNames={senderNames} onUpload={handleUpload} availableDocuments={availableDocs} agentActivities={agentActivities} onStop={stopResponse} activeProjectName={projectName} projectOptions={[{ value: "", label: "بدون پروژه" }, ...projects.map((project) => ({ value: project.id, label: project.name })), ...readOnlyProjects.map((project) => ({ value: project.id, label: `${project.name} · فقط خواندنی` }))]} selectedProjectId={conversationId ? conversation?.linked_project_id ?? "" : newLinkedProjectId} onProjectChange={(projectId) => conversationId ? void changeLinkedProject(projectId || null) : setNewLinkedProjectId(projectId)} /></div>
    {viewerSource && <DocumentViewerModal source={viewerSource} document={viewedDocument} isOpen={viewedDocument !== null} onClose={() => setViewedDocument(null)} />}
    <Modal isOpen={groupModalOpen} onClose={closeGroupModal} title="گفتگوی گروهی">
      <form onSubmit={(event) => { event.preventDefault(); void createGroup(); }} className="space-y-4">
        <div><label htmlFor="group-project" className="mb-2 block text-sm font-medium text-slate-700">پروژه</label><Select id="group-project" required disabled={creatingGroup || projects.length === 0} value={groupProjectId} onValueChange={setGroupProjectId} options={projects.map((project) => ({ value: project.id, label: project.name, description: project.description }))} placeholder="پروژه‌ای در دسترس نیست" /></div>
        <Input label="عنوان گفتگو (اختیاری)" value={groupTitle} disabled={creatingGroup} onChange={(event) => setGroupTitle(event.target.value)} placeholder="مثلاً برنامه‌ریزی اسپرینت جدید" />
        {modalError && <p role="alert" className="text-xs leading-6 text-red-600">{modalError}</p>}
        <div className="flex justify-end gap-2 pt-2"><Button type="button" variant="ghost" disabled={creatingGroup} onClick={closeGroupModal}>بستن</Button><Button type="submit" disabled={!groupProjectId} isLoading={creatingGroup}>ساخت گفتگو</Button></div>
      </form>
    </Modal>
    <Modal isOpen={titleModalOpen} onClose={closeTitleModal} title="ویرایش عنوان گفتگو">
      <form onSubmit={(event) => { event.preventDefault(); void saveTitle(); }} className="space-y-4">
        <Input label="عنوان گفتگو" value={titleDraft} disabled={savingTitle} onChange={(event) => setTitleDraft(event.target.value)} required />
        {modalError && <p role="alert" className="text-xs leading-6 text-red-600">{modalError}</p>}
        <div className="flex justify-end gap-2"><Button type="button" variant="ghost" disabled={savingTitle} onClick={closeTitleModal}>انصراف</Button><Button type="submit" disabled={!titleDraft.trim()} isLoading={savingTitle}>ذخیرهٔ عنوان</Button></div>
      </form>
    </Modal>
  </main>;
}
