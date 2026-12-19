// Projects list, creation, and (with ?edit=<id>) the project's settings and documents.
// Port of the old app/web/projects.html + projects.js.
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import {
  createProject, deleteDocument, deleteProject, documentCount, DOCUMENT_TYPES, listDocuments, listProjects, PROJECT_FIELDS, updateProject,
  uploadDocument, type Project, type ProjectDocument,
} from "../api/projects";
import { go } from "../layout/navigate";
import { Shell } from "../layout/Shell";
import { Skeleton } from "../layout/EmptyState";

const LABELS: Record<(typeof PROJECT_FIELDS)[number], { label: string; max: number; rows?: number; placeholder?: string }> = {
  name: { label: "Tên dự án", max: 120, placeholder: "Ví dụ: Giải tích 1" },
  subject: { label: "Môn học / lĩnh vực", max: 120 },
  level: { label: "Trình độ", max: 120, placeholder: "Năm 1 đại học" },
  student_goal: { label: "Mục tiêu học tập", max: 1000, rows: 2, placeholder: "Ôn thi cuối kỳ, làm đồ án..." },
  deadlines: { label: "Mốc thời gian quan trọng", max: 1000, rows: 2, placeholder: "Ngày thi, hạn nộp bài..." },
  custom_instructions: { label: "Hướng dẫn thêm cho trợ lý", max: 4000, rows: 3, placeholder: "Cách giải thích bạn muốn..." },
  student_notes: { label: "Ghi chú tiến độ và điểm yếu", max: 4000, rows: 3, placeholder: "Đã học tới chương 3, còn yếu tích phân..." },
};
const projectHome = (id: string) => `/projects/${encodeURIComponent(id)}`;

export function ProjectsPage() {
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [editing, setEditing] = useState<Project | null>(null);
  const [documents, setDocuments] = useState<ProjectDocument[]>([]);
  const [creating, setCreating] = useState(false);
  const [newName, setNewName] = useState("");
  const [submitting, setSubmitting] = useState(false);  // a double click must not create the project twice
  const [status, setStatus] = useState<{ text: string; error?: boolean }>({ text: "" });
  const [confirming, setConfirming] = useState<string | null>(null);  // document waiting for its second click
  const [typedName, setTypedName] = useState("");  // the project's name typed again to delete it (plan item J2)
  const nameField = useRef<HTMLInputElement>(null);
  const fail = (error: unknown) => setStatus({ text: (error as Error).message, error: true });

  const reload = useCallback(async () => {
    const list = await listProjects();
    setProjects(list);
    return list;
  }, []);
  const select = useCallback(async (project: Project) => {
    setEditing(project);
    setConfirming(null);
    setTypedName("");
    setDocuments(await listDocuments(project.id));
  }, []);

  useEffect(() => {
    reload().then(list => {
      const requested = new URLSearchParams(window.location.search).get("edit");
      const project = list.find(item => item.id === requested);
      if (project) return select(project);
    }).catch(fail);
  }, [reload, select]);
  useEffect(() => { if (creating) nameField.current?.focus(); }, [creating]);

  const create = async (event: FormEvent) => {
    event.preventDefault();
    const name = newName.trim();
    if (!name || submitting) return;
    setSubmitting(true);
    try {
      const project = await createProject(name);
      go(projectHome(project.id));  // the button stays locked while the page changes
    } catch (error) { fail(error); setSubmitting(false); }
  };
  const save = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!editing) return;
    const fields = Object.fromEntries(new FormData(event.currentTarget).entries()) as Partial<Project>;
    try {
      await updateProject(editing.id, fields);
      const list = await reload();
      const updated = list.find(item => item.id === editing.id);
      if (updated) setEditing(updated);
      setStatus({ text: "Đã lưu thông tin dự án." });
    } catch (error) { fail(error); }
  };
  const upload = async (file: File | undefined, input: HTMLInputElement) => {
    input.value = "";
    if (!file || !editing) return;
    try {
      await uploadDocument(editing.id, file);
      setDocuments(await listDocuments(editing.id));
      setStatus({ text: `Đã thêm ${file.name}.` });
    } catch (error) { fail(error); }
  };
  const remove = async (doc: ProjectDocument) => {
    if (!editing) return;
    if (confirming !== doc.id) { setConfirming(doc.id); return; }
    try {
      await deleteDocument(editing.id, doc.id);
      setDocuments(await listDocuments(editing.id));
      setConfirming(null);
      setStatus({ text: "Đã xóa tài liệu." });
    } catch (error) { fail(error); }
  };

  const removeProject = async (event: FormEvent) => {
    event.preventDefault();
    if (!editing) return;
    try {
      const result = await deleteProject(editing.id, typedName);
      setEditing(null);
      setTypedName("");
      await reload();
      window.history.replaceState(null, "", "/projects");
      setStatus({ text: `Đã xóa dự án ${editing.name} và ${result.documents} tài liệu.` +
        (result.conversations ? ` ${result.conversations} cuộc trò chuyện vẫn được giữ trong mục Trò chuyện.` : "") });
    } catch (error) { fail(error); }
  };

  return (
    <Shell active="/projects" className="connections-shell">
      <section className="connections-panel">
        <div className={`connections-content project-content${editing ? " project-content--edit" : ""}`}>
          <div className="connections-heading project-index-heading">
            <div><p className="section-label">Không gian học tập</p><h1>Dự án</h1>
              <p>Mỗi dự án gom tài liệu và cuộc trò chuyện của một môn học; BK-Agent trả lời trong ngữ cảnh dự án đó.</p></div>
            <button className="skill-upload" type="button" onClick={() => setCreating(value => !value)}>＋ Dự án mới</button>
          </div>
          <div className={`project-layout${editing ? "" : " listing-only"}`}>
            <section className="project-list-panel">
              {creating && (
                <form className="project-create-form" onSubmit={create}>
                  <label className="sr-only" htmlFor="new-project-name">Tên dự án</label>
                  <input ref={nameField} id="new-project-name" maxLength={120} required placeholder="Tên dự án, ví dụ Giải tích 1"
                         value={newName} onChange={event => setNewName(event.target.value)} />
                  <button type="submit" disabled={submitting}>{submitting ? <span className="shimmer">Đang tạo…</span> : "Tạo"}</button>
                </form>
              )}
              <div className="project-list" aria-live="polite">
                {projects === null ? <Skeleton text="Đang tải dự án…" rows={3} />
                  : !projects.length ? <p className="empty-state">Chưa có dự án. Tạo dự án đầu tiên để bắt đầu.</p>
                  : projects.map(project => (
                    <button key={project.id} type="button" className={`project-item${project.id === editing?.id ? " active" : ""}`}
                            onClick={() => go(projectHome(project.id))}>
                      <strong>{project.name}</strong>
                      <span>{[project.subject || "Chưa ghi môn học", documentCount(project)].filter(Boolean).join(" · ")}</span>
                    </button>
                  ))}
              </div>
            </section>
            {editing && (
              <section className="project-detail">
                <div className="project-section-heading">
                  <h2>{editing.name}</h2><a className="skill-upload" href={projectHome(editing.id)}>Về tổng quan →</a>
                </div>
                <form key={editing.id} className="project-form" onSubmit={save}>
                  {PROJECT_FIELDS.map(field => {
                    const spec = LABELS[field];
                    const common = { name: field, maxLength: spec.max, placeholder: spec.placeholder, defaultValue: editing[field] || "",
                                     required: field === "name" };
                    return <label key={field}>{spec.label}{spec.rows ? <textarea rows={spec.rows} {...common} /> : <input {...common} />}</label>;
                  })}
                  <button className="skill-upload" type="submit">Lưu dự án</button>
                </form>
                <section className="project-documents">
                  <div className="project-section-heading">
                    <h3>Tài liệu của dự án</h3>
                    <label className="project-file-button">＋ Tải tài liệu
                      <input type="file" accept={DOCUMENT_TYPES} hidden onChange={event => upload(event.target.files?.[0], event.target)} />
                    </label>
                  </div>
                  <p>Hỗ trợ slide PPTX, PDF có lớp chữ, Word DOCX, TXT, MD, CSV. Tối đa 20 MB/tệp, 20 tệp/dự án. Tệp DOC/PPT cũ cần chuyển sang DOCX/PPTX; bản scan cần OCR.</p>
                  <div className="project-document-list">
                    {!documents.length ? <p className="empty-state">Chưa tải tài liệu nào.</p> : documents.map(doc => (
                      <div key={doc.id} className="project-document">
                        <span>{doc.filename}</span>
                        <button type="button" aria-label={`Xóa ${doc.filename}`} onClick={() => remove(doc)}>
                          {confirming === doc.id ? "Xác nhận xóa" : "Xóa"}
                        </button>
                      </div>
                    ))}
                  </div>
                </section>
                <form className="project-documents project-delete" onSubmit={removeProject}>
                  <h3>Xóa dự án</h3>
                  <p>Xóa dự án cùng {documents.length ? `${documents.length} tài liệu` : "tài liệu"} đã tải lên; không hoàn tác được. Các cuộc trò chuyện của dự án vẫn được giữ và
                    chuyển về mục Trò chuyện. Nhập lại tên dự án để xác nhận.</p>
                  <label className="sr-only" htmlFor="delete-project-name">Nhập lại tên dự án để xóa</label>
                  <input id="delete-project-name" maxLength={120} autoComplete="off" placeholder={editing.name}
                         value={typedName} onChange={event => setTypedName(event.target.value)} />
                  <button type="submit" className="connection-action skill-remove"
                          disabled={typedName.trim() !== editing.name.trim()}>Xóa vĩnh viễn</button>
                </form>
              </section>
            )}
          </div>
          <p id="project-status" role="status" className={status.error ? "error" : undefined}>{status.text}</p>
        </div>
      </section>
    </Shell>
  );
}
