"""The MCP page's view of the MCP server ``mcp_servers`` (đợt 2, docs/mcp_server_plan.md): its tools, read from their
``tool.yaml`` files (``server_link.manifests``, the files the server loads), and its state, read from the server
itself at 127.0.0.1:8001 (``/readyz``: running or not, the tools it serves, those it left out and why).

The tools are grouped by their ``switch`` (DECISIONS.md D6): the student's «Cho agent ngoài gọi» switch that lets an
outside agent call them. ``PUT /v1/mcp/server/switches/<group>`` turns one on or off; the app's own agent loop is
never stopped by it (D22).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from app.core.http_guard import require_local_json, require_loopback_origin
from app.core.mcp import catalog, server_link

router = APIRouter(tags=["mcp"])
ALWAYS = "Luôn gọi được"  # a tool without a switch (ping): no student data


class SwitchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    external: bool


def _groups(names: set[str]) -> list[dict]:
    """The switch groups the tools name, with the title, description and state the page shows."""
    groups = []
    for name in sorted(names):
        server = catalog.get_server(name)
        groups.append({"name": name, "title": (server or {}).get("title") or name,
                       "description": (server or {}).get("description") or "",
                       "external": bool(server and server["external"] and not server["remote_url"])})
    return groups


def _tool(name: str, manifest: dict, served: set[str] | None) -> dict:
    drafts = manifest.get("approval") == "draft"
    return {"name": name, "full_name": f"mcp__{server_link.SERVER}__{name}", "title": manifest.get("title") or name,
            "description": " ".join(str(manifest.get("description") or "").split()),
            "skills": list(manifest.get("skills") or ()), "group": manifest.get("switch") or "",
            "runs": manifest.get("runs") or "local", "drafts": drafts, "read_only": not drafts,
            "served": None if served is None else name in served}


@router.get("/v1/mcp/server", dependencies=[Depends(require_loopback_origin)])
def server_state() -> dict:
    manifests = server_link.manifests()
    ready = server_link.readiness()
    served = set(ready.get("tools") or ()) if ready else None
    tools = [_tool(name, manifest, served) for name, manifest in sorted(manifests.items())]
    status = {"running": ready is not None, "ready": bool(ready and ready.get("ready")),
              "version": (ready or {}).get("version"), "served": len(served or ()),
              "rejected": list((ready or {}).get("rejected") or ()),
              "app_upstream": (ready or {}).get("app_upstream")}
    return {"name": server_link.SERVER, "url": f"{server_link.URL}/mcp", "status": status, "tools": tools,
            "groups": _groups({tool["group"] for tool in tools if tool["group"]}), "always": ALWAYS}


@router.put("/v1/mcp/server/switches/{group}", dependencies=[Depends(require_local_json)])
def put_switch(group: str, data: SwitchIn) -> dict:
    """«Cho agent ngoài gọi» for one group of the server's tools."""
    if group not in {manifest.get("switch") for manifest in server_link.manifests().values()}:
        raise HTTPException(404, "Không có nhóm công tắc này.")
    server = catalog.get_server(group)
    if server is None:
        raise HTTPException(404, "Không có nhóm công tắc này.")
    catalog.update_server(group, catalog.ServerUpdate(title=server["title"], description=server["description"],
                                                      external=data.external))
    return next(item for item in _groups({group}))
