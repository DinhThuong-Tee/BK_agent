// The form of one MCP tool: name, description (what tells an agent when to call it), the app endpoint it wraps and
// its input params. Saved as mcp_servers/<server>/tools/<tool>.yaml by PUT /v1/mcp/servers/<server>/tools/<tool>;
// the server checks the endpoint again (only this app's routes, never mail, chat or MCP itself). Shown inside
// ToolDialog, whose head carries the title.
import { useMemo, useState } from "react";
import { api } from "../api/client";
import { NAME, PARAM_TYPES, SCALAR_TYPES, type Endpoint, type Param, type ParamType, type ScalarType, type Tool } from "./types";

const encode = encodeURIComponent;
const blank = (): Param => ({ name: "", type: "string", required: false, description: "" });

export function ToolEditor({ server, tool, endpoints, onSaved, onCancel }: {
  server: string; tool: Tool | null; endpoints: Endpoint[]; onSaved: (message: string) => void; onCancel: () => void;
}) {
  const [name, setName] = useState(tool?.name ?? "");
  const [description, setDescription] = useState(tool?.description ?? "");
  const [endpoint, setEndpoint] = useState(tool ? `${tool.method} ${tool.path}` : "");
  const [params, setParams] = useState<Param[]>(tool?.params.map(param => ({ ...param })) ?? []);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const chosen = useMemo(() => endpoints.find(item => `${item.method} ${item.path}` === endpoint), [endpoints, endpoint]);

  const choose = (value: string) => {
    setEndpoint(value);
    const target = endpoints.find(item => `${item.method} ${item.path}` === value);
    if (!target) return;
    // A path param of the endpoint must be a required param of the tool: add the missing ones.
    setParams(current => {
      const next = current.map(param => target.path_params.includes(param.name) ? { ...param, required: true } : param);
      for (const missing of target.path_params.filter(item => !next.some(param => param.name === item))) {
        next.push({ name: missing, type: "string", required: true, description: "" });
      }
      return next;
    });
  };
  const change = (index: number, patch: Partial<Param>) =>
    setParams(current => current.map((param, at) => at === index ? { ...param, ...patch } : param));

  const save = async () => {
    if (!NAME.test(name)) { setError("Tên tool: chữ thường không dấu, số và dấu _ đơn, bắt đầu bằng chữ (ví dụ get_gpa)."); return; }
    if (!description.trim()) { setError("Hãy viết mô tả: agent dựa vào đó để biết khi nào gọi tool."); return; }
    if (!chosen) { setError("Chọn endpoint của app mà tool bọc."); return; }
    setBusy(true);
    setError("");
    try {
      await api(`/v1/mcp/servers/${encode(server)}/tools/${encode(name)}`, { method: "PUT", body: JSON.stringify({
        description, method: chosen.method, endpoint: chosen.path,
        params: params.filter(param => param.name.trim()).map(param => ({ ...param, name: param.name.trim() })) }) });
      onSaved(`Đã lưu tool mcp__${server}__${name}.`);
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="mcp-editor" aria-label={tool ? `Sửa tool ${tool.name}` : "Thêm tool"}
          onSubmit={event => { event.preventDefault(); void save(); }}>
      <label>Tên tool
        <input value={name} disabled={!!tool} placeholder="get_gpa" onChange={event => setName(event.target.value)} />
        <small>Agent thấy tên <code>mcp__{server}__{name || "…"}</code></small>
      </label>
      <label>Mô tả (để agent biết khi nào cần gọi)
        <textarea rows={3} value={description} placeholder="Lấy bảng điểm sinh viên"
                  onChange={event => setDescription(event.target.value)} />
      </label>
      <label>Endpoint (API của app mà tool bọc)
        <select value={endpoint} onChange={event => choose(event.target.value)}>
          <option value="">Chọn endpoint…</option>
          {endpoints.map(item => (
            <option key={`${item.method} ${item.path}`} value={`${item.method} ${item.path}`}>
              {item.method} {item.path}{item.read_only ? "" : " · ghi, cần duyệt"}{item.summary ? ` — ${item.summary}` : ""}
            </option>
          ))}
        </select>
        {chosen && <small>http://127.0.0.1:8000{chosen.path} · {chosen.read_only
          ? "chỉ đọc: agent gọi được ngay"
          : "tool ghi: mỗi lần gọi chờ bạn bấm «Cho phép một lần» ở trang này"}</small>}
      </label>
      <fieldset className="mcp-params">
        <legend>Schema đầu vào</legend>
        {params.length === 0 && <p className="mcp-muted">Chưa có tham số.</p>}
        {params.map((param, index) => (
          <div className="mcp-param" key={index}>
            <input aria-label={`Tên tham số ${index + 1}`} placeholder="mssv" value={param.name}
                   onChange={event => change(index, { name: event.target.value })} />
            <select aria-label={`Kiểu tham số ${index + 1}`} value={param.type}
                    onChange={event => change(index, { type: event.target.value as ParamType })}>
              {PARAM_TYPES.map(type => <option key={type} value={type}>{type}</option>)}
            </select>
            {param.type === "array" ?
              <select aria-label={`Kiểu phần tử ${index + 1}`} value={param.items ?? "string"}
                      onChange={event => change(index, { items: event.target.value as ScalarType, item_schema: undefined })}>
                {SCALAR_TYPES.map(type => <option key={type} value={type}>mảng {type}</option>)}
                {param.items === "object" && <option value="object">mảng object</option>}
              </select> : <span aria-hidden="true" />}
            <label className="mcp-check"><input type="checkbox" checked={param.required}
                   onChange={event => change(index, { required: event.target.checked })} />bắt buộc</label>
            <input aria-label={`Mô tả tham số ${index + 1}`} placeholder={param.enum?.length ? `chỉ nhận: ${param.enum.join(", ")}` : "Mã số sinh viên"} value={param.description}
                   onChange={event => change(index, { description: event.target.value })} />
            <button type="button" className="mbtn ghost icon" aria-label={`Xóa tham số ${index + 1}`}
                    onClick={() => setParams(current => current.filter((_, at) => at !== index))}>×</button>
          </div>
        ))}
        <button type="button" className="mbtn" onClick={() => setParams(current => [...current, blank()])}>＋ Thêm tham số</button>
      </fieldset>
      {error && <p className="connection-message" role="alert">{error}</p>}
      <div className="mcp-actions">
        <button type="button" className="mbtn ghost" onClick={onCancel}>Hủy</button>
        <button type="submit" className="mbtn primary" disabled={busy}>{busy ? <span className="shimmer">Đang lưu…</span> : "Lưu tool"}</button>
      </div>
    </form>
  );
}
