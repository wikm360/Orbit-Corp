import type { Document } from "@/features/documents/types";

export interface SourceCitation {
  document_id: string;
  document_filename: string;
  chunk_index: number;
  snippet: string;
  score: number;
}

export type ColumnKind = "money" | "ratio" | "number" | "date" | "text";

/** How this result relates to the answer: "final" = THE answer table (open, highlighted);
 *  "source" = supporting query of the same turn (collapsed accordion). Absent on pre-v2 messages, which render open as before. */
export type SqlResultRole = "final" | "source";

/** The exact SQL and rows an accounting-database answer was based on (attached to the assistant message by the server). */
export interface SqlResultArtifact {
  type: "sql_result";
  version: number;
  query_id: string;
  /** Handle for present_accounting_result; identical to query_id. */
  result_id?: string;
  role?: SqlResultRole;
  /** Turn-local alias (r1, r2, …) assigned by the engine in arrival order; {{rN...}} answer placeholders refer to it. */
  alias?: string;
  /** Persian title / definition line set by the model when marking the result as the final answer. */
  title?: string;
  note?: string;
  /** Exact totals over all fetched rows (phase 3): the {{rN.sum.ستون}} placeholder source and card footer totals. */
  column_sums?: Record<string, number>;
  question: string;
  sql: string;
  columns: { name: string; kind: ColumnKind }[];
  rows: (string | number | boolean | null)[][];
  row_count: number;
  total_exact?: boolean;
  /** Rows actually fetched server-side (≤ RAHKARAN_DB_MAX_ROWS) and stored for paging; ≥ rows_shown. */
  rows_fetched: number;
  rows_shown: number;
  truncated: boolean;
  duration_ms: number;
  executed_at: string;
  data_as_of: Record<string, string>;
  currency: "IRR";
}

import type { VolumeTableArtifact } from "@/features/volume-reports/types";

export type { VolumeTableArtifact };
/** An Excel file the assistant built in this chat (create_excel_file tool). */
export interface GeneratedFileArtifact {
  type: "generated_file";
  version: number;
  file_id: string;
  filename: string;
  size_bytes: number;
  sheets: { name: string; rows: number; columns: number }[];
}

export type MessageArtifact = SqlResultArtifact | VolumeTableArtifact | GeneratedFileArtifact | { type: string; [key: string]: unknown };

export interface AgentStep {
  id: string;
  status: string;
  tool?: string;
  args?: Record<string, unknown>;
  label: string;
  detail?: string;
  state: "running" | "completed" | "failed";
  timestamp: number;
}

/** A file sent with a user message. */
export type MessageAttachment = Pick<Document, "id" | "filename" | "content_type" | "status" | "error_message" | "created_at">;

export interface ChatMessage {
  id: string;
  sender_type: "user" | "assistant";
  sender_id: string | null;
  content: string;
  sources: SourceCitation[];
  artifacts?: MessageArtifact[];
  attachments?: MessageAttachment[];
  /** The reply carries accounting data; readers without accounting access get a placeholder text and no artifacts. */
  contains_financial?: boolean;
  /** Soft number-guard signal (live turn only): numbers the answer shows that no tool output contains. */
  unverified_numbers?: string[];
  reply_to_message_id: string | null;
  created_at: string;
  steps?: AgentStep[];
  /** `generating` = the server is still writing this reply (content is the partial text so far). */
  status?: MessageStatus;
  // --- Voice messages (all absent on text messages); content holds the transcript. ---
  audio_path?: string | null;
  audio_duration_seconds?: number | null;
  /** Normalised waveform (~48 values in [0,1]) rendered as the bubble's waveform. */
  audio_peaks?: number[] | null;
  transcription_status?: "completed" | "failed" | null;
  /** Client-side only: optimistic voice bubble still converting (shimmer under the waveform). */
  isTranscribing?: boolean;
  /** Client-side only: instant playback of a recording before the server round-trip finishes. */
  localAudioUrl?: string;
}

export type MessageStatus = "generating" | "completed" | "failed" | "stopped";

export interface Conversation {
  id: string;
  type: "personal" | "project_group";
  project_id: string | null;
  linked_project_id: string | null;
  created_by: string | null;
  title: string;
  created_at: string;
  /** The assistant is still answering in this conversation (list endpoint). */
  has_active_turn?: boolean;
}

export interface ConversationDetail extends Conversation {
  messages: ChatMessage[];
}

export interface AgentStatus {
  status: string;
  tool?: string;
  args?: Record<string, unknown>;
}

export interface AgentActivity {
  replyId: string;
  status: AgentStatus | null;
  steps?: AgentStep[];
}

export type GroupEvent =
  | { event: "message"; message: ChatMessage }
  | { event: "message_updated"; message: ChatMessage }
  | { event: "assistant_start"; reply_to_message_id: string }
  | ({ event: "assistant_status"; reply_to_message_id: string } & AgentStatus)
  | { event: "assistant_delta"; reply_to_message_id: string; delta: string }
  | { event: "document_status"; document_id: string; status: "ready" | "failed"; filename: string };

/** Response of POST /chat/conversations/{id}/voice and the transcription retry endpoint. */
export interface VoiceMessageResponse {
  message: ChatMessage;
  turn_started: boolean;
  assistant_message_id: string | null;
}
