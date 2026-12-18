// "Quản lý dự án / Skills / Kết nối" asked in the chat: a compact card with the common actions and a link to the
// full page (the full pages own editing, documents and reviews; the old card copied all of that).
import { memo, useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { api, ApiError, json } from "../api/client";
import { createProject, documentCount, listProjects, openProjectChat, type Project } from "../api/projects";
import { loopbackChat } from "../chat/session";
import { startOAuth, type ConnectResult } from "../desktop";
import type { CardContext, CardProps } from "./types";
import { askConfirm } from "../layout/popup";
import { busyClass } from "../layout/shimmer";

type SkillRow = { id: string; name: string; enabled: boolean; builtin?: boolean };
type SkillList = { skills: SkillRow[]; builtins?: SkillRow[]; pending_versions?: { id: string; name: string; version: string }[] };
const TITLES = { projects: "Dự án học tập", skills: "Thư viện skills", connections: "Kết nối dịch vụ" } as const;
const PAGES = { projects: "/projects", skills: "/skills", connections: "/connections" } as const;

function Row({ label, children }: { label: string; children?: ReactNode }) {
  return <div className="chat-manager-row"><span>{label}</span>{children}</div>;
}

function Projects({ say }: { say: (text: string) => void }) {
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [name, setName] = useState("");
  const load = useCallback(() => listProjects().then(setProjects), []);
  useEffect(() => { load().catch(error => say(error.message)); }, [load, say]);
  const create = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await createProject(name.trim());
      setName("");
      say("Đã tạo dự án.");
      await load();
    } catch (error) { say((error as Error).message); }
  };
  return <>
    <form className="chat-request-fields" onSubmit={create}>
      <label className="chat-request-field"><span>Tên dự án</span>
        <input required maxLength={120} value={name} onChange={event => setName(event.target.value)} /></label>
      <button type="submit" className="chat-action">Tạo dự án</button>
    </form>
    {projects?.length === 0 && <p>Chưa có dự án nào.</p>}
    {projects?.map(project => (
      <Row key={project.id} label={[project.name, project.subject, documentCount(project)].filter(Boolean).join(" · ")}>
        <button type="button" className="chat-action" onClick={() => openProjectChat(project.id)}>Mở chat dự án</button>
        <a className="chat-action" href={`/projects/${encodeURIComponent(project.id)}`}>Tổng quan</a>
      </Row>
    ))}
  </>;
}

function Skills({ say }: { say: (text: string) => void }) {
  const [list, setList] = useState<SkillList | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const load = useCallback(() => api<SkillList>("/v1/skills").then(setList), []);
  useEffect(() => { load().catch(error => say(error.message)); }, [load, say]);
  const toggle = async (skill: SkillRow) => {
    setBusy(skill.id);
    try {
      await api(`/v1/skills/${encodeURIComponent(skill.id)}`, { method: "PATCH", body: JSON.stringify({ enabled: !skill.enabled }) });
      await load();
    } catch (error) { say((error as Error).message); }
    finally { setBusy(null); }
  };
  if (!list) return null;
  return <>
    {[...(list.builtins ?? []), ...list.skills].map(skill => (
      <Row key={skill.id} label={`${skill.name} · ${skill.builtin ? "Tích hợp sẵn" : skill.enabled ? "Đang bật" : "Đã tắt"}`}>
        {!skill.builtin && <button type="button" className="chat-action" disabled={busy === skill.id} aria-label={`${skill.enabled ? "Tắt" : "Bật"} ${skill.name}`}
                                   onClick={() => toggle(skill)}>{skill.enabled ? "Tắt" : "Bật"}</button>}
      </Row>
    ))}
    {(list.pending_versions ?? []).map(version => (
      <Row key={`${version.id}@${version.version}`} label={`${version.name} v${version.version} · Chờ duyệt`}>
        <a className="chat-action" href="/skills">Xem và duyệt</a>
      </Row>
    ))}
  </>;
}

function Connections({ say, ctx }: { say: (text: string) => void; ctx: CardContext }) {
  const [google, setGoogle] = useState<{ configured: boolean; connected: boolean } | null>(null);
  const [telegram, setTelegram] = useState<{ connected: boolean } | null>(null);
  const load = useCallback(() => Promise.all([api<typeof google>("/v1/google/status").then(setGoogle),
                                               api<typeof telegram>("/v1/telegram/status").then(setTelegram)]), []);
  useEffect(() => { load().catch(error => say(error.message)); }, [load, say]);
  const disconnect = async (url: string, question: string, done: string) => {
    if (!await askConfirm(question, { title: "Ngắt kết nối?", confirmLabel: "Ngắt kết nối", danger: true })) return;
    try {
      const result = await api<{ message?: string }>(url, json({}));
      say(result?.message ?? done);
      await load();
    } catch (error) { say((error as Error).message); }
  };
  const [moveTo, setMoveTo] = useState<string | null>(null);
  const connectGoogle = () => api<ConnectResult>("/v1/google/connect", json({ return_to: "/" }))
    .then(startOAuth).catch(error => {
      say(error.message);
      setMoveTo(error instanceof ApiError && error.status === 409 ? loopbackChat(ctx.sessionId) : null);
    });
  return <>
    {google && (
      <Row label={`Google Calendar: ${google.connected ? "Đã kết nối" : google.configured ? "Sẵn sàng kết nối" : "Chưa thiết lập"}`}>
        {google.connected
          ? <button type="button" className="chat-action" aria-label="Ngắt kết nối Google Calendar"
                    onClick={() => disconnect("/v1/google/disconnect", "Ngắt Google Calendar? Lịch đã gửi vẫn còn trên Google.", "Đã ngắt Google Calendar.")}>Ngắt kết nối</button>
          : google.configured
            ? <button type="button" className="chat-action" aria-label="Kết nối Google Calendar" onClick={connectGoogle}>Kết nối</button>
            : <a className="chat-action" href="/connections/google">Thiết lập Google</a>}
        {moveTo && <a className="chat-action" href={moveTo}>Mở cuộc trò chuyện này tại 127.0.0.1</a>}
      </Row>
    )}
    {telegram && (
      <Row label={`Telegram: ${telegram.connected ? "Đã kết nối" : "Chưa kết nối"}`}>
        {telegram.connected
          ? <button type="button" className="chat-action" aria-label="Ngắt kết nối Telegram"
                    onClick={() => disconnect("/v1/telegram/disconnect", "Ngắt Telegram?", "Đã ngắt Telegram.")}>Ngắt kết nối</button>
          : <button type="button" className="chat-action" aria-label="Kết nối Telegram" onClick={() => ctx.openTelegram(true)}>Kết nối</button>}
      </Row>
    )}
  </>;
}

// Memoised (web goal 10): re-renders only when its props change.
export const ManagerCard = memo(function ManagerCard({ action, ctx }: CardProps<"builtin_manager">) {
  const [status, setStatus] = useState("");
  const say = useCallback((text: string) => setStatus(text), []);
  return (
    <section className="chat-request-card chat-manager-card">
      <strong>Skill · {TITLES[action.manager]}</strong>
      <div className="chat-manager-content">
        {action.manager === "projects" ? <Projects say={say} />
          : action.manager === "skills" ? <Skills say={say} /> : <Connections say={say} ctx={ctx} />}
      </div>
      <a className="chat-request-link" href={PAGES[action.manager]}>Mở trang quản lý đầy đủ →</a>
      <p className={busyClass("chat-request-status", status)} role="status">{status}</p>
    </section>
  );
});
