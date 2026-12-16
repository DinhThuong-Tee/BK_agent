"""The tools of the server: one folder per tool under ``tools/`` (docs/mcp_server_plan.md, «Manifest»).

At start every folder (except ``_template`` and others starting with ``_`` or ``.``) is read and checked:

- ``tool.yaml`` parses and has the required fields, no unknown field (a typo is an error, not ignored);
- ``name`` is the folder's name, snake_case, at most 40 characters, no ``__`` (``mcp__<server>__<tool>`` must split);
- ``inputSchema`` / ``outputSchema`` are valid JSON Schema 2020-12; ``inputSchema`` is an object with
  ``additionalProperties: false``;
- no two tools share a name or an endpoint path;
- the handler imports and is callable;
- every variable of ``env_required`` is set.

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
    # The group whose «Cho agent ngoài gọi» switch must be on for a call (core/switches.py, switches.yaml).
    switch: str | None = Field(None, pattern=r"^[a-z][a-z0-9_]{0,39}$")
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


@dataclass(frozen=True)
class Tool:
    manifest: Manifest
    folder: Path
    run: Callable[[dict, Any], dict]
    input_validator: Draft202012Validator
    output_validator: Draft202012Validator | None
    timeout_s: float
    max_input_bytes: int | None = None  # None: config.max_input_bytes

    @property
    def name(self) -> str:
        return self.manifest.name


@dataclass
class Registry:
    tools: dict[str, Tool] = field(default_factory=dict)
    rejected: dict[str, list[str]] = field(default_factory=dict)  # folder name -> reasons

    def get(self, name: str) -> Tool | None:
        return self.tools.get(name)

    def names(self) -> list[str]:
        return sorted(self.tools)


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
        module = importlib.import_module(f"{config.tools_package}.{folder.name}.{module_name}")
    else:
        spec = importlib.util.spec_from_file_location(f"_mcp_tool_{folder.name}_{module_name}",
                                                      folder / f"{module_name}.py")
        if spec is None or spec.loader is None:
            raise ImportError(f"không tìm thấy {module_name}.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    run = getattr(module, attribute, None)
    if not callable(run):
        raise TypeError(f"{target} không phải hàm gọi được")
    return run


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
    if manifest.switch and manifest.switch not in switches.groups(config.switch_file):
        problems.append(f"switch: không có nhóm «{manifest.switch}» trong {config.switch_file.name}")
    if problems:
        raise ValueError(problems)
    try:
        run = _import_handler(config, folder, manifest.handler)
    except Exception as failure:  # any import failure of one tool must not stop the others
        log.exception("handler of %s does not import", folder.name)
        raise ValueError([f"handler {manifest.handler} không nạp được: {type(failure).__name__}: {failure}"]) from None
    cap = config.max_draft_timeout_s if manifest.approval == "draft" else config.max_timeout_s
    timeout = min(manifest.timeout_s or config.default_timeout_s, cap)
    output = Draft202012Validator(manifest.output_schema) if manifest.output_schema else None
    size = min(manifest.max_input_bytes, config.max_tool_input_bytes) if manifest.max_input_bytes else None
    return Tool(manifest, folder, run, Draft202012Validator(manifest.input_schema, format_checker=FormatChecker()),
                output, timeout, size)


def tool_folders(config: Config) -> list[Path]:
    if not config.tools_dir.is_dir():
        return []
    return sorted(folder for folder in config.tools_dir.iterdir()
                  if folder.is_dir() and not folder.name.startswith(("_", ".")))


def load(config: Config, env: Mapping[str, str] | None = None) -> Registry:
    env = os.environ if env is None else env
    registry = Registry()
    paths: dict[str, str] = {}
    for folder in tool_folders(config):
        try:
            tool = _load_one(config, folder, env)
        except ValueError as failure:
            registry.rejected[folder.name] = list(failure.args[0])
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
