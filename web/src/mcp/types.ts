// Shapes of the MCP page's API (app/core/mcp/routes.py).
export type ScalarType = "string" | "integer" | "number" | "boolean";
// item_schema: the JSON schema of each element when the elements are objects (written by scripts/sync_mcp_tools.py).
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
                       // builtin: comes with the app (server.yaml «builtin: true»); the server refuses to delete it or
                       // to add or delete one of its tools
                       builtin?: boolean;
                       // a server outside the app (HTTP): its URL and the tools its tools/list gave; every call
                       // the app's agent makes asks «Cho phép một lần» in the chat. refresh_error: the last read failed.
                       remote_url?: string | null; remote_tools?: RemoteTool[]; refresh_error?: string | null };
export type RemoteTool = { name: string; description: string; input_schema: Record<string, unknown>; read_only_hint: boolean };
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
                           group: string; runs: "local" | "app"; drafts: boolean; read_only: boolean; served: boolean | null };
export type SwitchGroup = { name: string; title: string; description: string; external: boolean };
export type CentralServer = { name: string; url: string; always: string; tools: ServerTool[]; groups: SwitchGroup[];
                              status: { running: boolean; ready: boolean; version: string | null; served: number;
                                        rejected: { tool: string; reasons: string[] }[]; app_upstream: unknown } };
