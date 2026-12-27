// Which conversation the chat page shows, per browser. The keys are those the old chat page used, so the
// conversation open before the switch to this client stays open; the server keeps the transcript itself.
import type { ChatBody } from "../api/chat";
import { store } from "../layout/storage";

export const keyFor = (projectId: string | null, suffix: string) => (projectId ? `project-${projectId}-${suffix}` : suffix);

const session = {
  get(key: string): string | null {
    try { return sessionStorage.getItem(key); } catch { return null; }
  },
  set(key: string, value: string) {
    try { sessionStorage.setItem(key, value); } catch { /* not kept: the request is simply not resumed */ }
  },
  remove(key: string) {
    try { sessionStorage.removeItem(key); } catch { /* nothing stored */ }
  },
};

export function newId(): string {
  return crypto.randomUUID();
}

/** The conversation to show; a new one when none was opened in this browser. */
export function currentSession(projectId: string | null): string {
  const key = keyFor(projectId, "chat-session-id");
  const id = store.get(key, "") || session.get(key) || newId();
  store.set(key, id);
  return id;
}

/** Switch the page to another conversation (``null``: a new one). */
export function chooseSession(projectId: string | null, id: string | null): string {
  const next = id ?? newId();
  store.set(keyFor(projectId, "chat-session-id"), next);
  for (const suffix of ["chat-transcript", "chat-transcript-session-id", "chat-pending-request"]) session.remove(keyFor(projectId, suffix));
  return next;
}

/** The request being answered, kept until its answer arrives so a reload resends it (same request_id: no repeat). */
export const pendingRequest = {
  save: (projectId: string | null, body: ChatBody) => session.set(keyFor(projectId, "chat-pending-request"), JSON.stringify(body)),
  /** Once ``requestId`` is answered; a newer request kept since (the student left this one running) stays. */
  clear(projectId: string | null, requestId: string) {
    if (pendingRequest.take(projectId)?.request_id === requestId) session.remove(keyFor(projectId, "chat-pending-request"));
  },
  take(projectId: string | null): ChatBody | null {
    const raw = session.get(keyFor(projectId, "chat-pending-request"));
    if (!raw) return null;
    try { return JSON.parse(raw) as ChatBody; } catch { session.remove(keyFor(projectId, "chat-pending-request")); return null; }
  },
};

/** The text typed but not sent, kept in this tab per conversation while the student opens another page or conversation.
 *  Text typed before a conversation's first message belongs to no saved conversation: ``park`` keeps it for the next new
 *  one (``unpark``), as it could not be found again under its own id. */
const unsentKey = (projectId: string | null, sessionId?: string) => keyFor(projectId, sessionId ? `chat-unsent-${sessionId}` : "chat-unsent");
const keep = (key: string, text: string) => (text ? session.set(key, text) : session.remove(key));
const move = (from: string, to: string) => {
  const text = session.get(from);
  if (!text) return;
  session.set(to, text);
  session.remove(from);
};
export const unsentText = {
  load: (projectId: string | null, sessionId: string) => session.get(unsentKey(projectId, sessionId)) ?? "",
  save: (projectId: string | null, sessionId: string, text: string) => keep(unsentKey(projectId, sessionId), text),
  park: (projectId: string | null, sessionId: string) => move(unsentKey(projectId, sessionId), unsentKey(projectId)),
  unpark: (projectId: string | null, sessionId: string) => move(unsentKey(projectId), unsentKey(projectId, sessionId)),
};

/** The question typed on the project overview page, asked once when its chat opens. */
export function takeLaunchQuestion(projectId: string | null): string | null {
  if (!projectId) return null;
  const key = `project-${projectId}-launch-question`;
  const value = session.get(key);
  session.remove(key);
  return value;
}

/**
 * Google sign-in only returns to 127.0.0.1, and the server refuses (409) a sign-in started on localhost. The two
 * addresses keep separate browser storage, so the way over carries the open conversation (and project) in the address;
 * the chat page there takes ``session_id`` and the waiting task continues in the same conversation. Null when the page
 * is not on localhost.
 */
export function loopbackChat(sessionId: string | undefined, location: Pick<Location, "hostname" | "port" | "protocol" | "search"> = window.location): string | null {
  if (location.hostname !== "localhost" || !sessionId) return null;
  const params = new URLSearchParams({ session_id: sessionId });
  const project = new URLSearchParams(location.search).get("project_id");
  if (project) params.set("project_id", project);
  return `${location.protocol}//127.0.0.1${location.port ? `:${location.port}` : ""}/?${params}`;
}
