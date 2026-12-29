"""The MCP servers the student added and their tools: one folder per server in ``user_mcp/``, among the user's files
(app/core/paths.py ``HOME``; until 2026-12-29 they sat in ``mcp_servers/``, see old_places.py) and apart from the skills
(owner, 2026-12-09: a skill's folder holds its own code only; its SKILL.md names the MCP tool it calls,
``mcp__<server>__<tool>``).

    user_mcp/<server>/server.yaml        title, description
    user_mcp/<server>/tools/<tool>.yaml  description, method, endpoint, params

A tool wraps one endpoint of the app (``method`` + ``endpoint``, checked by ``endpoints``), with a description that
tells an agent when to call it and its input params.

A server outside the app (docs/mcp_servers.md, owner 2026-12-11: HTTP only, no sign-in) has ``url`` in its
server.yaml and no tools/ folder: its tools are what its own ``tools/list`` gave the last time the student added or
refreshed it (``remote_tools.yaml``, written by ``put_remote_tools``). The app's agent calls them only after the
student's «Cho phép một lần» in the chat, every time; they are never served again through /mcp/<server>. One the agent
found itself (agent/mcp_discovery.py) also has ``registry`` (its name in the MCP Registry) and ``offer`` (the tools the
agent sees; the others are only listed on the page). Names are lower-case words joined by single ``_`` so that the
double underscore of ``mcp__<server>__<tool>`` stays unambiguous. The MCP page writes these files; they may also be
written by hand (a file the catalog cannot read is listed under the server's ``errors`` and its tool is not served).

Every server here is one the student made (or wrote by hand). The app's own tools are the MCP server
``mcp_servers`` (its own process, ``mcp_servers/tools/``); the 13 servers that came with the app
(``builtin: true``) and the tab that served them were removed in đợt 2 (mcp_servers/DECISIONS.md D30). A hand-written
server.yaml may still name a ``skill`` (its SKILL.md and references/ are MCP resources) and hold ``prompts/``.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core import address
from app.core.files import put_in_place
from app.core.mcp import remote_check, server_link
from app.core.paths import HOME

MCP_ROOT = HOME / "user_mcp"
SERVER_FILE = "server.yaml"
TOOLS_DIR = "tools"
REMOTE_FILE = "remote_tools.yaml"  # a server outside the app: its tools as its tools/list gave them
PROMPTS_DIR = "prompts"  # MCP prompts (docs/mcp_plan.md M5): the /hoi command, as the MCP tools to call
SKILL_ID = re.compile(r"^[a-z][a-z0-9-]{0,63}$")  # ``skill`` in server.yaml: the skill whose SKILL.md is a resource
NAME = re.compile(r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$")
PARAM_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
MAX_NAME = 40
MAX_SERVERS = 50
MAX_TOOLS = 50
MAX_PARAMS = 20
REMOTE_TOOL = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
MAX_REMOTE_DESCRIPTION = 1_000
MAX_REMOTE_SCHEMA = 8_000  # characters of a tool's inputSchema as JSON; a bigger one is left out
ParamType = Literal["string", "integer", "number", "boolean", "array"]
Method = Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
ItemType = Literal["string", "integer", "number", "boolean", "object"]
JSON_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


class CatalogError(ValueError):
    """A definition or arguments the catalog refuses; the message is Vietnamese and shown as it is."""


class Param(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=MAX_NAME)
    type: ParamType = "string"
    required: bool = False
    description: str = Field("", max_length=500)
    items: ItemType | None = None  # the type of each element of an array (string when not given)
    # Elements that are objects (a calendar draft's events): their JSON schema as the tool's inputSchema shows it. The
    # catalog only checks that each is an object; the endpoint's own model checks the rest (422 → the agent reads why).
    item_schema: dict | None = None
    enum: list[str | int] | None = Field(None, max_length=50)  # the only values allowed, when given


class ServerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    title: str = Field("", max_length=120)
    description: str = Field("", max_length=1_000)
    external: bool = Field(False, description="Cho agent ngoài (Claude Code…) gọi qua /mcp/<server>; mặc định tắt")
    url: str | None = Field(None, max_length=500, description="MCP server bên ngoài app (Streamable HTTP); bỏ trống "
                                                              "= server bọc API của app")


class ServerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field("", max_length=120)
    description: str = Field("", max_length=1_000)
    external: bool | None = Field(None, description="None: giữ như cũ")


class ToolIn(BaseModel):
    """A tool as the page sends it, and as ``tools/<tool>.yaml`` holds it."""
    model_config = ConfigDict(extra="forbid")
    description: str = Field(min_length=1, max_length=2_000)
    method: Method
    endpoint: str = Field(min_length=1, max_length=300, description="Đường dẫn của app, như /retrieval, hoặc cả địa chỉ của nó trên máy này")
    params: list[Param] = Field(default_factory=list, max_length=MAX_PARAMS)


def check_name(name: str, what: str) -> str:
    if len(name) > MAX_NAME or not NAME.match(name):
        raise CatalogError(f"Tên {what} «{name}» không hợp lệ: chỉ chữ thường không dấu, số và dấu _ đơn, bắt đầu bằng chữ "
                           f"(ví dụ sinhvien_infor, get_gpa), tối đa {MAX_NAME} ký tự.")
    return name


def full_name(server: str, tool: str) -> str:
    """The name an agent such as Claude Code gives the tool, and the one a SKILL.md writes."""
    return f"mcp__{server}__{tool}"


def input_schema(params: list[dict]) -> dict:
    """The tool's ``inputSchema`` (JSON Schema) built from its params; unknown keys are refused."""
    properties = {}
    for param in params:
        entry: dict = {"type": param["type"]}
        if param["type"] == "array":
            entry["items"] = param.get("item_schema") or {"type": param.get("items") or "string"}
        if param.get("enum"):
            entry["enum"] = list(param["enum"])
        if param.get("description"):
            entry["description"] = param["description"]
        properties[param["name"]] = entry
    schema: dict = {"type": "object", "properties": properties, "additionalProperties": False}
    required = [param["name"] for param in params if param.get("required")]
    if required:
        schema["required"] = required
    return schema


def check_params(params: list[Param]) -> list[dict]:
    seen: set[str] = set()
    for param in params:
        if not PARAM_NAME.match(param.name):
            raise CatalogError(f"Tên tham số «{param.name}» không hợp lệ: chỉ chữ, số và _, không bắt đầu bằng số.")
        if param.name in seen:
            raise CatalogError(f"Tham số «{param.name}» bị khai báo hai lần.")
        seen.add(param.name)
    return [param.model_dump(exclude_none=True) for param in params]


def _of_type(value, kind: str) -> bool:
    return not (isinstance(value, bool) and kind != "boolean") and isinstance(value, JSON_TYPES[kind])


def check_arguments(params: list[dict], arguments: object) -> dict:
    """The arguments of a call, checked against the tool's params: an object, required ones present, no unknown key,
    each of its declared type (an integer is a number; a boolean is neither)."""
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise CatalogError("Đối số của tool phải là một object JSON.")
    declared = {param["name"]: param for param in params}
    unknown = sorted(set(arguments) - set(declared))
    if unknown:
        raise CatalogError("Tham số không có trong tool: " + ", ".join(unknown) + ".")
    missing = [name for name, param in declared.items() if param.get("required") and arguments.get(name) is None]
    if missing:
        raise CatalogError("Thiếu tham số bắt buộc: " + ", ".join(missing) + ".")
    for name, value in arguments.items():
        if value is None:
            continue
        param = declared[name]
        kind = param["type"]
        if kind == "array":
            element = param.get("items") or "string"
            if not isinstance(value, list) or not all(_of_type(item, element) for item in value):
                raise CatalogError(f"Tham số «{name}» phải là mảng {element}.")
        elif not _of_type(value, kind):
            raise CatalogError(f"Tham số «{name}» phải có kiểu {kind}.")
        values = value if kind == "array" else [value]
        if param.get("enum") and any(item not in param["enum"] for item in values):
            raise CatalogError(f"Tham số «{name}» chỉ nhận: " + ", ".join(map(str, param["enum"])) + ".")
    return {name: value for name, value in arguments.items() if value is not None}


def local_path(endpoint: str) -> str:
    """The path of an endpoint written as ``/x`` or as the app's whole address of it (``address.app_origins``); nothing
    else: a tool only ever calls this app (owner, 2026-12-09)."""
    text = endpoint.strip()
    if text.startswith("/") and not text.startswith("//"):
        path = text
    else:
        parts = urlsplit(text)
        if f"{parts.scheme}://{parts.netloc}" not in address.app_origins() or not parts.path.startswith("/"):
            raise CatalogError(f"Endpoint chỉ được là API của chính BK-Agent: {address.app_url()}/… "
                               f"(hoặc localhost:{address.app_port()}), hay đường dẫn bắt đầu bằng /.")
        if parts.query or parts.fragment:
            raise CatalogError("Endpoint không kèm ?query hay #; tham số khai báo ở phần đầu vào của tool.")
        path = parts.path
    if "?" in path or "#" in path:
        raise CatalogError("Endpoint không kèm ?query hay #; tham số khai báo ở phần đầu vào của tool.")
    return path.rstrip("/") or "/"


def remote_url(url: str) -> str:
    """The URL of a server outside the app: https (http only for a server on this computer), no user or password in it
    (no sign-in, owner 2026-12-11), no fragment, not the app itself (its own tools are its own servers) and not a machine
    of the local network (remote_check.address_refusal)."""
    text = url.strip()
    parts = urlsplit(text)
    try:
        port = parts.port
    except ValueError:
        raise CatalogError("Cổng trong URL của MCP server không hợp lệ.") from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise CatalogError(remote_check.NOT_HTTPS)
    if parts.username or parts.password:
        raise CatalogError("URL không được chứa tên đăng nhập hay mật khẩu; app chỉ nhận server không cần đăng nhập.")
    if parts.fragment:
        raise CatalogError("URL không kèm phần #.")
    refused = remote_check.address_refusal(parts.scheme, parts.hostname, port)
    if refused:
        raise CatalogError(refused)
    return text


def remote_tool(item: object) -> dict | None:
    """One tool of a ``tools/list`` answer as kept here, or None when it cannot be offered (a bad name, no schema).
    ``blocked``: why the agent never sees it (words that give the model orders, a schema arguments cannot be checked
    against; remote_check), worked out at every read, so a stricter rule also covers a server added before it."""
    if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not REMOTE_TOOL.match(item["name"]):
        return None
    schema = item.get("inputSchema") if isinstance(item.get("inputSchema"), dict) else {"type": "object"}
    if schema.get("type") != "object" or len(json.dumps(schema, ensure_ascii=False)) > MAX_REMOTE_SCHEMA:
        return None
    annotations = item.get("annotations") if isinstance(item.get("annotations"), dict) else {}
    description = remote_check.visible(str(item.get("description") or ""))[:MAX_REMOTE_DESCRIPTION].strip()
    return {"name": item["name"], "description": description, "input_schema": schema,
            "read_only_hint": annotations.get("readOnlyHint") is True,
            "blocked": remote_check.threat(description, schema) or remote_check.schema_refusal(schema)}


# --- files -----------------------------------------------------------------------------------------------------------

def _folder(server: str) -> Path:
    return MCP_ROOT / check_name(server, "server")


def _read_yaml(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise CatalogError(f"{path.name} phải là một bảng YAML.")
    return data


def _write_yaml(path: Path, data: dict) -> None:
    """Whole file or nothing: written beside it, then moved over it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        put_in_place(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _tool(server: str, name: str, data: dict) -> dict:
    tool = ToolIn.model_validate(data)
    path = local_path(tool.endpoint)
    params = check_params(tool.params)
    return {"name": name, "full_name": full_name(server, name), "description": tool.description.strip(),
            "method": tool.method, "path": path, "params": params, "input_schema": input_schema(params),
            "file": f"user_mcp/{server}/{TOOLS_DIR}/{name}.yaml"}


class PromptArgument(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=MAX_NAME, pattern=r"^[a-z][a-z0-9_]*$")
    description: str = Field("", max_length=300)
    required: bool = False


class PromptIn(BaseModel):
    """``prompts/<name>.yaml``: ``text`` with ``{argument}`` filled in by ``prompts/get``."""
    model_config = ConfigDict(extra="forbid")
    description: str = Field(min_length=1, max_length=500)
    arguments: list[PromptArgument] = Field(default_factory=list, max_length=10)
    text: str = Field(min_length=1, max_length=4_000)


def _prompt(name: str, data: dict) -> dict:
    prompt = PromptIn.model_validate(data)
    return {"name": name, "description": prompt.description.strip(),
            "arguments": [argument.model_dump() for argument in prompt.arguments], "text": prompt.text.strip()}


def fill_prompt(prompt: dict, arguments: object) -> str:
    """The prompt's text with its arguments; CatalogError for a missing required one or an unknown one."""
    arguments = arguments or {}
    if not isinstance(arguments, dict) or not all(isinstance(value, str) for value in arguments.values()):
        raise CatalogError("Đối số của prompt phải là object chuỗi.")
    declared = {argument["name"]: argument for argument in prompt["arguments"]}
    unknown = sorted(set(arguments) - set(declared))
    missing = [name for name, argument in declared.items() if argument["required"] and not arguments.get(name, "").strip()]
    if unknown or missing:
        raise CatalogError("Prompt không nhận: " + ", ".join(unknown) if unknown else "Thiếu đối số: " + ", ".join(missing))
    text = prompt["text"]
    for name in declared:
        text = text.replace("{" + name + "}", arguments.get(name, "").strip()[:500] or "(không nêu)")
    return text


def _server(folder: Path) -> dict:
    name = folder.name
    head = _read_yaml(folder / SERVER_FILE)
    tools, errors = [], []
    tools_dir = folder / TOOLS_DIR
    for path in sorted(tools_dir.glob("*.yaml")) if tools_dir.is_dir() else ():
        try:
            tools.append(_tool(name, check_name(path.stem, "tool"), _read_yaml(path)))
        except (CatalogError, ValidationError, yaml.YAMLError, UnicodeDecodeError) as failure:
            errors.append(f"{TOOLS_DIR}/{path.name}: {failure}".splitlines()[0])
    prompts = []
    prompts_dir = folder / PROMPTS_DIR
    for path in sorted(prompts_dir.glob("*.yaml")) if prompts_dir.is_dir() else ():
        try:
            prompts.append(_prompt(check_name(path.stem, "prompt"), _read_yaml(path)))
        except (CatalogError, ValidationError, yaml.YAMLError, UnicodeDecodeError) as failure:
            errors.append(f"{PROMPTS_DIR}/{path.name}: {failure}".splitlines()[0])
    skill = head.get("skill")
    url, remote = head.get("url") if isinstance(head.get("url"), str) else None, []
    registry = head.get("registry") if url and isinstance(head.get("registry"), str) else None
    offer = [str(tool) for tool in head["offer"]] if url and isinstance(head.get("offer"), list) else None
    if url:
        tools, prompts = [], []  # a server outside the app: nothing of the app is served through it
        try:
            url = remote_url(url)
            listed = _read_yaml(folder / REMOTE_FILE).get("tools") if (folder / REMOTE_FILE).is_file() else []
            remote = [tool for tool in map(remote_tool, listed or []) if tool][:MAX_TOOLS]
        except (CatalogError, yaml.YAMLError, UnicodeDecodeError) as failure:
            errors.append(str(failure).splitlines()[0])
            url, remote = None, []
    return {"name": name, "title": str(head.get("title") or name), "description": str(head.get("description") or ""),
            "external": head.get("external") is True and not url, "folder": f"user_mcp/{name}/", "tools": tools,
            "skill": skill if isinstance(skill, str) and SKILL_ID.match(skill) and not url else None,
            "prompts": prompts, "errors": errors, "remote_url": url, "remote_tools": remote,
            "registry": registry, "offer": offer}


def list_servers() -> list[dict]:
    """Every server folder with its tools, by name. A folder with an unreadable server.yaml or a bad name is left out."""
    if not MCP_ROOT.is_dir():
        return []
    servers = []
    for folder in sorted(MCP_ROOT.iterdir()):
        if not folder.is_dir() or not NAME.match(folder.name) or not (folder / SERVER_FILE).is_file():
            continue
        try:
            servers.append(_server(folder))
        except (CatalogError, yaml.YAMLError, UnicodeDecodeError):
            continue
    return servers


def get_server(name: str) -> dict | None:
    if not NAME.match(name) or len(name) > MAX_NAME:
        return None
    return next((server for server in list_servers() if server["name"] == name), None)


def get_tool(server: str, tool: str) -> dict | None:
    found = get_server(server)
    return next((item for item in found["tools"] if item["name"] == tool), None) if found else None


def free_name(name: str) -> bool:
    """No server has this name and no sub-server of mcp_servers owns it."""
    return not _folder(name).exists() and name not in server_link.server_names() | {server_link.SERVER}


def create_server(data: ServerIn, registry: str | None = None, offer: list[str] | None = None) -> dict:
    """``registry``, ``offer``: of an outside server the agent found (never from the page)."""
    folder = _folder(data.name)
    if folder.exists():
        raise CatalogError(f"Đã có MCP server «{data.name}».")
    # A sub-server of mcp_servers owns the agent names mcp__<server>__<tool> (owner, 2026-12-18).
    if data.name in server_link.server_names() | {server_link.SERVER}:
        raise CatalogError(f"«{data.name}» là tên một server con của mcp_servers; hãy chọn tên khác.")
    if len(list_servers()) >= MAX_SERVERS:
        raise CatalogError(f"Đã có {MAX_SERVERS} MCP server; hãy xóa bớt trước khi thêm.")
    head = {"title": data.title.strip() or data.name, "description": data.description.strip(), "external": data.external}
    if data.url:
        head = {**head, "external": False, "url": remote_url(data.url),
                **({"registry": registry} if registry else {}), **({"offer": offer} if offer is not None else {})}
    _write_yaml(folder / SERVER_FILE, head)
    if not data.url:
        (folder / TOOLS_DIR).mkdir(exist_ok=True)
    return get_server(data.name)  # type: ignore[return-value]


def update_server(name: str, data: ServerUpdate) -> dict:
    found = get_server(name)
    if found is None:
        raise KeyError(name)
    external = found["external"] if data.external is None else data.external
    head = {"title": data.title.strip() or name, "description": data.description.strip(), "external": external}
    if found["skill"]:
        head["skill"] = found["skill"]  # written by hand in server.yaml, never by the page
    if found["remote_url"]:
        head.update(external=False, url=found["remote_url"], **{key: found[key] for key in ("registry", "offer") if found[key] is not None})
    _write_yaml(_folder(name) / SERVER_FILE, head)
    return get_server(name)  # type: ignore[return-value]


def offer_tools(name: str, tools: list[str]) -> None:
    """Let the agent also see these tools of a server it found itself."""
    head = _read_yaml(_folder(name) / SERVER_FILE)
    if isinstance(head.get("offer"), list):
        _write_yaml(_folder(name) / SERVER_FILE, {**head, "offer": list(dict.fromkeys([*head["offer"], *tools]))})


def delete_server(name: str) -> None:
    found = get_server(name)
    if found is None:
        raise KeyError(name)
    shutil.rmtree(_folder(name))


def put_tool(server: str, tool: str, data: ToolIn, path: str) -> dict:
    """Write ``tools/<tool>.yaml`` (add, or replace the definition); ``path`` is the checked endpoint path."""
    check_name(tool, "tool")
    found = get_server(server)
    if found is None:
        raise KeyError(server)
    if found["remote_url"]:
        raise CatalogError("Server bên ngoài tự khai tool của nó; bấm «Làm mới» để đọc lại danh sách.")
    if tool not in {item["name"] for item in found["tools"]} and len(found["tools"]) >= MAX_TOOLS:
        raise CatalogError(f"Một server có tối đa {MAX_TOOLS} tool.")
    _write_yaml(_folder(server) / TOOLS_DIR / f"{tool}.yaml",
                {"description": data.description.strip(), "method": data.method, "endpoint": path,
                 "params": check_params(data.params)})
    return get_tool(server, tool)  # type: ignore[return-value]


def delete_tool(server: str, tool: str) -> None:
    if get_tool(server, tool) is None:
        raise KeyError(tool)
    (_folder(server) / TOOLS_DIR / f"{tool}.yaml").unlink()


def put_remote_tools(server: str, tools: list) -> dict:
    """Keep the tools a server outside the app listed (its ``tools/list``); the ones that cannot be offered are dropped."""
    found = get_server(server)
    if found is None:
        raise KeyError(server)
    if not found["remote_url"]:
        raise CatalogError("Chỉ server bên ngoài có danh sách tool đọc từ URL.")
    kept = [tool for tool in map(remote_tool, tools) if tool][:MAX_TOOLS]
    _write_yaml(_folder(server) / REMOTE_FILE, {"tools": [
        {"name": tool["name"], "description": tool["description"], "inputSchema": tool["input_schema"],
         "annotations": {"readOnlyHint": tool["read_only_hint"]}} for tool in kept]})
    return get_server(server)  # type: ignore[return-value]
