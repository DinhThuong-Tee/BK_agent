// Study projects: the API calls shared by the project pages (and later the chat's project mode).
import { go } from "../layout/navigate";
import { api, json } from "./client";

export type Project = {
  id: string; name: string; subject: string; level: string; student_goal: string; deadlines: string;
  custom_instructions: string; student_notes: string;
  /** Only in the list (GET /v1/projects). */
  document_count?: number;
};
export type ProjectDocument = { id: string; filename: string };

export const PROJECT_FIELDS = ["name", "subject", "level", "student_goal", "deadlines", "custom_instructions", "student_notes"] as const;
export const MAX_DOCUMENT = 20 * 1024 * 1024;
export const DOCUMENT_TYPES = ".pdf,.docx,.doc,.pptx,.ppt,.xlsx,.xls,.txt,.md,.csv";

const base = (id: string) => `/v1/projects/${encodeURIComponent(id)}`;

/** "3 tài liệu" / "Chưa có tài liệu" for a listed project; nothing when the count is not known. */
export const documentCount = (project: Project) =>
  project.document_count === undefined ? "" : project.document_count ? `${project.document_count} tài liệu` : "Chưa có tài liệu";
export const listProjects = () => api<{ projects: Project[] }>("/v1/projects").then(data => data.projects);
export const getProject = (id: string) => api<Project>(base(id));
export const createProject = (name: string) => api<Project>("/v1/projects", json({ name }));
/** Deletes the project and its documents; ``name`` is the project's name typed again. Its chats are kept. */
export const deleteProject = (id: string, name: string) =>
  api<{ deleted: boolean; documents: number; conversations: number }>(`${base(id)}/delete`, json({ name }));
export const updateProject = (id: string, fields: Partial<Project>) =>
  api<Project>(base(id), { method: "PATCH", body: JSON.stringify(fields) });
export const listDocuments = (id: string) =>
  api<{ documents: ProjectDocument[] }>(`${base(id)}/documents`).then(data => data.documents);
export const deleteDocument = (id: string, documentId: string) =>
  api(`${base(id)}/documents/${encodeURIComponent(documentId)}`, { method: "DELETE" });

/** Upload one document; the size is checked here so the student is told before the upload starts. Returns what to tell
 *  them: a text the project already holds is not stored twice. */
export async function uploadDocument(id: string, file: File): Promise<string> {
  if (file.size > MAX_DOCUMENT) throw new Error("Tài liệu tối đa 20 MB.");
  const saved = await api<{ filename?: string; duplicate?: boolean }>(`${base(id)}/documents`, {
    method: "POST", body: file,
    headers: { "Content-Type": file.type || "application/octet-stream", "X-Filename": encodeURIComponent(file.name) },
  });
  return saved.duplicate ? `Dự án đã có tài liệu này (${saved.filename}), nên không thêm bản nữa.` : `Đã thêm ${file.name} vào tài liệu dự án.`;
}

/** Open the project's chat (the chat page reads these keys); a question starts a new conversation with it. */
export function openProjectChat(id: string, sessionId: string | null = null, question = ""): void {
  const sessionKey = `project-${id}-chat-session-id`;
  const target = new URLSearchParams({ project_id: id });
  try { sessionStorage.removeItem(`project-${id}-chat-pending-request`); } catch { /* nothing kept */ }
  try {
    if (sessionId) localStorage.setItem(sessionKey, sessionId);
    else localStorage.removeItem(sessionKey);
  } catch {
    if (sessionId) target.set("session_id", sessionId);  // storage blocked: the address carries the conversation
  }
  try {
    sessionStorage.removeItem(`project-${id}-launch-question`);
    if (question) sessionStorage.setItem(`project-${id}-launch-question`, question);
  } catch {
    if (question) target.set("question", question);  // storage blocked: the address carries the question
  }
  go(`/?${target}`);
}
