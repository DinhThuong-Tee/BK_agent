// «Xem» of one tool of mcp_servers: what its tool.yaml says (GET /v1/mcp/server), read only: description, where it
// runs, the skills that use it, its parameters and result as lists, and each whole JSON schema folded below.
import { ToolDialog } from "./ToolDialog";
import type { JsonSchema, Outside, ServerTool } from "./types";

const OUTSIDE: Record<Outside, string> = {
  shared: "Gọi được khi công tắc của server con bật; tool chỉ dùng dữ liệu chung của Trường",
  arguments: "Gọi được khi công tắc của server con bật, với dữ liệu của người dùng của họ gửi kèm; không đọc dữ liệu của bạn",
  sign_in: "Gọi được khi công tắc của server con bật; mỗi lần gọi mở một cửa sổ mới để người dùng của họ tự đăng nhập, không dùng phiên đăng nhập hay điểm đã lưu của bạn",
  none: "Không thấy và không gọi được, vì tool dùng dữ liệu hay tài khoản của bạn",
};

/** "string (a|b)", "array<object>", "string | null": the type of one field as the list shows it. */
function typeLabel(schema: JsonSchema): string {
  const types = [schema.type ?? "any"].flat();
  const kind = types.map(type => type === "array" && schema.items ? `array<${typeLabel(schema.items)}>` : type).join(" | ");
  return schema.enum?.length ? `${kind} (${schema.enum.join("|")})` : kind;
}

function SchemaSection({ title, empty, schema, showRequired = false }: {
  title: string; empty: string; schema: JsonSchema; showRequired?: boolean;
}) {
  const fields = Object.entries(schema.properties ?? {});
  return (
    <section>
      <h3>{title}</h3>
      {fields.length ? (
        <ul className="mcp-fields">
          {fields.map(([name, field]) => (
            <li key={name}>
              <div className="mcp-field-head"><strong><code>{name}</code></strong><code>{typeLabel(field)}</code>
                {showRequired && schema.required?.includes(name) && <span className="mcp-badge write">bắt buộc</span>}
                {field.default !== undefined && <span className="mcp-badge">{`mặc định ${JSON.stringify(field.default)}`}</span>}</div>
              {field.description && <p>{field.description}</p>}
            </li>
          ))}
        </ul>
      ) : <p className="mcp-muted">{empty}</p>}
      <details className="mcp-raw">
        <summary>Schema JSON</summary>
        <pre className="skill-code">{JSON.stringify(schema, null, 2)}</pre>
      </details>
    </section>
  );
}

export function ToolDetails({ tool, onClose }: { tool: ServerTool; onClose: () => void }) {
  return (
    <ToolDialog title={tool.title} onClose={onClose}>
      <p className="mcp-tool-description">{tool.description || "Tool không ghi mô tả."}</p>
      <dl className="mcp-facts">
        <dt>Tên tool</dt><dd><code>{tool.full_name}</code></dd>
        <dt>Server con</dt><dd><code>{tool.server}</code></dd>
        <dt>Quyền</dt><dd>{tool.read_only ? "Chỉ đọc" : "Lập bản nháp, chờ bạn duyệt mới thực hiện"}</dd>
        <dt>Agent ngoài</dt><dd>{OUTSIDE[tool.outside]}</dd>
        <dt>Nơi chạy</dt><dd>{tool.runs === "app" ? "Qua app BK-Agent (app phải đang chạy)" : "Ngay trong server MCP"}</dd>
        {tool.skills.length > 0 && <><dt>Skill dùng tool</dt><dd>{tool.skills.join(", ")}</dd></>}
        {tool.timeout_s != null && <><dt>Chờ tối đa</dt><dd>{tool.timeout_s} giây</dd></>}
        {tool.version && <><dt>Phiên bản</dt><dd>{tool.version}</dd></>}
      </dl>
      <SchemaSection title="Tham số" empty="Tool không có tham số." schema={tool.input_schema} showRequired />
      {tool.outside === "arguments" && tool.outside_schema && (
        <SchemaSection title="Tham số khi agent ngoài gọi" empty="Tool không có tham số." schema={tool.outside_schema} showRequired />)}
      <SchemaSection title="Kết quả trả về" empty="Tool không khai các trường kết quả." schema={tool.output_schema} />
    </ToolDialog>
  );
}
