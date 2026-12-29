// MCP page (/mcp): what an MCP server and an MCP tool are, the calls of write tools waiting for approval, the MCP
// server mcp_servers (McpServerPanel), and the servers the student made in user_mcp/ with their tools (add, edit,
// delete). Each server is served at /mcp/<server>; a skill's
// SKILL.md only names a tool (mcp__<server>__<tool>), its definition lives in user_mcp/ or mcp_servers/tools/, never in skills/.
import { useCallback, useEffect, useState } from "react";
import { api, json } from "../api/client";
import { Markdown } from "../chat/Markdown";
import { SettingsTabs } from "../layout/SettingsTabs";
import { Shell } from "../layout/Shell";
import { Skeleton } from "../layout/EmptyState";
import { Icons } from "../layout/icons";
import { ToolDialog } from "./ToolDialog";
import { ToolEditor } from "./ToolEditor";
import { McpServerPanel } from "./McpServerPanel";
import { NAME, type Endpoint, type PendingCall, type RemoteTool, type Server, type Tool } from "./types";
import { askConfirm } from "../layout/popup";
import { busyClass } from "../layout/shimmer";

const encode = encodeURIComponent;
const POLL_MS = 2000;

function Explainer() {
  return (
    <details className="mcp-explainer">
      <summary>MCP là gì?</summary>
      <ul>
        <li><b>MCP tool</b> là một lớp bọc (wrapper) quanh một API, để agent rất dễ giao tiếp: có tên, mô tả để agent
          biết khi nào cần gọi, và schema đầu vào.</li>
        <li>MCP tool <b>dùng lại được</b>: nhiều agent (BK-Agent, Claude Code…) cùng gọi vào một tool.</li>
        <li><b>MCP server</b> là một server chứa các MCP tool; mỗi server ở đây chạy tại
          <code> http://127.0.0.1:8000/mcp/&lt;server&gt;</code>. Một server có nhiều tool.</li>
        <li>Mỗi tool cần: <b>mô tả</b> (agent biết khi nào gọi), <b>schema đầu vào</b> (các tham số), và
          <b> endpoint</b> (API của app mà tool bọc).</li>
      </ul>
      <p className="mcp-example">Ví dụ: server <code>sinhvien_infor</code> có các tool <code>get_schedule</code>,
        <code> get_gpa</code>, <code>subject_registration</code>. Tool <code>mcp__sinhvien_infor__get_gpa</code>:
        mô tả «Lấy bảng điểm sinh viên», đầu vào <code>mssv</code>, <code>ky</code>, endpoint
        <code> http://localhost:8000/student/get_gpa</code>.</p>
      <p className="mcp-muted">Tool nằm trong thư mục <code>user_mcp/</code>, tách khỏi skill. Thư mục skill chỉ chứa
        script; <code>SKILL.md</code> chỉ ghi «khi sinh viên cần xem điểm thì gọi tool
        <code> mcp__sinhvien_infor__get_gpa</code>» thay vì chạy <code>scripts/get_gpa.py</code>. Tool bạn tạo ở đây chỉ
        bọc được API của chính app; tool ghi (không phải GET) chờ bạn bấm «Cho phép một lần» mỗi lần được gọi.</p>
      <p className="mcp-muted">Bạn cũng thêm được <b>MCP server bên ngoài</b> bằng URL (chỉ HTTP, không đăng nhập). Agent
        của BK-Agent thấy tool của nó, nhưng mỗi lần gọi đều dừng ở thẻ «Cho phép một lần» trong chat, vì tham số sẽ
        được gửi ra khỏi máy.</p>
      <p className="mcp-muted">Tool của chính BK-Agent nằm ở server <code>mcp_servers</code> (cổng 8001). Agent của
        BK-Agent luôn gọi được mọi server. Agent khác (Claude Code…) chỉ gọi được server hay nhóm tool đã bật «Cho agent
        ngoài gọi»; nhóm có dữ liệu cá nhân (lịch, điểm, hồ sơ, trí nhớ) mặc định tắt.</p>
    </details>
  );
}

type Step = "approve" | "decline" | "continue" | "stop";

function Approvals({ calls, busy, onStep }: { calls: PendingCall[]; busy: string | null;
                                              onStep: (call: PendingCall, step: Step) => void }) {
  if (!calls.length) return null;
  return (
    <section className="mcp-approvals" aria-label="Lời gọi đang chờ duyệt">
      <h2 className="skill-section-title">Đang chờ bạn duyệt</h2>
      {calls.map(call => {
        const running = call.status === "running" || busy === call.id;
        return (
          <article key={call.id} className={call.danger ? "mcp-approval danger" : "mcp-approval"}>
            {call.drafts
              ? <p><b>{call.full_name}</b> lập bản nháp; chưa có gì được lưu hay gửi.</p>
              : <p><b>{call.full_name}</b> muốn gọi <code>{call.method} {call.path}</code></p>}
            {call.drafts && call.preview
              ? <div className="mcp-preview"><Markdown text={call.preview} /></div>
              : <pre className="skill-code">{JSON.stringify(call.arguments, null, 2)}</pre>}
            {running
              ? <p className="mcp-muted shimmer" role="status">Đang thực hiện…</p>
              : call.status === "continue"
              ? <>
                <div className="mcp-preview mcp-next"><Markdown text={call.outcome?.text ?? ""} /></div>
                <p className="mcp-muted">Làm xong việc trên (trong cửa sổ Chrome của app) rồi bấm «Tiếp tục», thay cho nhắn
                  «tiếp tục» trong chat.</p>
                <div className="mcp-actions">
                  <button type="button" className="mbtn ghost" onClick={() => onStep(call, "stop")}>Dừng</button>
                  <button type="button" className="mbtn primary" onClick={() => onStep(call, "continue")}>Tiếp tục</button>
                </div>
              </>
              : <>
                <p className="mcp-muted">Hết hạn lúc {new Date(call.expires * 1000).toLocaleTimeString("vi-VN")}; không duyệt thì {call.drafts ? "không thực hiện" : "không gửi"} gì.</p>
                <div className="mcp-actions">
                  <button type="button" className="mbtn ghost" onClick={() => onStep(call, "decline")}>Từ chối</button>
                  <button type="button" className={call.danger ? "mbtn danger" : "mbtn primary"} onClick={() => onStep(call, "approve")}>Cho phép một lần</button>
                </div>
              </>}
          </article>
        );
      })}
    </section>
  );
}

function ServerForm({ server, onSaved, onCancel }: { server: Server | null; onSaved: (message: string) => void; onCancel: () => void }) {
  const [name, setName] = useState(server?.name ?? "");
  const [title, setTitle] = useState(server?.title ?? "");
  const [description, setDescription] = useState(server?.description ?? "");
  const [external, setExternal] = useState(server?.external ?? false);
  const [outside, setOutside] = useState(!!server?.remote_url);
  const [url, setUrl] = useState(server?.remote_url ?? "");
  const [error, setError] = useState("");
  const save = async () => {
    if (!server && !NAME.test(name)) { setError("Tên server: chữ thường không dấu, số và dấu _ đơn (ví dụ sinhvien_infor)."); return; }
    try {
      if (server) {
        await api(`/v1/mcp/servers/${encode(server.name)}`, { method: "PUT", body: JSON.stringify({ title, description, external }) });
        onSaved(`Đã lưu server ${server.name}.`);
      } else if (outside) {
        const made = await api<Server>("/v1/mcp/servers", json({ name, title, description, url }));
        onSaved(made.refresh_error
          ? `Đã thêm server ${name}, nhưng chưa đọc được tool: ${made.refresh_error} Bấm «Làm mới» sau.`
          : `Đã thêm server ${name}: ${made.remote_tools?.length ?? 0} tool.`);
      } else {
        await api("/v1/mcp/servers", json({ name, title, description, external }));
        onSaved(`Đã tạo server ${name} (user_mcp/${name}/).`);
      }
    } catch (failure) {
      setError((failure as Error).message);
    }
  };
  return (
    <form className="mcp-editor" aria-label={server ? `Sửa server ${server.name}` : "Thêm MCP server"}
          onSubmit={event => { event.preventDefault(); void save(); }}>
      <h3>{server ? `Sửa server ${server.name}` : "Thêm MCP server"}</h3>
      {!server && <fieldset className="mcp-kind">
        <label className="mcp-check"><input type="radio" name="mcp-kind" checked={!outside} onChange={() => setOutside(false)} />
          Bọc API của app</label>
        <label className="mcp-check"><input type="radio" name="mcp-kind" checked={outside} onChange={() => setOutside(true)} />
          MCP server bên ngoài (URL)</label>
      </fieldset>}
      <label>Tên server<input value={name} disabled={!!server} placeholder="sinhvien_infor" onChange={event => setName(event.target.value)} /></label>
      {server && <p className="mcp-muted">Địa chỉ: <code>{server.remote_url ?? server.url}</code>
        {!server.remote_url && <> · thư mục <code>{server.folder}</code></>}</p>}
      {outside && !server && <label>URL (Streamable HTTP)<input value={url} placeholder="https://example.com/mcp"
        onChange={event => setUrl(event.target.value)} /></label>}
      <label>Tên hiển thị<input value={title} placeholder="Thông tin sinh viên" onChange={event => setTitle(event.target.value)} /></label>
      <label>Mô tả<textarea rows={2} value={description} onChange={event => setDescription(event.target.value)} /></label>
      {!outside && <label className="mcp-check"><input type="checkbox" checked={external} onChange={event => setExternal(event.target.checked)} />
        Cho agent ngoài gọi <small>(Claude Code… ; để tắt nếu tool đọc dữ liệu cá nhân)</small></label>}
      {error && <p className="connection-message" role="alert">{error}</p>}
      <div className="mcp-actions">
        <button type="button" className="mbtn ghost" onClick={onCancel}>Hủy</button>
        <button type="submit" className="mbtn primary">Lưu server</button>
      </div>
    </form>
  );
}

type Editing = { kind: "server"; server: Server | null } | { kind: "tool"; server: string; tool: Tool | null } | null;

export function McpPage() {
  const [servers, setServers] = useState<Server[] | null>(null);
  const [endpoints, setEndpoints] = useState<Endpoint[]>([]);
  const [calls, setCalls] = useState<PendingCall[]>([]);
  const [editing, setEditing] = useState<Editing>(null);
  const [viewing, setViewing] = useState<{ server: string; tool: RemoteTool } | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [list, routes] = await Promise.all([
      api<{ servers: Server[] }>("/v1/mcp/servers"), api<{ endpoints: Endpoint[] }>("/v1/mcp/endpoints")]);
    setServers(list.servers);
    setEndpoints(routes.endpoints);
  }, []);
  const poll = useCallback(async () => {
    try { setCalls((await api<{ calls: PendingCall[] }>("/v1/mcp/calls")).calls); } catch { /* the next poll retries */ }
  }, []);

  useEffect(() => { load().catch(error => { setServers([]); setMessage(error.message); }); }, [load]);
  useEffect(() => {
    void poll();
    const timer = window.setInterval(() => void poll(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [poll]);

  const saved = async (text: string) => {
    setEditing(null);
    setMessage(text);
    await load().catch(error => setMessage(error.message));
  };
  const remove = async (path: string, question: string, done: string) => {
    if (!await askConfirm(question, { title: "Xóa?", confirmLabel: "Xóa", danger: true })) return;
    try {
      await api(path, { method: "DELETE" });
      await saved(done);
    } catch (error) {
      setMessage((error as Error).message);
    }
  };
  const step = async (call: PendingCall, which: Step) => {
    setBusy(which === "decline" ? null : call.id);
    try {
      const answer = await api<PendingCall>(`/v1/mcp/calls/${encode(call.id)}/${which}`, json({}));
      setMessage(which === "decline" ? `Đã từ chối ${call.full_name}; không có gì được ${call.drafts ? "thực hiện" : "gửi"}.`
        : answer.status === "continue" ? "" : answer.outcome ? answer.outcome.text : `Đã cho phép ${call.full_name} một lần.`);
    } catch (error) {
      setMessage((error as Error).message);
    }
    setBusy(null);
    await poll();
  };
  const switchExternal = async (server: Server, external: boolean) => {
    try {
      await api(`/v1/mcp/servers/${encode(server.name)}`, { method: "PUT",
        body: JSON.stringify({ title: server.title, description: server.description, external }) });
      await saved(external ? `Agent ngoài đã gọi được server ${server.name}.` : `Agent ngoài không còn gọi được server ${server.name}.`);
    } catch (error) {
      setMessage((error as Error).message);
    }
  };
  const refresh = async (server: Server) => {
    setBusy(server.name);
    try {
      const answer = await api<Server>(`/v1/mcp/servers/${encode(server.name)}/refresh`, json({}));
      await saved(answer.refresh_error ? `Chưa đọc lại được tool của ${server.name}: ${answer.refresh_error}`
        : `Đã đọc lại tool của ${server.name}: ${answer.remote_tools?.length ?? 0} tool.`);
    } catch (error) {
      setMessage((error as Error).message);
    }
    setBusy(null);
  };
  const copy = (text: string) => { void navigator.clipboard?.writeText(text); setMessage("Đã sao chép."); };

  return (
    <Shell active="/mcp" className="connections-shell">
      <section className="connections-panel">
        <div className="connections-content">
          <SettingsTabs active="/mcp" />
          <div className="connections-heading"><div>
            <h1>MCP</h1>
            <p>Quản lý MCP server và MCP tool.</p>
          </div></div>
          <Explainer />
          <Approvals calls={calls} busy={busy} onStep={step} />
          <McpServerPanel onMessage={setMessage} />
          <div className="connections-toolbar">
            <p className="mcp-muted">Server của bạn (thư mục <code>user_mcp/</code>) · {servers?.length ?? 0} server</p>
            <button type="button" className="skill-upload" onClick={() => setEditing({ kind: "server", server: null })}>{Icons.mcp}<span>Thêm MCP server</span></button>
          </div>
          {message && <p className={busyClass("connection-message", message)} role="status">{message}</p>}
          {editing?.kind === "server" && !editing.server &&
            <ServerForm server={null} onSaved={saved} onCancel={() => setEditing(null)} />}
          {servers === null ? <Skeleton text="Đang tải MCP server…" rows={2} />
            : !servers.length ? <p className="empty-state">Chưa có MCP server nào. Bấm «Thêm MCP server» để tạo.</p>
            : servers.map(server => (
              <article key={server.name} className="mcp-server" aria-label={`MCP server ${server.name}`}>
                <header className="mcp-server-head">
                  <div>
                    <h2>{server.title} <code>{server.name}</code></h2>
                    {server.description && <p>{server.description}</p>}
                    {server.remote_url && <p className="mcp-muted">Server ngoài app · mỗi lần agent gọi đều cần bạn bấm
                      «Cho phép một lần» trong chat.</p>}
                    {server.registry && <p className="mcp-muted">Agent tìm thấy trên MCP Registry (<code>{server.registry}</code>);
                      agent chỉ thấy {server.offer?.length ?? 0} tool hợp với việc bạn nhờ.</p>}
                    {server.skill && <p className="mcp-muted">Resource: <code>SKILL.md</code> và <code>references/</code> của
                      skill <code>{server.skill}</code> (agent ngoài đọc được cả khi công tắc tắt).</p>}
                    {!!server.prompts?.length && <p className="mcp-muted">Prompt: {server.prompts.map(prompt =>
                      <code key={prompt.name} title={prompt.description}>/{prompt.name}</code>)}</p>}
                  </div>
                  <div className="mcp-actions">
                    {server.remote_url
                      ? <button type="button" className="mbtn ghost" disabled={busy === server.name} onClick={() => void refresh(server)}
                                title="Đọc lại danh sách tool của server (tools/list)">Làm mới</button>
                      : <>
                        <label className="mcp-switch" title="Agent của BK-Agent luôn gọi được; công tắc này chỉ cho agent khác">
                          <input type="checkbox" checked={server.external} onChange={event => void switchExternal(server, event.target.checked)} />
                          Cho agent ngoài gọi</label>
                        <button type="button" className="mbtn ghost" onClick={() => copy(`claude mcp add --transport http ${server.name} ${server.url}`)}
                                title="Lệnh thêm server này vào Claude Code">Sao chép lệnh kết nối</button>
                      </>}
                    <button type="button" className="mbtn" onClick={() => setEditing({ kind: "server", server })}>Sửa</button>
                    <button type="button" className="mbtn danger" onClick={() => remove(`/v1/mcp/servers/${encode(server.name)}`,
                      `Xóa server ${server.name} và mọi tool của nó (thư mục ${server.folder})?`, `Đã xóa server ${server.name}.`)}>Xóa</button>
                  </div>
                </header>
                {editing?.kind === "server" && editing.server?.name === server.name &&
                  <ServerForm server={server} onSaved={saved} onCancel={() => setEditing(null)} />}
                {server.errors.map(error => <p key={error} className="connection-message">Tệp lỗi, tool không được phục vụ: {error}</p>)}
                <details className="mcp-tools-wrap">
                <summary>{server.remote_url ? server.remote_tools?.length ?? 0 : server.tools.length} tool</summary>
                {server.remote_url ? <ul className="mcp-tools">
                  {(server.remote_tools ?? []).map(tool => (
                    <li key={tool.name} className="mcp-tool">
                      <div className="mcp-tool-main">
                        <p className="mcp-tool-name"><code>{`mcp__${server.name}__${tool.name}`}</code>
                          <span className="mcp-badge write">{tool.blocked ? "bị chặn · agent không thấy"
                            : server.offer && !server.offer.includes(tool.name) ? "agent không dùng" : "ngoài app · cần duyệt"}</span>
                          {tool.read_only_hint && <span className="mcp-badge" title="Server tự khai; app không kiểm được">server ghi «chỉ đọc»</span>}</p>
                        {tool.blocked && <p className="mcp-muted">{tool.blocked}</p>}
                      </div>
                      <div className="mcp-actions">
                        <button type="button" className="mbtn" onClick={() => setViewing({ server: server.name, tool })}>Xem</button>
                      </div>
                    </li>
                  ))}
                  {!server.remote_tools?.length && <li className="mcp-muted">Chưa đọc được tool nào; bấm «Làm mới».</li>}
                </ul> : <>
                <ul className="mcp-tools">
                  {server.tools.map(tool => (
                    <li key={tool.name} className="mcp-tool">
                      <div className="mcp-tool-main">
                        <p className="mcp-tool-name"><code>{tool.full_name}</code>
                          <span className={tool.read_only ? "mcp-badge" : "mcp-badge write"}>{tool.read_only ? "chỉ đọc" : "ghi · cần duyệt"}</span></p>
                      </div>
                      <div className="mcp-actions">
                        <button type="button" className="mbtn" onClick={() => setEditing({ kind: "tool", server: server.name, tool })}>Sửa</button>
                        <button type="button" className="mbtn danger" onClick={() => remove(`/v1/mcp/servers/${encode(server.name)}/tools/${encode(tool.name)}`,
                          `Xóa tool ${tool.full_name}?`, `Đã xóa tool ${tool.full_name}.`)}>Xóa</button>
                      </div>
                    </li>
                  ))}
                  {!server.tools.length && <li className="mcp-muted">Server chưa có tool nào.</li>}
                </ul>
                <button type="button" className="mbtn" onClick={() => setEditing({ kind: "tool", server: server.name, tool: null })}>＋ Thêm tool</button>
                </>}
                </details>
              </article>
            ))}
          {editing?.kind === "tool" &&
            <ToolDialog title={editing.tool ? `Sửa tool ${editing.tool.full_name}` : `Thêm tool vào ${editing.server}`}
                        onClose={() => setEditing(null)}>
              <ToolEditor server={editing.server} tool={editing.tool} endpoints={endpoints} onSaved={saved} onCancel={() => setEditing(null)} />
            </ToolDialog>}
          {viewing &&
            <ToolDialog title={`mcp__${viewing.server}__${viewing.tool.name}`} onClose={() => setViewing(null)}>
              <p className="mcp-tool-description">{viewing.tool.description || "Server không ghi mô tả."}</p>
              <p className="mcp-muted">Schema đầu vào (server ngoài app tự khai):</p>
              <pre className="skill-code">{JSON.stringify(viewing.tool.input_schema, null, 2)}</pre>
            </ToolDialog>}
        </div>
      </section>
    </Shell>
  );
}
