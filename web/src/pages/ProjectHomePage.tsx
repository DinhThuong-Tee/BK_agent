// One project's overview: start a chat in it, recent chats, its instructions and documents.
// Port of the old app/web/project-home.html + project-home.js.
import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useParams } from "react-router-dom";
import {
  DOCUMENT_TYPES, getProject, listDocuments, openProjectChat, updateProject, uploadDocument, type Project, type ProjectDocument,
} from "../api/projects";
import { listSessionPage, mergeSessions, type Session } from "../api/chat";
import { ApiError } from "../api/client";
import { Shell } from "../layout/Shell";
import { EmptyState, Skeleton } from "../layout/EmptyState";
import { showToast } from "../layout/popup";

const NO_INSTRUCTIONS = "Thêm hướng dẫn để điều chỉnh cách trợ lý hỗ trợ bạn.";

export function ProjectHomePage() {
  const { projectId = "" } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [sessions, setSessions] = useState<Session[] | null>(null);
  const [sessionsNext, setSessionsNext] = useState<number | null>(null);  // offset of the next page (50 each), null: none
  const [loadingMore, setLoadingMore] = useState(false);
  const [loadError, setLoadError] = useState<{ text: string; missing: boolean } | null>(null);
  const [documents, setDocuments] = useState<ProjectDocument[] | null>(null);
  const [question, setQuestion] = useState("");
  const [editingInstructions, setEditingInstructions] = useState(false);
  const [instructions, setInstructions] = useState("");
  const [uploading, setUploading] = useState("");  // the file being uploaded, one at a time: no duplicate, no second pick
  const fileInput = useRef<HTMLInputElement>(null);
  const fail = (error: unknown) => showToast((error as Error).message, "error");

  const loadProject = useCallback(async () => {
    const value = await getProject(projectId);
    setProject(value);
    setInstructions(value.custom_instructions || "");
    document.title = `${value.name} | BK-Agent`;
  }, [projectId]);

  const load = useCallback(() => {
    setLoadError(null);
    Promise.all([loadProject(), listDocuments(projectId).then(setDocuments),
                 listSessionPage(projectId).then(page => { setSessions(page.sessions); setSessionsNext(page.nextOffset); })])
      .catch(error => setLoadError({ text: (error as Error).message, missing: error instanceof ApiError && error.status === 404 }));
  }, [loadProject, projectId]);
  useEffect(load, [load]);
  const loadMore = async () => {
    if (sessionsNext === null || loadingMore) return;
    setLoadingMore(true);
    try {
      const page = await listSessionPage(projectId, sessionsNext);
      setSessions(current => mergeSessions(current ?? [], page.sessions));
      setSessionsNext(page.nextOffset);
    } catch (error) { fail(error); } finally { setLoadingMore(false); }
  };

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
      showToast("Đã lưu hướng dẫn dự án.", "success");
    } catch (error) { fail(error); }
  };
  const upload = async (file: File | undefined) => {
    if (fileInput.current) fileInput.current.value = "";
    if (!file || uploading) return;
    setUploading(file.name);
    try {
      const done = await uploadDocument(projectId, file);
      setDocuments(await listDocuments(projectId));
      showToast(done, "success");
    } catch (error) { fail(error); } finally { setUploading(""); }
  };

  if (loadError) return (
    <Shell active="/projects">
      <section className="project-home-panel">
        <header className="project-home-topbar"><nav aria-label="Đường dẫn"><a href="/projects">Dự án</a></nav></header>
        <div className="project-home-content">
          <div className="project-home-heading"><h1>{loadError.missing ? "Không tìm thấy dự án" : "Chưa mở được dự án"}</h1></div>
          <EmptyState tone="error" className="project-home-error"
                      actions={[...(loadError.missing ? [] : [{ label: "Thử lại", onClick: load, primary: true }]),
                                { label: "Về danh sách dự án", href: "/projects" }]}>
            <p>{loadError.missing ? "Dự án này không còn, có thể đã bị xóa. Các cuộc trò chuyện của dự án đã xóa nằm ở mục Trò chuyện." : loadError.text}</p>
          </EmptyState>
        </div>
      </section>
    </Shell>
  );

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
                  <button type="button" className="mbtn" onClick={() => openProjectChat(projectId)}>＋ Cuộc trò chuyện mới</button></div>
                <div className="project-recent-list">
                  {sessions === null ? <Skeleton text="Đang tải…" rows={3} kind="line" />
                    : !sessions.length ? <p className="project-muted">Chưa có cuộc trò chuyện nào trong dự án. Hãy đặt câu hỏi ở trên.</p>
                    : sessions.map(session => (
                      <button key={session.id} type="button" className="project-recent-item" title={session.title}
                              onClick={() => openProjectChat(projectId, session.id)}>{session.title}</button>
                    ))}
                  {sessionsNext !== null && (
                    <button type="button" className="mbtn project-recent-more" disabled={loadingMore} onClick={() => void loadMore()}>
                      {loadingMore ? <span className="shimmer">Đang tải…</span> : "Xem thêm"}</button>
                  )}
                </div>
              </section>
            </section>
            <aside className="project-context-card" aria-label="Hướng dẫn và tài liệu dự án">
              <section className="project-context-section">
                <div className="project-section-header"><h2>Hướng dẫn</h2>
                  <button type="button" className="mbtn icon" aria-label="Sửa hướng dẫn dự án" onClick={() => setEditingInstructions(value => !value)}>＋</button></div>
                <p className={project?.custom_instructions ? undefined : "project-muted"}>{project?.custom_instructions || NO_INSTRUCTIONS}</p>
                {editingInstructions && (
                  <form id="instructions-form" onSubmit={saveInstructions}>
                    <label className="sr-only" htmlFor="instructions-text">Hướng dẫn dự án</label>
                    <textarea id="instructions-text" rows={5} maxLength={4000} autoFocus value={instructions}
                              placeholder="Ví dụ: Giải thích từng bước, ưu tiên slide môn học…" onChange={event => setInstructions(event.target.value)} />
                    <div>
                      <button type="button" className="mbtn" onClick={() => { setEditingInstructions(false); setInstructions(project?.custom_instructions || ""); }}>Hủy</button>
                      <button type="submit" className="mbtn primary">Lưu</button>
                    </div>
                  </form>
                )}
              </section>
              <section className="project-context-section">
                <div className="project-section-header"><h2>Ngữ cảnh</h2>
                  <button type="button" className="mbtn icon" aria-label="Thêm tài liệu dự án" disabled={Boolean(uploading)} onClick={() => fileInput.current?.click()}>＋</button></div>
                <div className="project-context-documents">
                  {documents === null ? null : !documents.length ? (
                    <button type="button" className="project-documents-empty" disabled={Boolean(uploading)} onClick={() => fileInput.current?.click()}>
                      <span aria-hidden="true">▤</span><strong>Thêm tài liệu dự án</strong>
                      <small>PDF, Word, slide và văn bản để tham khảo trong chat</small>
                    </button>
                  ) : documents.map(item => (
                    <div key={item.id} className="project-context-document">
                      <span aria-hidden="true">▤</span><span title={item.filename}>{item.filename}</span>
                    </div>
                  ))}
                </div>
                {uploading && <p role="status" className="project-uploading"><span className="shimmer">{`Đang tải ${uploading} lên…`}</span></p>}
                <p className="project-file-help">PDF có lớp chữ, Word, PowerPoint, Excel, TXT, MD, CSV · tối đa 20 MB/tệp</p>
                <input ref={fileInput} type="file" accept={DOCUMENT_TYPES} hidden aria-label="Chọn tài liệu dự án" disabled={Boolean(uploading)}
                       onChange={event => upload(event.target.files?.[0])} />
              </section>
            </aside>
          </div>
        </div>
      </section>
    </Shell>
  );
}
