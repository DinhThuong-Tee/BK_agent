// Shapes of the MCP page's API (app/core/mcp/routes.py).
export type ScalarType = "string" | "integer" | "number" | "boolean";
// item_schema: the JSON schema of each element when the elements are objects (written in the YAML by hand).
export type ParamType = ScalarType | "array";
// items: the element type of an array; enum: the only values allowed (written in the YAML, kept as they are here).
export type Param = { name: string; type: ParamType; required: boolean; description: string;
                      items?: ScalarType | "object"; item_schema?: Record<string, unknown>; enum?: (string | number)[] };
export type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
export type Tool = { name: string; full_name: string; description: string; method: Method; path: string;
                     params: Param[]; read_only: boolean; file?: string };
// external: «Cho agent ngoài gọi» (agents other than the app's own may list and call the tools over /mcp/<server>).
export type Server = { name: string; title: string; description: string; url: string; folder: string;
                       external: boolean; tools: Tool[]; errors: string[];
                       // skill: its SKILL.md and references/ are MCP resources; prompts: the fixed commands (M5)
                       skill?: string | null; prompts?: Prompt[];
                       // a server outside the app (HTTP): its URL and the tools its tools/list gave; every call
                       // the app's agent makes asks «Cho phép một lần» in the chat. refresh_error: the last read failed.
                       remote_url?: string | null; remote_tools?: RemoteTool[]; refresh_error?: string | null;
                       // a server the agent found itself: its name in the MCP Registry, and the only tools the agent sees
                       registry?: string | null; offer?: string[] | null };
// blocked: why the agent is not given this tool (words that give the model orders, a schema that cannot be checked).
export type RemoteTool = { name: string; description: string; input_schema: Record<string, unknown>; read_only_hint: boolean;
                           blocked?: string | null };
export type Prompt = { name: string; description: string; arguments: { name: string; description: string; required: boolean }[] };
export type Endpoint = { method: Method; path: string; summary: string; read_only: boolean; path_params: string[] };
// A drafting tool's call (drafts: true) carries the draft's preview (the chat card's text); approving it runs the
// draft, and the answer carries the receipt (outcome). status "running": approved, the draft is being carried out;
// "continue": it stopped for the student (QLĐT sign-in, reCAPTCHA) and waits for «Tiếp tục» or «Dừng».
export type PendingCall = { id: string; full_name: string; method: Method; path: string;
                            arguments: Record<string, unknown>; expires: number; preview?: string; drafts?: boolean;
                            danger?: boolean; status?: "pending" | "running" | "continue"; outcome?: { text: string; status: string } | null };

export const SCALAR_TYPES: ScalarType[] = ["string", "integer", "number", "boolean"];
export const PARAM_TYPES: ParamType[] = [...SCALAR_TYPES, "array"];

/** "weekdays: array<integer>", "scope: string (local|all)*": one param as the tool list shows it. */
export function paramLabel(param: Param): string {
  const kind = param.type === "array" ? `array<${param.items ?? "string"}>` : param.type;
  const values = param.enum?.length ? ` (${param.enum.join("|")})` : "";
  return `${param.name}: ${kind}${values}${param.required ? "*" : ""}`;
}
/** Lower-case words joined by single "_": the "__" of mcp__<server>__<tool> stays unambiguous (catalog.NAME). */
export const NAME = /^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$/;
// The MCP server mcp_servers (GET /v1/mcp/server, app/core/mcp/server_page.py): its tools from their tool.yaml and
// its state from its own /readyz. served: null when the server does not answer. group: the «Cho agent ngoài gọi»
// switch of the tool ("" = always callable, ping).
export type ServerTool = { name: string; full_name: string; title: string; description: string; skills: string[];
                           server: string; always: boolean; runs: "local" | "app"; drafts: boolean; read_only: boolean;
                           served: boolean | null; version: string; timeout_s: number | null;
                           input_schema: JsonSchema; output_schema: JsonSchema };
/** The part of a JSON schema that «Xem» reads; the whole schema is shown as JSON below it. */
export type JsonSchema = { type?: string | string[]; description?: string; enum?: unknown[]; default?: unknown;
                           items?: JsonSchema; properties?: Record<string, JsonSchema>; required?: string[];
                           [key: string]: unknown };
/** A topic sub-server of mcp_servers (mcp_servers/servers.yaml), served at its own url /mcp/<name>. */
export type SubServer = { name: string; title: string; description: string; external: boolean; url: string };
export type CentralServer = { name: string; url: string; tools: ServerTool[]; servers: SubServer[];
                              status: { running: boolean; ready: boolean; version: string | null; served: number;
                                        rejected: { tool: string; reasons: string[] }[]; app_upstream: unknown } };
