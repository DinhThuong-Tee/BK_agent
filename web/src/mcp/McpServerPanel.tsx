// The MCP server mcp_servers on the MCP page (đợt 2): whether it runs at 127.0.0.1:8001, its tools grouped by their
// «Cho agent ngoài gọi» switch, and the command that connects Claude Code to it. The app's own agent always calls it;
// a switch only lets other agents in.
import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { CentralServer, ServerTool, SwitchGroup } from "./types";

const encode = encodeURIComponent;

function ToolRow({ tool }: { tool: ServerTool }) {
  return (
    <li className="mcp-tool">
      <div className="mcp-tool-main">
        <p className="mcp-tool-name" title={tool.title}><code>{tool.full_name}</code>
          <span className={tool.read_only ? "mcp-badge" : "mcp-badge write"}>{tool.read_only ? "chỉ đọc" : "nháp · cần duyệt"}</span>
          {tool.served === false && <span className="mcp-badge write" title="Xem lý do ở dòng «Tool bị loại»">không được phục vụ</span>}</p>
      </div>
    </li>
  );
}

function Group({ group, tools, onSwitch }: { group: SwitchGroup | null; tools: ServerTool[];
                                             onSwitch: (group: SwitchGroup, on: boolean) => void }) {
  return (
    <section className="mcp-group" aria-label={`Nhóm ${group?.name ?? "luôn gọi được"}`}>
      <div className="mcp-server-head">
        <div>
          <h3>{group ? <>{group.title} <code>{group.name}</code></> : "Luôn gọi được"}</h3>
          {group?.description && <p className="mcp-muted">{group.description}</p>}
        </div>
        {group && <div className="mcp-actions">
          <label className="mcp-switch" title="Agent của BK-Agent luôn gọi được; công tắc này chỉ cho agent khác">
            <input type="checkbox" checked={group.external} onChange={event => onSwitch(group, event.target.checked)} />
            Cho agent ngoài gọi</label>
        </div>}
      </div>
      <ul className="mcp-tools">{tools.map(tool => <ToolRow key={tool.name} tool={tool} />)}</ul>
    </section>
  );
}

export function McpServerPanel({ onMessage }: { onMessage: (text: string) => void }) {
  const [server, setServer] = useState<CentralServer | null>(null);
  const [failed, setFailed] = useState("");

  const load = useCallback(async () => {
    try {
      setServer(await api<CentralServer>("/v1/mcp/server"));
      setFailed("");
    } catch (error) {
      setFailed((error as Error).message);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const switchGroup = async (group: SwitchGroup, external: boolean) => {
    try {
      await api(`/v1/mcp/server/switches/${encode(group.name)}`, { method: "PUT", body: JSON.stringify({ external }) });
      onMessage(external ? `Agent ngoài đã gọi được nhóm ${group.name}.` : `Agent ngoài không còn gọi được nhóm ${group.name}.`);
      await load();
    } catch (error) {
      onMessage((error as Error).message);
    }
  };
  const copy = (text: string) => { void navigator.clipboard?.writeText(text); onMessage("Đã sao chép."); };

  if (failed) return <p className="connection-message" role="alert">Không đọc được server mcp_servers: {failed}</p>;
  if (!server) return <p className="empty-state shimmer">Đang tải server mcp_servers…</p>;
  const { status } = server;
  const loose = server.tools.filter(tool => !tool.group);
  return (
    <article className="mcp-server" aria-label={`MCP server ${server.name}`}>
      <header className="mcp-server-head">
        <div>
          <h2>Server MCP tập trung <code>{server.name}</code></h2>
          <p role="status">{status.running
            ? `Đang chạy · ${status.served}/${server.tools.length} tool được phục vụ${status.version ? ` · phiên bản ${status.version}` : ""}`
            : "Chưa chạy: app BK-Agent mở server này cùng cửa sổ desktop (cổng 8001)."}</p>
          {status.rejected.map(item => <p key={item.tool} className="connection-message">
            Tool bị loại: <code>{item.tool}</code>: {item.reasons.join("; ")}</p>)}
        </div>
        <div className="mcp-actions">
          <button type="button" className="mbtn ghost" onClick={() => void load()} title="Đọc lại trạng thái của server">Làm mới</button>
          <button type="button" className="mbtn ghost" onClick={() => copy(`claude mcp add --transport http ${server.name} ${server.url}`)}
                  title="Lệnh thêm server này vào Claude Code">Sao chép lệnh kết nối</button>
        </div>
      </header>
      <details className="mcp-tools-wrap">
        <summary>{server.tools.length} tool</summary>
        {loose.length > 0 && <Group group={null} tools={loose} onSwitch={switchGroup} />}
        {server.groups.map(group => <Group key={group.name} group={group} onSwitch={switchGroup}
          tools={server.tools.filter(tool => tool.group === group.name)} />)}
      </details>
    </article>
  );
}
