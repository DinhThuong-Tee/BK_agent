// The message box: text, the "+" menu of chat tasks, and one attachment (pick, paste or drop). Port of the old
// chat.js composer; Enter sends, Shift+Enter breaks the line, and Vietnamese IME composition is never cut short.
import { forwardRef, useEffect, useImperativeHandle, useRef, useState, type ClipboardEvent, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import { unsentText } from "./session";

const PROMPTS = [
  { prompt: "Soạn đơn/email: ", icon: "✉", title: "Soạn đơn / email", hint: "Chọn mẫu, điền thông tin và xem bản nháp" },
  { prompt: "Quản lý dự án học tập", icon: "▣", title: "Dự án học tập", hint: "Tạo dự án và mở chat theo từng môn" },
  { prompt: "Quản lý Skills", icon: "✧", title: "Quản lý Skills", hint: "Xem chức năng và skill mở rộng" },
  { prompt: "Kiểm tra trạng thái kết nối", icon: "▧", title: "Kết nối dịch vụ", hint: "Kiểm tra Google Calendar và hộp thư" },
  { prompt: "Tạo lịch cá nhân: ", icon: "◷", title: "Tạo lịch cá nhân", hint: "Lưu trên máy, nhắc hẹn qua Google Calendar" },
  { prompt: "Đăng ký học phần theo mã học phần: ", icon: "▤", title: "Đăng ký học phần", hint: "Cung cấp mã học phần và học kỳ" },
  { prompt: "Đăng ký lịch học theo mã lớp: ", icon: "▦", title: "Đăng ký lịch học", hint: "Cung cấp mã lớp và học kỳ" },
];
const PROMPT_PREFIX = /^(Tạo lịch cá nhân:|Soạn đơn\/email:|Đăng ký học phần theo mã học phần:|Đăng ký lịch học theo mã lớp:)\s*/i;

// Sent for a file without words. The server matches this exact text and asks what to do with the file
// (app/core/tasks/task_agent.py, ATTACHMENT_ONLY_QUESTIONS); tests/chat/test_attachment_only_question.py keeps the two in step.
export const ATTACHMENT_ONLY_QUESTION = "Mình gửi tệp này.";
const PROJECT_ATTACHMENT_QUESTION = "Hãy tóm tắt tài liệu vừa tải và nêu các ý chính.";

const PROJECT_DOCUMENT = /\.(pdf|docx?|pptx?|xlsx?|txt|csv|md)$/i;  // kept in the project when sent

/** Why a file cannot be attached, or null when it can. */
export function attachmentProblem(file: File, inProject: boolean): string | null {
  const image = /^image\/(png|jpeg)$/.test(file.type);
  const text = /\.(txt|csv|md|xlsx?)$/i.test(file.name) || /^text\/(plain|csv|markdown)$/.test(file.type);
  const document = (inProject ? PROJECT_DOCUMENT : /\.(pdf|docx?|pptx?)$/i).test(file.name);
  if (!image && !text && !document) {
    return "Hỗ trợ ảnh PNG/JPG, PDF, Word (DOCX, DOC), PowerPoint (PPTX, PPT), Excel (XLSX, XLS) và TXT/CSV/MD.";
  }
  const limit = document ? 20 : 8;
  return file.size > limit * 1024 * 1024 ? `Tệp tối đa ${limit} MB.` : null;
}

/** focus(); insert(text): put text in the box (replacing what is there) without sending it. */
export type ComposerHandle = { focus(): void; insert(text: string): void };

export const Composer = forwardRef<ComposerHandle, {
  projectId: string | null; busy: boolean; placeholder: string;
  /** Send a message; resolves true once the attachment was uploaded (it is then removed from the box; when it was not,
   *  the typed question is put back with it). */
  onSend: (question: string, file: File | null) => Promise<boolean>;
  onNotice: (text: string) => void;
  /** While a turn runs, the send button becomes Dừng (Esc) and calls this. */
  onStop?: () => void;
  /** The model picker (chat/ModelPicker.tsx), in place of the "BK-Agent · Tự động" line. */
  modelPicker?: ReactNode;
}>(function Composer({ projectId, busy, placeholder, onSend, onNotice, onStop, modelPicker }, ref) {
  const [text, setText] = useState(() => unsentText.load(projectId));
  useEffect(() => unsentText.save(projectId, text), [projectId, text]);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [announce, setAnnounce] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const plus = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const tools = useRef<HTMLDivElement>(null);
  const inProject = Boolean(projectId);

  useImperativeHandle(ref, () => ({
    focus: () => input.current?.focus(),
    insert: (value: string) => {
      setText(value);
      window.setTimeout(() => {  // after the render: caret at the end of the inserted text
        const node = input.current;
        if (!node) return;
        node.focus();
        node.setSelectionRange(node.value.length, node.value.length);
      });
    },
  }), []);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);
  useEffect(() => {  // grow with the text up to 170 px
    const node = input.current;
    if (!node) return;
    // Measured at height auto with the transition held, then put back, so the box grows smoothly from its old height
    // to the new one (bk-extras.css; no transition when the motion is off).
    const before = node.style.height;
    node.style.transition = "none";
    node.style.height = "auto";
    const target = `${Math.min(node.scrollHeight, 170)}px`;
    node.style.height = before;
    void node.offsetHeight;  // the old height is the transition's start
    node.style.transition = "";
    node.style.height = target;
    // A scrollbar only past 170 px: at a screen scale of 125% or a text size other than Vừa (layout/display.ts) the
    // height rounds a fraction of a pixel below the text, and a scrollbar showed on a one-line box.
    node.style.overflowY = node.scrollHeight > 171 ? "auto" : "hidden";
  }, [text]);
  useEffect(() => {
    if (!menuOpen) return;
    const outside = (event: Event) => { if (!tools.current?.contains(event.target as Node)) setMenuOpen(false); };
    const escape = (event: globalThis.KeyboardEvent) => { if (event.key === "Escape") { setMenuOpen(false); plus.current?.focus(); } };
    document.addEventListener("click", outside);
    document.addEventListener("focusin", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("click", outside);
      document.removeEventListener("focusin", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [menuOpen]);

  const clear = (said = "Đã bỏ tệp đính kèm.") => {
    setFile(null);
    setPreview(null);
    if (picker.current) picker.current.value = "";
    setAnnounce(said);
  };
  const attach = (chosen: File | null | undefined) => {
    if (!chosen || busy) return;
    if (picker.current) picker.current.value = "";
    const problem = attachmentProblem(chosen, inProject);
    if (problem) { onNotice(problem); return; }
    setFile(chosen);
    setPreview(/^image\/(png|jpeg)$/.test(chosen.type) ? URL.createObjectURL(chosen) : null);
    setAnnounce(`Đã đính kèm ${chosen.name}`);
  };
  const submit = async (event?: FormEvent) => {
    event?.preventDefault();
    if (busy) return;
    const question = text.trim() || (file ? (inProject ? PROJECT_ATTACHMENT_QUESTION : ATTACHMENT_ONLY_QUESTION) : "");
    if (!question) return;
    setMenuOpen(false);
    setText("");
    const sent = await onSend(question, file);
    if (!file) return;
    if (sent) clear("");
    else setText(current => current || text);  // the upload failed or was stopped: the question stays with its file
  };
  const onKey = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); submit(); }
  };
  const onMenuKey = (event: KeyboardEvent) => {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    const items = [...(menu.current?.querySelectorAll("button") ?? [])];
    const index = items.indexOf(document.activeElement as HTMLButtonElement);
    items[(index + (event.key === "ArrowDown" ? 1 : -1) + items.length) % items.length]?.focus();
  };
  const openMenu = (focus: boolean) => {
    setMenuOpen(true);
    if (focus) window.setTimeout(() => menu.current?.querySelector("button")?.focus());
  };
  const insertPrompt = (prompt: string) => {
    setText(current => prompt + current.trim().replace(PROMPT_PREFIX, ""));
    setMenuOpen(false);
    input.current?.focus();
  };
  const onPaste = (event: ClipboardEvent) => {
    // Word, Excel and web pages put a picture of the copied text next to the text: paste the text, not the picture.
    if (event.clipboardData?.types.includes("text/plain")) return;
    const pasted = [...(event.clipboardData?.items ?? [])].filter(item => item.kind === "file").map(item => item.getAsFile()).filter(Boolean);
    if (pasted.length) { event.preventDefault(); attach(pasted[0]); }
  };
  // A file may be dropped anywhere on the chat page, not only on this box: elsewhere the browser would open the file in
  // place of the app. The ref keeps the window listeners on the current render's attach.
  const dropped = useRef(attach);
  dropped.current = attach;
  useEffect(() => {
    const hasFile = (event: DragEvent) => Boolean(event.dataTransfer?.types.includes("Files"));
    const over = (event: DragEvent) => { if (hasFile(event)) { event.preventDefault(); setDragging(true); } };
    const leave = (event: DragEvent) => { if (!event.relatedTarget) setDragging(false); };  // left the window
    const drop = (event: DragEvent) => {
      if (!hasFile(event)) return;
      event.preventDefault();
      setDragging(false);
      dropped.current(event.dataTransfer?.files[0]);
    };
    window.addEventListener("dragover", over);
    window.addEventListener("dragleave", leave);
    window.addEventListener("drop", drop);
    return () => {
      window.removeEventListener("dragover", over);
      window.removeEventListener("dragleave", leave);
      window.removeEventListener("drop", drop);
    };
  }, []);
  const isImage = Boolean(preview);

  return (
    <form className="composer" onSubmit={submit}>
      <label className="sr-only" htmlFor="question">Câu hỏi</label>
      <div className={`composer-box${dragging && !busy ? " drag-over" : ""}`} onPaste={onPaste}>
        {/* Always present, hidden when empty: the stylesheet dims the send button while the box is empty with
            .composer-box:has(textarea:placeholder-shown):has(.attachment-preview[hidden]) #send */}
        <div className="attachment-preview" hidden={!file}>
          {file && <>
            {isImage ? <img src={preview!} alt="Ảnh đính kèm" /> : <span id="attachment-icon" aria-hidden="true">▤</span>}
            <div><strong>{file.name}</strong>
              <span id="attachment-detail">{Math.max(1, Math.ceil(file.size / 1024))} KB · {inProject && PROJECT_DOCUMENT.test(file.name)
                ? "sẽ thêm vào tài liệu dự án khi gửi" : "gửi kèm tin nhắn tiếp theo"}</span></div>
            <button id="remove-attachment" type="button" aria-label="Bỏ tệp đính kèm" disabled={busy}
                    onClick={() => { clear(); input.current?.focus(); }}>×</button>
          </>}
        </div>
        <div className="composer-input-row">
          <textarea id="question" ref={input} rows={1} maxLength={30000} placeholder={placeholder} value={text}
                    onChange={event => setText(event.target.value)} onKeyDown={onKey} />
          {busy && onStop
            ? <button id="send" type="button" className="is-stop" aria-label="Dừng (Esc)" title="Dừng (Esc)" onClick={onStop}>
                <svg viewBox="0 0 20 20" width="14" height="14" aria-hidden="true"><rect x="3" y="3" width="14" height="14" rx="2.5" fill="currentColor" /></svg>
              </button>
            : <button id="send" type="submit" aria-label="Gửi tin nhắn" title="Gửi (Enter)" disabled={busy}>
                <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M10 16V4M5 9l5-5 5 5" /></svg>
              </button>}
        </div>
        <input ref={picker} type="file" hidden aria-label="Chọn ảnh hoặc tệp" disabled={busy}
               accept=".pdf,.docx,.doc,.pptx,.ppt,.xlsx,.xls,.txt,.csv,.md,image/png,image/jpeg,text/plain,text/csv,text/markdown"
               onChange={event => attach(event.target.files?.[0])} />
      </div>
      <div className="composer-toolbar">
        <div className="composer-tools" ref={tools}>
          <button ref={plus} type="button" className="composer-plus" aria-label="Thêm tác vụ hoặc đính kèm" title="Thêm tác vụ hoặc đính kèm"
                  aria-haspopup="menu" aria-expanded={menuOpen} aria-controls="composer-menu" disabled={busy}
                  onClick={() => (menuOpen ? setMenuOpen(false) : openMenu(false))}
                  onKeyDown={event => { if (event.key === "ArrowDown") { event.preventDefault(); openMenu(true); } }}>
            <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true"><path d="M10 4v12M4 10h12" /></svg>
          </button>
          <div id="composer-menu" ref={menu} className="composer-menu" role="menu" aria-label="Tác vụ trong chat" hidden={!menuOpen} onKeyDown={onMenuKey}>
            {!inProject && PROMPTS.map(item => (
              <button key={item.title} type="button" role="menuitem" onClick={() => insertPrompt(item.prompt)}>
                <span aria-hidden="true">{item.icon}</span><span>{item.title}<small>{item.hint}</small></span>
              </button>
            ))}
            <button id="attach-file" type="button" role="menuitem" onClick={() => { setMenuOpen(false); picker.current?.click(); }}>
              <span aria-hidden="true">＋</span>
              <span>Thêm ảnh &amp; tệp<small>PDF, Word, PowerPoint tối đa 20 MB · {inProject ? "Excel, TXT, CSV, MD tối đa 20 MB · ảnh 8 MB" : "ảnh, Excel, TXT, CSV, MD tối đa 8 MB"}</small></span>
            </button>
          </div>
        </div>
        <button type="button" className="composer-icon" aria-label="Đính kèm ảnh hoặc tệp" title="Đính kèm ảnh/tệp (hoặc kéo thả vào khung chat, dán bằng Ctrl+V)"
                disabled={busy} onClick={() => picker.current?.click()}>
          <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m15.5 9.5-5.6 5.6a3.5 3.5 0 0 1-5-5l6-6a2.3 2.3 0 0 1 3.3 3.3l-6 6a1.2 1.2 0 0 1-1.7-1.7l5.4-5.4" /></svg>
        </button>
        <p className="composer-note">BK-Agent có thể nhầm. Hãy kiểm tra nguồn trích dẫn trước khi làm thủ tục.</p>
        {modelPicker ?? <span className="composer-hint" title="Hệ thống tự chọn cách tra cứu phù hợp">{inProject ? "Trợ lý học tập trong dự án" : "BK-Agent · Tự động"}</span>}
      </div>
      <span className="sr-only" role="status">{announce}</span>
    </form>
  );
});
