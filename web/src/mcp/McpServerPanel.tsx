// The MCP server mcp_servers on the MCP page: whether it runs, then its topic sub-servers (owner,
// 2026-12-18; mcp_servers/servers.yaml), each with its own address /mcp/<server>, its «Cho agent ngoài gọi» switch, the
// command that connects Claude Code to it, and its tools (mcp__<server>__<tool>). The app's own agent always calls
// every sub-server; a switch only lets other agents in, and only to the tools that do not use the student's data (each
// tool says which: OUTSIDE). Not reachable or not running: what to do (Thử lại, the command that starts it;
// layout/EmptyState.tsx; the command only from the repo). «Xem» of a tool opens its details (ToolDetails.tsx).
import { useCallback, useEffect, useState } from "react";
import { useAbout } from "../api/about";
import { api } from "../api/client";
import { EmptyState } from "../layout/EmptyState";
import { ToolDetails } from "./ToolDetails";
import type { CentralServer, Outside, ServerTool, SubServer } from "./types";

/** How to start the server by hand (CLAUDE.md «Lệnh»); the desktop app starts it itself. */
export const START_COMMAND = ".\\.venv\\Scripts\\python.exe -X utf8 -m mcp_servers.server";

const encode = encodeURIComponent;

/** The Claude Code command that adds one sub-server (its tools are then mcp__<server>__<tool>, as SKILL.md names them). */
export const connectCommand = (server: SubServer) => `claude mcp add --transport http ${server.name} ${server.url}`;

/** What an agent outside the app gets of a tool, as its row says it; the title explains. */
const OUTSIDE: Record<Outside, { label: string; title: string }> = {
  shared: { label: "agent ngoài dùng được", title: "Chỉ dùng dữ liệu chung của Trường" },
  arguments: { label: "agent ngoài tự gửi dữ liệu", title: "Tính trên dữ liệu agent ngoài gửi kèm, không đọc dữ liệu của bạn" },
  sign_in: { label: "agent ngoài tự đăng nhập", title: "Mở cửa sổ mới để người dùng của agent ngoài đăng nhập tài khoản của họ, không dùng phiên đăng nhập của bạn" },
  none: { label: "chỉ BK-Agent", title: "Dùng dữ liệu hay tài khoản của bạn: agent ngoài không thấy và không gọi được" },
};

function ToolRow({ tool, onView }: { tool: ServerTool; onView: (tool: ServerTool) => void }) {
  return (
    <li className="mcp-tool">
      <div className="mcp-tool-main">
        <p className="mcp-tool-name" title={tool.title}><code>{tool.full_name}</code>
          <span className={tool.read_only ? "mcp-badge" : "mcp-badge write"}>{tool.read_only ? "chỉ đọc" : "nháp · cần duyệt"}</span>
          <span className="mcp-badge" title={OUTSIDE[tool.outside].title}>{OUTSIDE[tool.outside].label}</span>
          {tool.always && <span className="mcp-badge" title="Agent ngoài gọi được cả khi công tắc của server con tắt">luôn gọi được</span>}
          {tool.served === false && <span className="mcp-badge write" title="Xem lý do ở dòng «Tool bị loại»">không được phục vụ</span>}</p>
      </div>
      <div className="mcp-actions">
        <button type="button" className="mbtn" aria-label={`Xem chi tiết ${tool.full_name}`} onClick={() => onView(tool)}>Xem</button>
      </div>
    </li>
  );
}

function SubServerCard({ server, tools, onView, onSwitch, onCopy }: {
  server: SubServer; tools: ServerTool[]; onView: (tool: ServerTool) => void; onSwitch: (server: SubServer, on: boolean) => void; onCopy: (text: string) => void;
}) {
  const open = tools.filter(tool => tool.outside !== "none").length;
  return (
    <section className="mcp-group" aria-label={`Server con ${server.name}`}>
      <div className="mcp-server-head">
        <div>
          <h3>{server.title} <code>{server.name}</code></h3>
          {server.description && <p className="mcp-muted">{server.description}</p>}
          <p className="mcp-muted"><code>{server.url}</code></p>
          <p className="mcp-muted">{open
            ? `Bật công tắc thì agent ngoài gọi được ${open}/${tools.length} tool, không tool nào đọc dữ liệu của bạn.`
            : "Chỉ BK-Agent gọi được: mọi tool ở đây dùng dữ liệu của bạn nên không mở cho agent ngoài."}</p>
        </div>
        <div className="mcp-actions">
          {(open > 0 || server.external) && <label className="mcp-switch" title="Agent của BK-Agent luôn gọi được mọi tool; công tắc này chỉ cho agent khác, trên dữ liệu của họ">
            <input type="checkbox" checked={server.external} onChange={event => onSwitch(server, event.target.checked)} />
            Cho agent ngoài gọi</label>}
          {open > 0 && <button type="button" className="mbtn ghost" onClick={() => onCopy(connectCommand(server))}
                  title={`Lệnh thêm server con ${server.name} vào Claude Code`}>Sao chép lệnh</button>}
        </div>
      </div>
      <details className="mcp-tools-wrap">
        <summary>{tools.length} tool</summary>
        <ul className="mcp-tools">{tools.map(tool => <ToolRow key={tool.name} tool={tool} onView={onView} />)}</ul>
      </details>
    </section>
  );
}

export function McpServerPanel({ onMessage }: { onMessage: (text: string) => void }) {
  const [state, setState] = useState<CentralServer | null>(null);
  const [failed, setFailed] = useState("");
  const [viewing, setViewing] = useState<ServerTool | null>(null);
  const packaged = useAbout()?.packaged ?? true;

  const load = useCallback(async () => {
    try {
      setState(await api<CentralServer>("/v1/mcp/server"));
      setFailed("");
    } catch (error) {
      setFailed((error as Error).message);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const switchServer = async (server: SubServer, external: boolean) => {
    try {
      await api(`/v1/mcp/server/switches/${encode(server.name)}`, { method: "PUT", body: JSON.stringify({ external }) });
      onMessage(external ? `Agent ngoài đã gọi được server con ${server.name}.`
        : `Agent ngoài không còn gọi được server con ${server.name}.`);
      await load();
    } catch (error) {
      onMessage((error as Error).message);
    }
  };
  const copy = (text: string) => { void navigator.clipboard?.writeText(text); onMessage("Đã sao chép."); };

  if (failed) return (
    <EmptyState tone="error" title="Không đọc được server mcp_servers" actions={[{ label: "Thử lại", onClick: () => void load(), primary: true }]}>
      <p>{failed}</p>
    </EmptyState>
  );
  if (!state) return <p className="empty-state shimmer">Đang tải server mcp_servers…</p>;
  const { status } = state;
  return (
    <article className="mcp-server" aria-label={`MCP server ${state.name}`}>
      <header className="mcp-server-head">
        <div>
          <h2>Server MCP tập trung <code>{state.name}</code></h2>
          <p role="status">{status.running
            ? `Đang chạy · ${state.servers.length} server con · ${status.served}/${state.tools.length} tool được phục vụ${status.version ? ` · phiên bản ${status.version}` : ""}`
            : "Chưa chạy: app BK-Agent mở server này cùng cửa sổ desktop."}</p>
          {!status.running && (packaged ? (
            <EmptyState actions={[{ label: "Thử lại", onClick: () => void load() }]}>
              <p>Bấm chuột phải vào biểu tượng BK-Agent ở khay hệ thống, chọn «Thoát hẳn», rồi mở lại app.</p>
            </EmptyState>
          ) : (
            <EmptyState command={START_COMMAND} actions={[{ label: "Thử lại", onClick: () => void load() }]}>
              <p>Đang chạy chỉ server web (không có cửa sổ desktop)? Mở server MCP bằng lệnh dưới đây trong thư mục BK-Agent, rồi bấm «Thử lại».</p>
            </EmptyState>
          ))}
          {status.rejected.map(item => <p key={item.tool} className="connection-message">
            Tool bị loại: <code>{item.tool}</code>: {item.reasons.join("; ")}</p>)}
        </div>
        <div className="mcp-actions">
          <button type="button" className="mbtn ghost" onClick={() => void load()} title="Đọc lại trạng thái của server">Làm mới</button>
          <button type="button" className="mbtn ghost" onClick={() => copy(state.servers.map(connectCommand).join("\n"))}
                  title="Lệnh thêm mọi server con vào Claude Code, mỗi dòng một server con">Sao chép lệnh kết nối</button>
        </div>
      </header>
      {state.servers.map(server => <SubServerCard key={server.name} server={server} onView={setViewing} onSwitch={switchServer} onCopy={copy}
        tools={state.tools.filter(tool => tool.server === server.name)} />)}
      {viewing && <ToolDetails tool={viewing} onClose={() => setViewing(null)} />}
    </article>
  );
}
