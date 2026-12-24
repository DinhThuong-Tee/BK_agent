// One project's overview: start a chat in it, recent chats, its instructions and documents.
// Port of the old app/web/project-home.html + project-home.js.
import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useParams } from "react-router-dom";
import {
  DOCUMENT_TYPES, getProject, listDocuments, openProjectChat, projectSessions, updateProject, uploadDocument,
  type Project, type ProjectDocument, type ProjectSession,
} from "../api/projects";
import { Shell } from "../layout/Shell";
import { Skeleton } from "../layout/EmptyState";
import { busyClass } from "../layout/shimmer";

const NO_INSTRUCTIONS = "Thêm hướng dẫn để điều chỉnh cách trợ lý hỗ trợ bạn.";

export function ProjectHomePage() {
  const { projectId = "" } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [sessions, setSessions] = useState<ProjectSession[] | null>(null);
  const [documents, setDocuments] = useState<ProjectDocument[] | null>(null);
  const [question, setQuestion] = useState("");
  const [editingInstructions, setEditingInstructions] = useState(false);
  const [instructions, setInstructions] = useState("");
  const [status, setStatus] = useState<{ text: string; error?: boolean }>({ text: "" });
  const [uploading, setUploading] = useState(false);  // one document at a time: no duplicate, no second pick
  const fileInput = useRef<HTMLInputElement>(null);
  const fail = (error: unknown) => setStatus({ text: (error as Error).message, error: true });

  const loadProject = useCallback(async () => {
    const value = await getProject(projectId);
    setProject(value);
    setInstructions(value.custom_instructions || "");
    document.title = `${value.name} | BK-Agent`;
  }, [projectId]);

  useEffect(() => {
    Promise.all([loadProject(), projectSessions(projectId).then(setSessions), listDocuments(projectId).then(setDocuments)])
      .catch(fail);
  }, [loadProject, projectId]);

  const start = (event: FormEvent) => {
    event.preventDefault();
    if (question.trim()) openProjectChat(projectId, null, question.trim());
  };
  const onKey = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) start(event);  // Telex/IME safe
  };
  const saveInstructions = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await updateProject(projectId, { custom_instructions: instructions.trim() });
      await loadProject();
      setEditingInstructions(false);
      setStatus({ text: "Đã lưu hướng dẫn dự án." });
    } catch (error) { fail(error); }
  };
  const upload = async (file: File | undefined) => {
    if (fileInput.current) fileInput.current.value = "";
    if (!file || uploading) return;
    setUploading(true);
    setStatus({ text: `Đang tải ${file.name} lên…` });
    try {
      await uploadDocument(projectId, file);
      setDocuments(await listDocuments(projectId));
      setStatus({ text: `Đã thêm ${file.name} vào tài liệu dự án.` });
    } catch (error) { fail(error); } finally { setUploading(false); }
  };

  return (
    <Shell active="/projects">
      <section className="project-home-panel">
        <header className="project-home-topbar">
          <nav aria-label="Đường dẫn"><a href="/projects">Dự án</a><span>/</span>{project ? <span>{project.name}</span> : <span className="shimmer">Đang tải…</span>}</nav>
          <a href={`/projects?edit=${encodeURIComponent(projectId)}`}>Chỉnh sửa dự án</a>
        </header>
        <div className="project-home-content">
          <div className="project-home-heading">
            <h1>{project?.name ?? <span className="shimmer">Đang tải dự án…</span>}</h1>
            <p>{project ? project.student_goal || project.subject || "Không gian học tập của bạn" : ""}</p>
          </div>
          <div className="project-home-grid">
            <section className="project-home-main" aria-label="Trò chuyện trong dự án">
              <form className="project-start-form" onSubmit={start}>
                <label className="sr-only" htmlFor="project-question">Bắt đầu trò chuyện trong dự án</label>
                <textarea id="project-question" rows={2} maxLength={30000} value={question} onKeyDown={onKey}
                          placeholder="Hỏi về tài liệu hoặc bắt đầu học cùng BK-Agent…" onChange={event => setQuestion(event.target.value)} />
                <div className="project-start-toolbar"><span>Trò chuyện trong dự án</span>
                  <button type="submit" aria-label="Bắt đầu trò chuyện">↑</button></div>
              </form>
              <section className="project-recent" aria-label="Cuộc trò chuyện gần đây">
                <div className="project-section-header"><h2>Gần đây</h2>
                  <button type="button" onClick={() => openProjectChat(projectId)}>＋ Cuộc trò chuyện mới</button></div>
                <div className="project-recent-list">
                  {sessions === null ? <Skeleton text="Đang tải…" rows={3} kind="line" />
                    : !sessions.length ? <p className="project-muted">Chưa có cuộc trò chuyện nào trong dự án. Hãy đặt câu hỏi ở trên.</p>
                    : sessions.map(session => (
                      <button key={session.id} type="button" className="project-recent-item" title={session.title}
                              onClick={() => openProjectChat(projectId, session.id)}>{session.title}</button>
                    ))}
                </div>
              </section>
            </section>
            <aside className="project-context-card" aria-label="Hướng dẫn và tài liệu dự án">
              <section className="project-context-section">
                <div className="project-section-header"><h2>Hướng dẫn</h2>
                  <button type="button" aria-label="Sửa hướng dẫn dự án" onClick={() => setEditingInstructions(value => !value)}>＋</button></div>
                <p className={project?.custom_instructions ? undefined : "project-muted"}>{project?.custom_instructions || NO_INSTRUCTIONS}</p>
                {editingInstructions && (
                  <form id="instructions-form" onSubmit={saveInstructions}>
                    <label className="sr-only" htmlFor="instructions-text">Hướng dẫn dự án</label>
                    <textarea id="instructions-text" rows={5} maxLength={4000} autoFocus value={instructions}
                              placeholder="Ví dụ: Giải thích từng bước, ưu tiên slide môn học…" onChange={event => setInstructions(event.target.value)} />
                    <div>
                      <button type="button" onClick={() => { setEditingInstructions(false); setInstructions(project?.custom_instructions || ""); }}>Hủy</button>
                      <button type="submit">Lưu</button>
                    </div>
                  </form>
                )}
              </section>
              <section className="project-context-section">
                <div className="project-section-header"><h2>Ngữ cảnh</h2>
                  <button type="button" aria-label="Thêm tài liệu dự án" disabled={uploading} onClick={() => fileInput.current?.click()}>＋</button></div>
                <div className="project-context-documents">
                  {documents === null ? null : !documents.length ? (
                    <button type="button" className="project-documents-empty" disabled={uploading} onClick={() => fileInput.current?.click()}>
                      <span aria-hidden="true">▤</span><strong>Thêm tài liệu dự án</strong>
                      <small>PDF, Word, slide và văn bản để tham khảo trong chat</small>
                    </button>
                  ) : documents.map(item => (
                    <div key={item.id} className="project-context-document">
                      <span aria-hidden="true">▤</span><span title={item.filename}>{item.filename}</span>
                    </div>
                  ))}
                </div>
                <p className="project-file-help">PDF có lớp chữ, Word, PowerPoint, Excel, TXT, MD, CSV · tối đa 20 MB/tệp</p>
                <input ref={fileInput} type="file" accept={DOCUMENT_TYPES} hidden aria-label="Chọn tài liệu dự án" disabled={uploading}
                       onChange={event => upload(event.target.files?.[0])} />
              </section>
            </aside>
          </div>
          <p id="project-home-status" role="status" className={status.error ? "error" : busyClass("", status.text).trim() || undefined}>{status.text}</p>
        </div>
      </section>
    </Shell>
  );
}
