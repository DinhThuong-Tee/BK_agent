"""The tools of the server: one folder per tool under the folder of its topic sub-server, ``tools/<server>/<tool>/``
(docs/mcp_server_plan.md, «Manifest», S11–S14). The sub-servers are those of ``servers.yaml``; a folder of ``tools/``
that is not one of them has its tools refused, and so has a ``tool.yaml`` straight under ``tools/<server>/``.

At start every tool folder (folders starting with ``_`` or ``.``, such as ``_template``, are skipped) is read and checked:

- ``tool.yaml`` parses and has the required fields, no unknown field (a typo is an error, not ignored);
- ``name`` is the folder's name, snake_case, at most 40 characters, no ``__`` (``mcp__<server>__<tool>`` must split);
- ``inputSchema`` / ``outputSchema`` are valid JSON Schema 2020-12; ``inputSchema`` is an object with
  ``additionalProperties: false``;
- no two tools share a name or an endpoint path, even in two sub-servers;
- the handler imports and is callable;
- every variable of ``env_required`` is set;
- ``data`` and ``outside`` agree (below).

Whose data a tool works on is its ``data`` label (owner, 2026-12-25; DECISIONS.md D32), and decides what an agent
outside the app gets (``Tool.face``):

- ``shared``: the university's and public data only. Outside agents call it too, with the ``outside`` block's
  description, schema and handler when it has one (a tool that also reads the student's data for the app);
- ``caller``: the app's agent has it read what the student saved here; an outside agent sends its own user's data in
  the arguments, or (``outside.sign_in``) has its user sign in to the portal in a window of their own (D33). The
  ``outside`` block (its own schema and handler, which reads nothing saved here) is required;
- ``owner``: the student's data or accounts. No outside agent sees or calls it, whatever the switches say. A tool
  without a label counts as ``owner``: forgetting it closes the tool, never opens it.

Strict mode (CI, ``MCP_STRICT=true``) raises ``RegistryError`` on the first bad tool's list of reasons; runtime mode
leaves the tool out, logs why and keeps the others (``Registry.rejected``, shown by /readyz and the ``ping`` tool).
"""
from __future__ import annotations

import importlib
import importlib.util
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Literal, Mapping

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import SchemaError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from mcp_servers.core import logging as mcp_logging
from mcp_servers.core import switches
from mcp_servers.core.config import Config

MANIFEST = "tool.yaml"
NAME = re.compile(r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$")
MAX_NAME = 40
SKILL_ID = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")
log = mcp_logging.get("registry")


class Endpoint(BaseModel):
    """The tool's HTTP route on this server (not part of MCP; never in tools/list)."""
    model_config = ConfigDict(extra="forbid")
    method: Literal["POST"] = "POST"
    path: str = Field(pattern=r"^/tools/[a-z][a-z0-9_]*$")


class Annotations(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = None
    readOnlyHint: bool | None = None
    destructiveHint: bool | None = None
    idempotentHint: bool | None = None
    openWorldHint: bool | None = None


class AgentPrompt(BaseModel):
    """What the app's agent loop shows its model for this tool (app/core/agent/mcp_tools.py; đợt 2, DECISIONS.md D28):
    the description, input schema and order the old built-in servers of the MCP tab gave it, moved here so the loop's
    prompt stays byte for byte what the paid eval measured. Never in tools/list: outside agents read ``description``."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    order: int = Field(ge=0)
    description: str = Field(min_length=1)
    input_schema: dict = Field(alias="inputSchema")


class OutsideFace(BaseModel):
    """What an agent outside the app gets instead of the tool the app's own agent calls (module docstring)."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    description: str = Field(min_length=20)
    input_schema: dict | None = Field(None, alias="inputSchema")  # None: the tool's own (``shared`` only)
    handler: str = Field("handler:run_outside", pattern=r"^[a-z_][a-z0-9_]*:[a-z_][a-z0-9_]*$")
    sign_in: bool = False  # the outside agent's user signs in, in a window the app opens for this one call


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    name: str
    description: str = Field(min_length=20)
    input_schema: dict = Field(alias="inputSchema")
    endpoint: Endpoint
    handler: str = Field("handler:run", pattern=r"^[a-z_][a-z0-9_]*:[a-z_][a-z0-9_]*$")
    title: str | None = None
    version: str = Field("1.0.0", pattern=r"^\d+\.\d+\.\d+$")
    output_schema: dict | None = Field(None, alias="outputSchema")
    annotations: Annotations = Field(default_factory=Annotations)
    skills: list[str] = Field(default_factory=list)
    timeout_s: float | None = Field(None, gt=0)
    max_concurrency: int = Field(4, ge=1, le=64)
    max_input_bytes: int | None = Field(None, gt=0)  # this tool's arguments; default config.max_input_bytes
    # Outside agents may call it while its sub-server's «Cho agent ngoài gọi» is off: only ``ping``, no student data.
    always_callable: bool = False
    async_job: bool = False
    supports_dry_run: bool = False
    env_required: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    deprecated: bool = False
    upstream: str | None = None  # where the work really happens, for the reader: "app:POST /v1/tools/…" or a URL
    # Project fields: ``local`` runs the handler's code in this process, ``app`` forwards to the app on 8000;
    # ``draft`` is a write tool that ends at the student's «Cho phép một lần» in the app.
    runs: Literal["local", "app"] = "local"
    approval: Literal["none", "draft"] = "none"
    agent_prompt: AgentPrompt | None = None
    data: Literal["shared", "caller", "owner"] = "owner"  # whose data it works on (module docstring)
    outside: OutsideFace | None = None


@dataclass(frozen=True)
class Face:
    """The tool as one kind of caller gets it: what it reads about it, what it may send, what runs."""
    description: str
    input_schema: dict
    input_validator: Draft202012Validator
    run: Callable[[dict, Any], dict]


@dataclass(frozen=True)
class Tool:
    manifest: Manifest
    folder: Path
    inside: Face          # for the app's own agent (a call with the app's key)
    outside: Face | None  # for every other caller; None: the student's data, never given out
    output_validator: Draft202012Validator | None
    timeout_s: float
    max_input_bytes: int | None = None  # None: config.max_input_bytes

    def face(self, trusted: bool) -> Face | None:
        return self.inside if trusted else self.outside

    @property
    def name(self) -> str:
        return self.manifest.name

    @property
    def server(self) -> str:
        """The topic sub-server: the folder the tool's folder sits in."""
        return self.folder.parent.name


@dataclass
class Registry:
    tools: dict[str, Tool] = field(default_factory=dict)
    rejected: dict[str, list[str]] = field(default_factory=dict)  # folder name -> reasons

    def get(self, name: str) -> Tool | None:
        return self.tools.get(name)

    def names(self, trusted: bool = True) -> list[str]:
        """The tools served; ``trusted=False``: only those an agent outside the app may call."""
        return sorted(name for name, tool in self.tools.items() if trusted or tool.outside is not None)

    def servers(self, trusted: bool = True) -> dict[str, list[str]]:
        """{sub-server: its tools' names}, for the sub-servers that serve a tool (to that caller)."""
        found: dict[str, list[str]] = {}
        for name in self.names(trusted):
            found.setdefault(self.tools[name].server, []).append(name)
        return dict(sorted(found.items()))

    def of(self, server: str | None, trusted: bool = True) -> list[Tool]:
        """The tools of one sub-server (every tool for None), by name, as ``names`` picks them."""
        return [self.tools[name] for name in self.names(trusted) if server is None or self.tools[name].server == server]


class RegistryError(RuntimeError):
    def __init__(self, rejected: dict[str, list[str]]):
        self.rejected = rejected
        lines = [f"{name}: {'; '.join(reasons)}" for name, reasons in sorted(rejected.items())]
        super().__init__("MCP tools rejected:\n" + "\n".join(lines))


def _schema_problems(schema: dict, what: str) -> list[str]:
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as failure:
        return [f"{what} không phải JSON Schema 2020-12 hợp lệ: {failure.message}"]
    if schema.get("type") != "object":
        return [f"{what} phải có type: object ở gốc"]
    return []


def _data_problems(manifest: Manifest) -> list[str]:
    """The ``data`` label against the rest of the manifest: what would open the student's data, or not work."""
    problems, outside = [], manifest.outside
    if outside is not None and outside.input_schema is not None:
        problems += _schema_problems(outside.input_schema, "outside.inputSchema")
        if outside.input_schema.get("additionalProperties") is not False:
            problems.append("outside.inputSchema phải có additionalProperties: false")
    if manifest.data == "owner":
        if outside is not None:
            problems.append("tool data: owner (dữ liệu của người dùng) không có khối outside")
        if manifest.always_callable:
            problems.append("tool data: owner không thể có always_callable")
        return problems
    if manifest.approval == "draft":
        problems.append("tool approval: draft ghi vào dữ liệu của người dùng nên phải là data: owner")
    if manifest.data == "caller" and (outside is None or outside.input_schema is None):
        problems.append("tool data: caller cần khối outside (inputSchema và handler nhận dữ liệu người gọi gửi kèm)")
    if manifest.data == "caller" and outside is not None and outside.handler == manifest.handler:
        problems.append("outside.handler phải khác handler: handler của app đọc dữ liệu đã lưu trên máy")
    return problems


def _manifest_problems(manifest: Manifest, folder: str, env: Mapping[str, str]) -> list[str]:
    problems = []
    if manifest.name != folder:
        problems.append(f"name «{manifest.name}» khác tên thư mục «{folder}»")
    if not NAME.match(manifest.name) or len(manifest.name) > MAX_NAME:
        problems.append("name phải là snake_case, bắt đầu bằng chữ, tối đa 40 ký tự, không có «__»")
    problems += _schema_problems(manifest.input_schema, "inputSchema")
    if manifest.input_schema.get("additionalProperties") is not False:
        problems.append("inputSchema phải có additionalProperties: false")
    if manifest.agent_prompt is not None:
        problems += _schema_problems(manifest.agent_prompt.input_schema, "agent_prompt.inputSchema")
    if manifest.output_schema is not None:
        problems += _schema_problems(manifest.output_schema, "outputSchema")
    if manifest.supports_dry_run:
        dry_run = manifest.input_schema.get("properties", {}).get("dry_run", {})
        if dry_run.get("type") != "boolean":
            problems.append("supports_dry_run cần thuộc tính dry_run kiểu boolean trong inputSchema")
    if manifest.approval == "draft" and manifest.annotations.readOnlyHint:
        problems.append("tool approval: draft không thể có readOnlyHint: true")
    problems += _data_problems(manifest)
    problems += [f"skills: «{skill}» không phải id skill" for skill in manifest.skills if not SKILL_ID.match(skill)]
    for name in manifest.env_required:
        if not ENV_NAME.match(name):
            problems.append(f"env_required: «{name}» không phải tên biến môi trường")
        elif not env.get(name):
            problems.append(f"thiếu biến môi trường {name}")
    return problems


def _import_handler(config: Config, folder: Path, target: str) -> Callable:
    module_name, attribute = target.split(":")
    if config.tools_package:
        module = importlib.import_module(f"{config.tools_package}.{folder.parent.name}.{folder.name}.{module_name}")
    else:
        spec = importlib.util.spec_from_file_location(f"_mcp_tool_{folder.parent.name}_{folder.name}_{module_name}",
                                                      folder / f"{module_name}.py")
        if spec is None or spec.loader is None:
            raise ImportError(f"không tìm thấy {module_name}.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    run = getattr(module, attribute, None)
    if not callable(run):
        raise TypeError(f"{target} không phải hàm gọi được")
    return run


def _face(config: Config, folder: Path, description: str, schema: dict, handler: str) -> Face:
    try:
        run = _import_handler(config, folder, handler)
    except Exception as failure:  # any import failure of one tool must not stop the others
        log.exception("handler of %s does not import", folder.name)
        raise ValueError([f"handler {handler} không nạp được: {type(failure).__name__}: {failure}"]) from None
    return Face(description, schema, Draft202012Validator(schema, format_checker=FormatChecker()), run)


def _load_one(config: Config, folder: Path, env: Mapping[str, str]) -> Tool:
    """The tool of one folder; raises ValueError with every reason it cannot be served."""
    path = folder / MANIFEST
    if not path.is_file():
        raise ValueError([f"thiếu {MANIFEST}"])
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        manifest = Manifest.model_validate(data if isinstance(data, dict) else {})
    except (yaml.YAMLError, UnicodeDecodeError) as failure:
        raise ValueError([f"{MANIFEST} không đọc được: {str(failure).splitlines()[0]}"]) from None
    except ValidationError as failure:
        raise ValueError([f"{'.'.join(map(str, error['loc'])) or MANIFEST}: {error['msg']}"
                          for error in failure.errors()]) from None
    problems = _manifest_problems(manifest, folder.name, env)
    if problems:
        raise ValueError(problems)
    inside = _face(config, folder, manifest.description, manifest.input_schema, manifest.handler)
    outside = manifest.outside and _face(config, folder, manifest.outside.description,
                                         manifest.outside.input_schema or manifest.input_schema, manifest.outside.handler)
    if manifest.data == "shared":
        outside = outside or inside
    cap = config.max_draft_timeout_s if manifest.approval == "draft" else config.max_timeout_s
    timeout = min(manifest.timeout_s or config.default_timeout_s, cap)
    output = Draft202012Validator(manifest.output_schema) if manifest.output_schema else None
    size = min(manifest.max_input_bytes, config.max_tool_input_bytes) if manifest.max_input_bytes else None
    return Tool(manifest, folder, inside, outside, output, timeout, size)


def _visible(folder: Path) -> bool:
    return folder.is_dir() and not folder.name.startswith(("_", ".")) and folder.name != "__pycache__"


def tool_folders(config: Config) -> list[Path]:
    """Every ``tools/<server>/<tool>/`` folder, by sub-server then tool."""
    if not config.tools_dir.is_dir():
        return []
    return sorted(folder for server in config.tools_dir.iterdir() if _visible(server)
                  for folder in server.iterdir() if _visible(folder))


def load(config: Config, env: Mapping[str, str] | None = None) -> Registry:
    env = os.environ if env is None else env
    registry = Registry()
    known = switches.servers(config.servers_file)
    paths: dict[str, str] = {}
    for server in sorted(folder for folder in config.tools_dir.iterdir() if _visible(folder)) \
            if config.tools_dir.is_dir() else ():
        if (server / MANIFEST).is_file():
            registry.rejected[server.name] = [f"{MANIFEST} phải nằm trong thư mục tool của một server con "
                                              f"(tools/<server con>/{server.name}/)"]
    for folder in tool_folders(config):
        server = folder.parent.name
        if server not in known:
            registry.rejected[folder.name] = [f"thư mục «{server}» không phải server con trong {config.servers_file.name}"]
            continue
        if not NAME.match(server) or "__" in server:
            registry.rejected[folder.name] = [f"tên server con «{server}» phải là snake_case"]
            continue
        try:
            tool = _load_one(config, folder, env)
        except ValueError as failure:
            registry.rejected[folder.name] = list(failure.args[0])
            continue
        if tool.name in registry.tools:
            registry.rejected[folder.name] = [f"tên trùng với tool ở server con «{registry.tools[tool.name].server}»"]
            continue
        path = tool.manifest.endpoint.path
        if path in paths:
            registry.rejected[folder.name] = [f"endpoint {path} trùng với tool «{paths[path]}»"]
            continue
        paths[path] = tool.name
        registry.tools[tool.name] = tool
    for name, reasons in registry.rejected.items():
        log.error("tool %s left out: %s", name, "; ".join(reasons))
    if config.strict and registry.rejected:
        raise RegistryError(registry.rejected)
    return registry
