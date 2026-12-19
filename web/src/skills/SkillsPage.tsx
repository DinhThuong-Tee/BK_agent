// Skills page. The built-in skills are the folders of skills/ on the server, one row each and nothing merged or
// hidden here (a merge happens in the backend's folders, never only on this page); a click opens the folder view
// (SkillFolder.tsx: every file of the folder, scripts/ included, and «Tải về» as a ZIP). Below them: the extension
// skills of user_skills/ (view or download their folder; enable, disable, delete) and ZIP uploads that wait for the
// student's review before they are published.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, json } from "../api/client";
import { Icons } from "../layout/icons";
import { SettingsTabs } from "../layout/SettingsTabs";
import { Shell } from "../layout/Shell";
import { Skeleton } from "../layout/EmptyState";
import { SkillFolder, downloadPath, type SkillSource } from "./SkillFolder";
import { SkillIcon } from "./SkillIcon";
import { askConfirm } from "../layout/popup";
import { busyClass } from "../layout/shimmer";

export type SkillRow = { id: string; name: string; description: string; version?: string; enabled: boolean; builtin?: boolean };
export type BuiltinSkill = SkillRow & { command?: string | null; folder?: string };
type PendingVersion = { id: string; name: string; description: string; version: string };
type SkillList = { skills: SkillRow[]; builtins?: BuiltinSkill[]; pending_versions?: PendingVersion[] };
type Review = { manifest: { name: string; version: string; description: string; publisher: string };
                content_hash: string; files: string[]; instructions: string;
                scripts?: { path: string; content: string; warnings: string[] }[] };

const MAX_ZIP = 2 * 1024 * 1024;
const encode = encodeURIComponent;
const matches = (term: string, item: { id: string; name: string; description: string }) =>
  `${item.id} ${item.name} ${item.description}`.toLocaleLowerCase("vi").includes(term);

export function SkillsPage() {
  const [builtins, setBuiltins] = useState<BuiltinSkill[]>([]);
  const [skills, setSkills] = useState<SkillRow[] | null>(null);
  const [openSkill, setOpenSkill] = useState<{ id: string; source: SkillSource } | null>(null);
  const [pending, setPending] = useState<PendingVersion[]>([]);
  const [term, setTerm] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState<string | null>(null);   // the id of the row or action in progress
  const [review, setReview] = useState<{ version: PendingVersion; data: Review } | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);

  const load = useCallback(async () => {
    const data = await api<SkillList>("/v1/skills");
    setBuiltins(data.builtins ?? []);
    setSkills(data.skills);
    setPending(data.pending_versions ?? []);
  }, []);

  useEffect(() => {
    load().catch(error => { setBuiltins([]); setSkills([]); setMessage(error.message); });
  }, [load]);
  useEffect(() => {
    if (review && !dialog.current?.open) dialog.current?.showModal?.();
    if (!review && dialog.current?.open) dialog.current.close?.();
  }, [review]);

  const run = async (key: string, action: () => Promise<unknown>, done?: string) => {
    setBusy(key);
    try {
      await action();
      if (done) setMessage(done);
      await load();
      return true;
    } catch (error) {
      setMessage((error as Error).message);
      return false;
    } finally {
      setBusy(null);
    }
  };

  const upload = async (selected: File | undefined) => {
    if (file.current) file.current.value = "";
    if (!selected) return;
    if (selected.size > MAX_ZIP) { setMessage("Tệp ZIP tối đa 2 MB."); return; }
    setMessage("Đang kiểm tra và thêm skill…");
    await run("upload", async () => {
      const result = await api<{ name: string; version: string }>("/v1/skills",
        { method: "POST", headers: { "Content-Type": "application/zip" }, body: selected });
      setMessage(`Đã tải ${result.name} v${result.version}; skill đang chờ bạn xem và duyệt.`);
    });
  };

  const openReview = async (version: PendingVersion) => {
    try {
      const data = await api<Review>(`/v1/skills/${encode(version.id)}/versions/${encode(version.version)}`);
      setReview({ version, data });
    } catch (error) {
      setMessage((error as Error).message);
    }
  };

  const shown = useMemo(() => {
    const needle = term.trim().toLocaleLowerCase("vi");
    return { builtins: builtins.filter(item => matches(needle, { ...item, description: `${item.description} ${item.command ?? ""} ${item.folder ?? ""}` })),
             skills: (skills ?? []).filter(item => matches(needle, item)), pending: pending.filter(item => matches(needle, item)) };
  }, [builtins, skills, pending, term]);

  return (
    <Shell active="/skills" className="connections-shell">
      <section className="connections-panel">
        <div className="connections-content">
          <SettingsTabs active="/skills" />
          <div className="connections-heading"><div>
            <p className="section-label">KHẢ NĂNG &amp; MỞ RỘNG</p><h1>Skills</h1>
            <p>Các việc cụ thể bạn có thể nhờ ngay trong chat bằng lời nói tự nhiên; bạn cũng có thể thêm skill tư vấn riêng.</p>
          </div></div>
          {openSkill ? <SkillFolder skillId={openSkill.id} source={openSkill.source} onBack={() => setOpenSkill(null)} /> : <>
          <div className="connections-toolbar">
            <label className="search-box"><span aria-hidden="true">⌕</span>
              <input type="search" placeholder="Tìm kiếm skill" aria-label="Tìm kiếm skill" value={term}
                     onChange={event => setTerm(event.target.value)} />
            </label>
            <button className="skill-upload" type="button" disabled={busy === "upload"} onClick={() => file.current?.click()}>{Icons.upload}<span>Thêm skill</span></button>
            <input ref={file} type="file" accept=".zip,application/zip" hidden aria-label="Chọn gói ZIP"
                   onChange={event => upload(event.target.files?.[0])} />
          </div>
          {skills !== null && shown.builtins.length > 0 && <>
            <h2 className="skill-section-title">Skill tích hợp</h2>
            <p className="skill-section-note">Mỗi skill là một thư mục trong <code>skills/</code> của app; bấm để xem mọi tệp, kể cả mã trong <code>scripts/</code>, hoặc tải cả thư mục về.</p>
            <div className="connection-list skill-builtin-list">
              {shown.builtins.map(skill => (
                <article key={skill.id} className="connection-row skill-row skill-row-open" role="button" tabIndex={0}
                         aria-label={`Xem thư mục skill ${skill.name}`} onClick={() => setOpenSkill({ id: skill.id, source: "builtin" })}
                         onKeyDown={event => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); setOpenSkill({ id: skill.id, source: "builtin" }); } }}>
                  <div className="connection-icon skill" aria-hidden="true"><SkillIcon folder={skill.folder} /></div>
                  <div className="connection-details">
                    <h2>{skill.name}</h2>
                    <p>{skill.description}{skill.command ? ` · ${skill.command}` : ""}</p>
                    {skill.folder && <p className="skill-folder-tag">skills/{skill.folder}/</p>}
                  </div>
                  <span className="skill-open-hint" aria-hidden="true">Xem<span className="skill-open-chevron">›</span></span>
                </article>
              ))}
            </div>
          </>}
          {skills !== null && (shown.skills.length > 0 || shown.pending.length > 0) && <>
            <h2 className="skill-section-title">Skill mở rộng</h2>
            <p className="skill-section-note">Mỗi skill là một thư mục trong <code>user_skills/</code>; «Xem» mở toàn bộ tệp, kể cả mã; «Tải về» lưu thư mục thành tệp ZIP.</p>
          </>}
          <div className="connection-list" aria-live="polite">
            {skills === null ? <Skeleton text="Đang tải skills…" rows={4} />
              : !shown.skills.length && !shown.pending.length
                ? (shown.builtins.length ? null
                  : <p className="empty-state">{term ? "Không tìm thấy skill phù hợp." : "Chưa có skill nào. Bấm “Thêm skill” để tải gói ZIP lên."}</p>)
                : <>
                  {shown.skills.map(skill => (
                    <article key={skill.id} className="connection-row skill-row">
                      <div className="connection-icon skill" aria-hidden="true"><SkillIcon /></div>
                      <div className="connection-details">
                        <h2>{skill.name}</h2>
                        <p>{skill.description}</p>
                      </div>
                      <span className={`connection-status${skill.enabled ? " connected" : ""}`}>
                        {skill.builtin ? "Tích hợp sẵn" : skill.enabled ? "Đang bật" : "Đã tắt"}
                      </span>
                      <button type="button" className="connection-action" aria-label={`Xem thư mục skill ${skill.name}`}
                              onClick={() => setOpenSkill({ id: skill.id, source: "installed" })}>Xem</button>
                      <a className="connection-action skill-download" href={downloadPath("installed", skill.id)}
                         download={`${skill.id}.zip`} aria-label={`Tải skill ${skill.name} về (.zip)`}>{Icons.download}<span>Tải về</span></a>
                      {!skill.builtin && <>
                        <button type="button" className="connection-action" disabled={busy === skill.id}
                                onClick={() => run(skill.id, () => api(`/v1/skills/${encode(skill.id)}`,
                                  { method: "PATCH", body: JSON.stringify({ enabled: !skill.enabled }) }))}>
                          {skill.enabled ? "Tắt" : "Bật"}
                        </button>
                        <button type="button" className="connection-action skill-remove" disabled={busy === skill.id}
                                onClick={async () => await askConfirm(`Xóa skill “${skill.name}” khỏi máy?`, { title: "Xóa skill?", confirmLabel: "Xóa", danger: true }) &&
                                  run(skill.id, () => api(`/v1/skills/${encode(skill.id)}`, { method: "DELETE" }), "Đã xóa skill.")}>
                          Xóa
                        </button>
                      </>}
                    </article>
                  ))}
                  {shown.pending.map(version => (
                    <article key={`${version.id}@${version.version}`} className="connection-row skill-row skill-pending-row">
                      <div className="connection-icon skill" aria-hidden="true">◷</div>
                      <div className="connection-details">
                        <h2>{version.name} · v{version.version}</h2>
                        <p>{version.description} · Chờ bạn xem và duyệt</p>
                      </div>
                      <span className="connection-status">Chờ duyệt</span>
                      <button type="button" className="connection-action" onClick={() => openReview(version)}>Xem</button>
                    </article>
                  ))}
                </>}
          </div>
          </>}
          <p className={busyClass("connection-message", message)} role="status">{message}</p>
          <dialog ref={dialog} className="bk-dialog skill-review-dialog" aria-labelledby="skill-review-title" onClose={() => setReview(null)}>
            {review && <>
              <div className="bk-dialog-head">
                <h2 id="skill-review-title">{review.data.manifest.name} · v{review.data.manifest.version}</h2>
                <button type="button" className="bk-dialog-close" aria-label="Đóng" onClick={() => setReview(null)}>×</button>
              </div>
              <div className="skill-review-body">
                <p id="skill-review-meta">
                  {`${review.data.manifest.description}\nPublisher: ${review.data.manifest.publisher}\nSHA-256: ${review.data.content_hash}\nFiles: ${review.data.files.join(", ")}`}
                </p>
                <pre id="skill-review-instructions">{review.data.instructions}</pre>
                {(review.data.scripts ?? []).map(script => (
                  <div key={script.path}>
                    <h3>Script <code>{script.path}</code></h3>
                    {script.warnings.length > 0 && (
                      <p className="skill-review-warning">Mã này có vẻ: {script.warnings.join("; ")}.</p>
                    )}
                    <pre className="skill-review-script">{script.content}</pre>
                  </div>
                ))}
                <p>Publisher do gói tự khai báo, chưa được xác minh. Tệp trong <code>tools/</code> chỉ được liệt kê. Script trong
                  {" "}<code>scripts/</code> chỉ chạy khi bạn cho phép từng lần, trong sandbox không có mạng và không đọc được tệp
                  nào khác trên máy; đọc mã ở trên trước khi duyệt.</p>
              </div>
              <div className="skill-review-actions">
                <button type="button" className="mbtn primary" disabled={busy === "review"}
                        onClick={async () => {
                          const { id, version, name } = review.version;
                          if (await run("review", () => api(`/v1/skills/${encode(id)}/versions/${encode(version)}/publish`, json({})),
                                        `Đã duyệt và bật ${name} v${version}.`)) setReview(null);
                        }}>Duyệt và bật</button>
                <button type="button" className="mbtn danger" disabled={busy === "review"}
                        onClick={async () => {
                          const { id, version, name } = review.version;
                          if (!await askConfirm(`Từ chối và xóa ${name} v${version}?`, { title: "Từ chối bản chờ?", confirmLabel: "Từ chối và xóa", danger: true })) return;
                          if (await run("review", () => api(`/v1/skills/${encode(id)}/versions/${encode(version)}`, { method: "DELETE" }),
                                        "Đã xóa bản skill đang chờ duyệt.")) setReview(null);
                        }}>Từ chối và xóa bản chờ</button>
              </div>
            </>}
          </dialog>
          <div className="connection-help"><span aria-hidden="true">✳</span><div>
            <strong>Skill tích hợp và skill mở rộng</strong>
            <p>Skill tích hợp là các thư mục trong <code>skills/</code> của app (mỗi thư mục có SKILL.md, references/ và
              scripts/; trang hiện đủ cả ba và tải được cả thư mục), như tra cứu HUST, lịch, đăng ký và soạn đơn/email. Skill ZIP do người dùng tải lên bổ sung hướng dẫn tư vấn; script trong ZIP chỉ chạy khi bạn cho phép từng lần,
              trong sandbox không có mạng, không đọc được tệp của máy và không có quyền thao tác nào.</p>
          </div></div>
        </div>
      </section>
    </Shell>
  );
}
