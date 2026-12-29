// The chat endpoints and their types. Answer and action types come from the server's OpenAPI schema
// (npm run gen:api), so a new action type on the server fails the type check until it has a card.
import { api, ApiError, apiError, json, NETWORK } from "./client";
import type { components } from "./schema";

type Schemas = components["schemas"];
export type ChatAnswer = Schemas["ChatResponseOut"];
export type ChatAction = NonNullable<ChatAnswer["actions"]>[number];
export type ActionType = ChatAction["type"];
export type ActionOf<T extends ActionType> = Extract<ChatAction, { type: T }>;
export type Citation = Schemas["Citation"];
/** One step of a turn (app/core/progress.py): shown while it runs and saved with the answer. */
export type TurnStep = Schemas["TurnStep"];
/** One calendar event a draft adds, changes or deletes (app/agent/confirmations.draft_changes). */
export type DraftChange = Schemas["DraftChange"];
/** What became of a draft, told by the answer that closed it (app/agent/confirmations.closed_draft). */
export type ClosedDraft = Schemas["ClosedDraft"];

export type ChatBody = {
  question: string;
  session_id: string;
  request_id: string;
  project_id?: string;
  draft_id?: string;
  draft_hash?: string;
  control?: "confirm" | "cancel";
  attachment_id?: string;
  /** The answer to the agent's waiting MCP call (an mcp_call card's button). */
  mcp_call?: McpCallAnswer;
  /** The answer to the agent's waiting question (an ask_user card's Gửi / Bỏ qua). */
  ask_user?: AskUserAnswer;
  /** Sent by the page to go on after a sign-in (Google): saved hidden, never shown as a message. */
  resume?: boolean;
};
export type McpCallAnswer = { call_id: string; nonce: string; allow: boolean };
/** One question of an ask_user card, and the student's answer to it (app/schemas.py). */
export type AskQuestion = Schemas["AskQuestion"];
export type QuestionAnswer = { value?: boolean | number | string | string[] | null; other?: string | null };
export type AskUserAnswer = { question_id: string; answers?: Record<string, QuestionAnswer>; skipped?: boolean };
/** The ask_user card still waiting in the conversation (GET …/messages: question). */
export type WaitingQuestion = { question_id: string; expires_at: string; expired: boolean };
/** How one of the last cards closed: answered on the card, skipped, by a typed message, or after the timeout. */
export type AnsweredQuestion = {
  status: "answered" | "skipped" | "message" | "timed_out"; answers: Record<string, QuestionAnswer>; at: string;
};
export type HistoryEntry = { role: "user" | "assistant"; text: string; payload?: ChatAnswer; hidden?: boolean };
/** The conversation's last compaction (GET …/messages): ``folded`` messages are covered by its summary. */
export interface Compaction { folded: number; messages: number; tokens_before: number; tokens_after: number; count: number; at: number }
export type PendingDraft = { draft_id: string; expires_at: string | null };
export type Session = { id: string; title: string; pinned?: boolean };

const projectQuery = (projectId: string | null, first = true) =>
  projectId ? `${first ? "?" : "&"}project_id=${encodeURIComponent(projectId)}` : "";

export const sendChat = (body: ChatBody) => api<ChatAnswer>("/v1/chat", json(body));

export const STOPPED = "stopped";
const CUT = "Kết nối bị ngắt trước khi có câu trả lời.";

/** Split server-sent events out of the text read so far; returns the events and the unfinished rest. */
export function parseEvents(buffer: string): { events: { event: string; data: string }[]; rest: string } {
  const blocks = buffer.replace(/\r\n/g, "\n").split("\n\n");
  const rest = blocks.pop() ?? "";
  const events = blocks.flatMap(block => {
    let event = "message";
    const data: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
    }  // lines starting with ":" are keep-alive comments
    return data.length ? [{ event, data: data.join("\n") }] : [];
  });
  return { events, rest };
}

export type StreamHandlers = {
  /** A progress line ("Đang tìm trong quy chế…"). */
  onStatus: (text: string) => void;
  /** The answer as written so far (cleaned of corpus codes; the final answer replaces it, links restored). */
  onText?: (text: string) => void;
  /** A step opened ("running") or closed ("done"); the same id updates the same step. */
  onStep?: (step: TurnStep) => void;
};

/** Merge a streamed step into the list by id (a step arrives "running", then again "done"). */
export function mergeStep(steps: TurnStep[], step: TurnStep): TurnStep[] {
  return steps.some(item => item.id === step.id) ? steps.map(item => (item.id === step.id ? step : item)) : [...steps, step];
}

/**
 * Dừng: ask the server to stop this request at its next safe point (before anything is written). False when it is
 * not running any more. A step that is already writing (a calendar sent to Google, a QLĐT button) still finishes.
 */
export const stopChat = (requestId: string) =>
  api<{ stopping: boolean }>("/v1/chat/stop", json({ request_id: requestId })).then(result => result.stopping);

/**
 * POST /v1/chat/stream: the handlers get the progress lines and the answer text as it grows; the answer resolves at
 * the end. Aborting (``signal``) only stops waiting: the server finishes and keeps the answer under the request_id,
 * so resending the same body returns it. Errors are ApiErrors with Vietnamese messages; an abort is ApiError(STOPPED).
 */
export async function streamChat(body: ChatBody, { onStatus, onText, onStep }: StreamHandlers, signal?: AbortSignal): Promise<ChatAnswer> {
  let response: Response;
  try {
    response = await fetch("/v1/chat/stream", { method: "POST", headers: { "Content-Type": "application/json" },
                                                body: JSON.stringify(body), signal });
  } catch {
    throw new ApiError(signal?.aborted ? STOPPED : NETWORK, 0);
  }
  if (!response.ok || !response.body) {  // refused before streaming started (invalid body, foreign origin, …)
    let detail: unknown;
    try { detail = (JSON.parse(await response.text()) as { detail?: unknown }).detail; } catch { detail = undefined; }
    throw apiError(response.status, detail);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let text = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parsed = parseEvents(buffer);
      buffer = parsed.rest;
      for (const { event, data } of parsed.events) {
        const payload = JSON.parse(data);
        if (event === "status") onStatus(String(payload.text ?? ""));
        else if (event === "step") onStep?.(payload as TurnStep);
        else if (event === "delta" || event === "replace") {
          text = event === "delta" ? text + String(payload.text ?? "") : String(payload.text ?? "");
          onText?.(text);
        }
        else if (event === "final") return payload as ChatAnswer;
        else if (event === "error") throw apiError(payload.status ?? 500, payload.detail);
      }
    }
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError(signal?.aborted ? STOPPED : CUT, 0);
  }
  throw new ApiError(CUT, 0);
}

/** One page of conversations, newest activity first; ``nextOffset`` is null on the last page (server pages by 50). */
export type SessionPage = { sessions: Session[]; nextOffset: number | null };

/** GET /v1/chat/sessions from ``offset`` (the first page asks without it, as before paging existed). */
export function listSessionPage(projectId: string | null, offset = 0): Promise<SessionPage> {
  const params = new URLSearchParams();
  if (projectId) params.set("project_id", projectId);
  if (offset > 0) params.set("offset", String(offset));
  const query = params.toString();
  return api<{ sessions?: Session[]; has_more?: boolean; next_offset?: number | null }>(`/v1/chat/sessions${query ? `?${query}` : ""}`)
    .then(data => ({ sessions: data.sessions ?? [], nextOffset: data.has_more ? data.next_offset ?? null : null }));
}

export const listSessions = (projectId: string | null) => listSessionPage(projectId).then(page => page.sessions);

/** Add a further page to the list loaded so far (a conversation that moved up meanwhile is not shown twice). */
export const mergeSessions = (loaded: Session[], more: Session[]) => {
  const seen = new Set(loaded.map(item => item.id));
  return [...loaded, ...more.filter(item => !seen.has(item.id))];
};

/** DELETE one conversation (messages, state, receipts, attachment text); a project chat keeps its project. */
export const deleteSession = (sessionId: string, projectId: string | null) =>
  api<{ deleted: boolean; session_id: string }>(
    `/v1/chat/sessions/${encodeURIComponent(sessionId)}${projectQuery(projectId)}`, { method: "DELETE" });

/** PATCH one conversation's title (blank: back to its first question) and/or pin; a field left out stays. */
export const labelSession = (sessionId: string, projectId: string | null, change: { title?: string; pinned?: boolean }) =>
  api<{ saved: boolean }>(`/v1/chat/sessions/${encodeURIComponent(sessionId)}${projectQuery(projectId)}`,
                          { ...json(change), method: "PATCH" });

/** The askConfirm options and text before deleting a conversation. */
export const DELETE_CHAT = { title: "Xóa cuộc trò chuyện?", confirmLabel: "Xóa", danger: true };
export const deleteQuestion = (title: string, projectId: string | null) =>
  `Xóa cuộc trò chuyện “${title}”? Toàn bộ tin nhắn và nội dung tệp đã đọc trong cuộc trò chuyện này sẽ bị xóa vĩnh viễn, không thể khôi phục.`
  + (projectId ? " Dự án và tài liệu của dự án vẫn được giữ nguyên." : "");

export const loadHistory = (sessionId: string, projectId: string | null) =>
  api<{ messages: HistoryEntry[]; pending: PendingDraft | null; question?: WaitingQuestion | null;
        answered_questions?: Record<string, AnsweredQuestion>; compaction?: Compaction | null }>(
    `/v1/chat/sessions/${encodeURIComponent(sessionId)}/messages${projectQuery(projectId)}`);

export const REMOTE_OCR_DECLINED = "Chưa gửi ảnh ra ngoài. Bạn có thể nhập nội dung bằng văn bản.";

/**
 * Upload one attachment. Images, PDF, Word, PowerPoint, Excel and UTF-8 text are read (outside a project the
 * server keeps the term's timetable file: ``timetable``); in a project the document is also saved to it. When this computer cannot read an image itself the server answers 428 with a question
 * (send it to the outside vision service?): ``confirmRemote`` asks the student, and only a yes resends it with
 * X-Allow-Remote-OCR (plan item R6).
 */
export async function uploadAttachment(file: File, sessionId: string, projectId: string | null,
                                       confirmRemote: (question: string) => boolean | Promise<boolean> = () => false, signal?: AbortSignal) {
  const type = projectId || /\.(xlsx?|docx?|pptx?|pdf)$/i.test(file.name) ? file.type || "application/octet-stream"
    : /^image\/(png|jpeg)$/.test(file.type) ? file.type : "text/plain";
  const send = (remote: boolean) => api<{ attachment_id: string; saved_to_project?: boolean; truncated?: boolean; limit?: number;
                                           timetable?: { name: string; term: string | null; classes: number } | null }>(
    `/v1/chat/attachments?session_id=${encodeURIComponent(sessionId)}${projectQuery(projectId, false)}`,
    { method: "POST", body: file, signal,
      headers: { "Content-Type": type, "X-Filename": encodeURIComponent(file.name), ...(remote ? { "X-Allow-Remote-OCR": "1" } : {}) } });
  try {
    return await send(false);
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 428) throw error;
    if (!await confirmRemote(error.message)) throw new ApiError(REMOTE_OCR_DECLINED, 428);
    return send(true);
  }
}

export const health = () => api<components["schemas"]["HealthResponse"]>("/health");
