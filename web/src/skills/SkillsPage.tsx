// Skills page. First the extension skills of user_skills/ (view or download their folder; enable, disable, delete) and
// ZIP uploads that wait for the student's review before they are published. Below them the built-in
// skills: the folders of skills/ on the server, one row each and nothing merged or hidden here (a merge happens in the
// backend's folders, never only on this page); a click opens the folder view (SkillFolder.tsx: every file of the folder,
// scripts/ included, and «Tải về» as a ZIP).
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

export type SkillRow = { id: string; name: string; description: string; version?: string; enabled: boolean; builtin?: boolean; blocked?: string | null };
export type BuiltinSkill = SkillRow & { command?: string | null; folder?: string };
type PendingVersion = { id: string; name: string; description: string; version: string; blocked?: string | null };
type SkillList = { skills: SkillRow[]; builtins?: BuiltinSkill[]; pending_versions?: PendingVersion[] };
type Review = { manifest: { name: string; version: string; description: string; publisher: string; standard?: boolean; skipped?: string[]; unrunnable?: string[]; scripts?: { name: string; entry: string; description: string }[] };
                content_hash: string; files: string[]; instructions: string;
                references?: { path: string; when: string[]; content: string | null }[];
                scripts?: { path: string; content: string; warnings: string[] }[];
                blocked?: string | null };

const MAX_UPLOAD = 2 * 1024 * 1024;
const ALWAYS = "*";  // a reference that goes with the skill whatever the question says (skill_package.py)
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
  const [reviewNote, setReviewNote] = useState("");         // the approval's progress or refusal, in the dialog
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
    if (selected.size > MAX_UPLOAD) { setMessage("Tệp skill tối đa 2 MB."); return; }
    setMessage("Đang kiểm tra và thêm skill…");
    await run("upload", async () => {
      const type = /\.md$/i.test(selected.name) ? "text/markdown" : "application/zip";
      const result = await api<{ name: string; version: string; skipped?: string[] }>("/v1/skills",
        { method: "POST", headers: { "Content-Type": type }, body: selected });
      setMessage(`Đã tải ${result.name} v${result.version}; skill đang chờ bạn xem và duyệt.`
        + (result.skipped?.length ? " Có tệp BK-Agent không dùng được, bấm «Xem» để biết tệp nào." : ""));
    });
  };

  // «Duyệt và bật»: the server asks the model about the name and description first, so it can take a while and it can
  // say no. The answer is said in the dialog: the page's own message line is behind it.
  const approve = async ({ id, version, name }: PendingVersion) => {
    const shownHere = (current: { version: PendingVersion } | null) => current?.version.id === id && current.version.version === version;
    const path = `/v1/skills/${encode(id)}/versions/${encode(version)}`;
    setBusy("review");
    setReviewNote("Đang kiểm tra tên và mô tả bằng model…");
    try {
      await api(`${path}/publish`, json({}));
      setReviewNote("");
      setMessage(`Đã duyệt và bật ${name} v${version}.`);
      setReview(current => shownHere(current) ? null : current);
    } catch (error) {
      setReviewNote((error as Error).message);
      const data = await api<Review>(path).catch(() => null);  // a refusal is kept: the dialog now says it is blocked
      if (data) setReview(current => current && shownHere(current) ? { ...current, data } : current);
    } finally {
      setBusy(null);
      await load().catch(() => undefined);
    }
  };

  const openReview = async (version: PendingVersion) => {
    setReviewNote("");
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
            <input ref={file} type="file" accept=".zip,.skill,.md,application/zip,text/markdown" hidden aria-label="Chọn tệp ZIP hoặc SKILL.md"
                   onChange={event => upload(event.target.files?.[0])} />
          </div>
          {skills !== null && (shown.skills.length > 0 || shown.pending.length > 0) && <>
            <h2 className="skill-section-title">Skill mở rộng</h2>
            <p className="skill-section-note">Mỗi skill là một thư mục trong <code>user_skills/</code>; «Xem» mở toàn bộ tệp, kể cả mã; «Tải về» lưu thư mục thành tệp ZIP.</p>
          </>}
          <div className="connection-list" aria-live="polite">
            {skills === null ? <Skeleton text="Đang tải skills…" rows={4} />
              : !shown.skills.length && !shown.pending.length
                ? (shown.builtins.length ? null
                  : <p className="empty-state">{term ? "Không tìm thấy skill phù hợp." : "Chưa có skill nào. Bấm “Thêm skill” để chọn tệp ZIP hoặc SKILL.md."}</p>)
                : <>
                  {shown.skills.map(skill => (
                    <article key={skill.id} className="connection-row skill-row">
                      <div className="connection-icon skill" aria-hidden="true"><SkillIcon /></div>
                      <div className="connection-details">
                        <h2>{skill.name}</h2>
                        <p>{skill.description}</p>
                        {skill.blocked && <p className="skill-review-warning">Agent không dùng skill này: tên hoặc mô tả {skill.blocked}.</p>}
                      </div>
                      <span className={`connection-status${skill.enabled && !skill.blocked ? " connected" : ""}`}>
                        {skill.blocked ? "Bị chặn" : skill.builtin ? "Tích hợp sẵn" : skill.enabled ? "Đang bật" : "Đã tắt"}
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
                        {version.blocked && <p className="skill-review-warning">Agent sẽ không dùng skill này: tên hoặc mô tả {version.blocked}.</p>}
                      </div>
                      <span className="connection-status">Chờ duyệt</span>
                      <button type="button" className="connection-action" onClick={() => openReview(version)}>Xem</button>
                    </article>
                  ))}
                </>}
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
                {review.data.blocked
                  ? <p className="skill-review-warning">Không duyệt được: tên hoặc mô tả {review.data.blocked}. Nếu bạn tự viết skill
                      này, hãy sửa mô tả để chỉ nói skill làm gì rồi tải lên lại.</p>
                  : <p>Khi bật, agent đọc tên và 200 ký tự đầu của mô tả ở mọi lượt chat để biết lúc nào dùng skill. Khi bạn bấm
                      «Duyệt và bật», app gửi tên và mô tả (không gửi tệp nào) cho model đang dùng để kiểm tra, tốn một lượt gọi. Model
                      cũng có thể bỏ sót: chỉ duyệt khi mô tả nói skill làm gì, không ra lệnh hay đòi hỏi điều gì.</p>}
                {review.data.manifest.standard && (
                  <p>Skill này viết cho agent khác, chỉ có SKILL.md nên BK-Agent tự ghi phần khai báo. Ở đây skill chỉ giúp viết
                    câu trả lời{(review.data.manifest.scripts ?? []).length > 0 ? " và chạy các script liệt kê dưới đây" : ""}; công cụ khác nó nhắc
                    tới không chạy.</p>
                )}
                {(review.data.manifest.scripts ?? []).length > 0 && <>
                  <p>Script chạy được trong sandbox, mỗi lần đều hỏi bạn:</p>
                  <ul>{review.data.manifest.scripts!.map(script => (
                    <li key={script.name}><code>{script.entry}</code>: {script.description}</li>))}</ul>
                </>}
                {(review.data.manifest.unrunnable ?? []).length > 0 && <>
                  <p className="skill-review-warning">Script không chạy được ở đây nên đã bỏ:</p>
                  <ul className="skill-review-warning">{review.data.manifest.unrunnable!.map(line => <li key={line}>{line}</li>)}</ul>
                </>}
                {(review.data.manifest.skipped ?? []).length > 0 && (
                  <p className="skill-review-warning">Tệp không dùng được nên đã bỏ: {review.data.manifest.skipped!.join(", ")}.</p>
                )}
                <pre id="skill-review-instructions">{review.data.instructions}</pre>
                {(review.data.references ?? []).map(reference => (
                  <details key={reference.path}>
                    <summary>Tài liệu <code>{reference.path}</code> · {reference.when.includes(ALWAYS) ? "luôn đi cùng skill"
                      : `đi cùng khi câu hỏi có: ${reference.when.join(", ")}`}</summary>
                    <pre className="skill-review-script">{reference.content ?? "Không đọc được tệp này."}</pre>
                  </details>
                ))}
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
                <p className={busyClass("connection-message skill-review-note", reviewNote)} role="status">{reviewNote}</p>
                <button type="button" className="mbtn primary" disabled={busy === "review" || Boolean(review.data.blocked)}
                        onClick={() => void approve(review.version)}>Duyệt và bật</button>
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
