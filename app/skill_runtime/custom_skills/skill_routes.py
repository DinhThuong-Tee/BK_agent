"""HTTP endpoints for local skill packages."""
from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict

from app.skill_runtime.custom_skills import model_check, screening, skill_import, skills as skill_state
from app.skill_runtime.custom_skills.skill_package import content_hash
from app.core.files import put_in_place
from app.core.http_guard import require_local_json, require_loopback_origin

# Look up mutable state through app.skill_runtime.custom_skills.skills so existing DB/root patches reach these routes.
router = APIRouter(prefix="/v1/skills", tags=["skills"])

class SkillEnabled(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


@router.get("")
def list_skills(request: Request):
    require_loopback_origin(request)
    with skill_state.connection() as conn:
        skill_state.sync_folders(conn)
        rows = conn.execute("SELECT id, version, name, description, enabled, created_at FROM skills ORDER BY created_at DESC").fetchall()
        pending_rows = conn.execute("""SELECT id, version, content_hash, created_at
            FROM skill_versions WHERE status='pending_review' ORDER BY created_at DESC""").fetchall()
    installed = []
    for row in rows:
        bundled = skill_state.is_bundled(row["id"])
        installed.append({**dict(row), "enabled": bool(row["enabled"]), "builtin": bundled,
                          "blocked": screening.refusal(dict(row))})  # why the agent never sees it
    # System skills shipped in user_skills/ come before the student's own uploads.
    installed.sort(key=lambda item: not item["builtin"])
    pending = []
    with skill_state.connection() as conn:  # the model's kept verdicts
        for row in pending_rows:
            manifest = skill_state.read_manifest(skill_state.SKILL_ROOT / row["id"] / "versions" / row["version"])
            if manifest:
                pending.append({"id": manifest.id, "version": manifest.version, "name": manifest.name,
                                "description": manifest.description, "publisher": manifest.publisher,
                                "content_hash": row["content_hash"], "status": "pending_review",
                                "blocked": model_check.refusal(conn, manifest.model_dump())})
    return {"skills": installed, "builtins": skill_state.builtin_catalog(), "pending_versions": pending}


@router.get("/builtin/{skill_id}/files")
def builtin_skill_folder(skill_id: str, request: Request):
    """The folder view of a built-in skill (web/src/skills/): heading and the files of skills/<folder>/."""
    require_loopback_origin(request)
    try:
        return skill_state.builtin_folder(skill_id)
    except KeyError:
        raise HTTPException(404, "Không tìm thấy skill tích hợp này.") from None


@router.get("/builtin/{skill_id}/files/{path:path}")
def builtin_skill_file(skill_id: str, path: str, request: Request):
    """One document of that folder, whole (404 for a code file: built-in code is not shown); only names its listing
    has are read."""
    require_loopback_origin(request)
    try:
        return {"path": path, **skill_state.builtin_file(skill_id, path)}
    except KeyError:
        raise HTTPException(404, "Không mở được tệp này của skill.") from None


@router.get("/installed/{skill_id}/files")
def installed_skill_folder(skill_id: str, request: Request):
    """The folder view of an extension skill of user_skills/ (bundled or published upload), code included."""
    require_loopback_origin(request)
    try:
        return skill_state.installed_folder(skill_id)
    except KeyError:
        raise HTTPException(404, "Không tìm thấy skill mở rộng này.") from None


@router.get("/installed/{skill_id}/files/{path:path}")
def installed_skill_file(skill_id: str, path: str, request: Request):
    """One text file of that folder, whole; only names its listing has are read."""
    require_loopback_origin(request)
    try:
        return {"path": path, **skill_state.installed_file(skill_id, path)}
    except KeyError:
        raise HTTPException(404, "Không mở được tệp này của skill.") from None


@router.get("/{source}/{skill_id}/download")
def download_skill(source: str, skill_id: str, request: Request):
    """The skill's folder as a ZIP (builtin: skills/<folder>/; installed: the version in use of user_skills/<id>/):
    the files its folder view lists, nothing else."""
    require_loopback_origin(request)
    try:
        name, data = skill_state.folder_archive(source, skill_id)
    except KeyError:
        raise HTTPException(404, "Không tìm thấy skill này.") from None
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/{skill_id}/versions/{version}")
def review_skill_version(skill_id: str, version: str, request: Request):
    require_loopback_origin(request)
    if not skill_state.SKILL_ID.fullmatch(skill_id) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise HTTPException(404, "Không tìm thấy phiên bản skill.")
    with skill_state.connection() as conn:
        row = conn.execute("""SELECT content_hash, storage_path FROM skill_versions
            WHERE id=? AND version=? AND status='pending_review'""", (skill_id, version)).fetchone()
    if not row:
        raise HTTPException(404, "Không tìm thấy phiên bản đang chờ duyệt.")
    folder = (skill_state.SKILL_ROOT / row["storage_path"]).resolve()
    if not folder.is_relative_to(skill_state.SKILL_ROOT.resolve()):
        raise HTTPException(404, "Đường dẫn phiên bản không hợp lệ.")
    manifest = skill_state.read_manifest(folder)
    if not manifest:
        raise HTTPException(422, "Manifest của phiên bản không còn hợp lệ.")
    with skill_state.connection() as conn:
        blocked = model_check.refusal(conn, manifest.model_dump())
    main = next((folder / name for name in ("SKILL.md", "skill.md", "instructions.md") if (folder / name).is_file()), None)
    instructions = main.read_text(encoding="utf-8-sig")[:16000] if main else ""
    files = sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file())
    # The reviewer must see what publishing lets into the model prompt, not only the file names (F079): the
    # same 5,000 characters per reference the loader (skills.get_enabled_skill) would send.
    references = []
    for reference in manifest.references:
        target = (folder / reference.path).resolve()
        content = None
        if skill_state.safe_path(reference.path) and target.is_relative_to(folder) and target.is_file():
            try:
                content = target.read_text(encoding="utf-8-sig")[:skill_state.MAX_DOCUMENT]
            except (OSError, UnicodeError):
                content = None
        references.append({"path": reference.path, "when": reference.when, "content": content})
    # Every file a script run copies into the sandbox, in full, with what the code seems to try
    # (docs/user_skill_script_sandbox.md 6.1): publishing is what lets a run be asked for.
    from app.skill_runtime.custom_skills import script_runs
    scripts = []
    for path, data in script_runs.scripts_files(folder).items():
        source = data.decode("utf-8", errors="replace")
        scripts.append({"path": path, "content": source, "warnings": script_runs.warnings_for(source)})
    return {"manifest": manifest.model_dump(mode="json"), "instructions": instructions, "references": references,
            "scripts": scripts, "files": files, "content_hash": row["content_hash"], "status": "pending_review",
            "blocked": blocked}


@router.post("", status_code=201)
async def upload_skill(request: Request):
    require_loopback_origin(request)
    kind = request.headers.get("content-type", "").split(";", 1)[0].lower()
    if kind not in {"application/zip", "text/markdown"}:
        raise HTTPException(415, "Hãy chọn tệp ZIP của skill hoặc tệp SKILL.md.")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > skill_state.MAX_ARCHIVE:
            raise HTTPException(413, "Tệp skill tối đa 2 MB.")
    manifest, files = skill_state.parse_skill(bytes(data), markdown=kind == "text/markdown")
    if manifest.id in skill_state.reserved_skill_ids() or skill_state.is_bundled(manifest.id):
        raise HTTPException(422, "ID này được BK-Agent dành riêng cho skill tích hợp.")
    skill_state.SKILL_ROOT.mkdir(parents=True, exist_ok=True)
    with skill_state.connection() as conn:
        skill_state.sync_folders(conn)
        current = conn.execute("SELECT version FROM skills WHERE id=?", (manifest.id,)).fetchone()
        prior_versions = conn.execute("SELECT version, content_hash FROM skill_versions WHERE id=?", (manifest.id,)).fetchall()
        known = ([current["version"]] if current else []) + [row["version"] for row in prior_versions]
        latest = max(known, key=skill_state._version_tuple, default=None)
        if manifest.standard and latest and any(
                row["content_hash"] == content_hash(skill_import.with_version(files, row["version"])) for row in prior_versions):
            raise HTTPException(409, "Skill này đã được thêm rồi, nội dung không đổi.")
        if manifest.standard and latest and skill_state._version_tuple(manifest.version) <= skill_state._version_tuple(latest):
            # A shared skill seldom has a version of its own to raise: the changed one becomes the next version here.
            major, minor, patch = skill_state._version_tuple(latest)
            files = skill_import.with_version(files, f"{major}.{minor}.{patch + 1}")
            manifest = manifest.model_copy(update={"version": f"{major}.{minor}.{patch + 1}"})
        if latest and skill_state._version_tuple(manifest.version) <= skill_state._version_tuple(latest):
            raise HTTPException(409, "Phiên bản phải mới hơn phiên bản đã cài hoặc đang chờ duyệt.")
        storage_path = f"{manifest.id}/versions/{manifest.version}"
        target = skill_state.SKILL_ROOT / storage_path
        if target.exists():
            raise HTTPException(409, "Gói skill phiên bản này đã tồn tại.")
        staging = Path(tempfile.mkdtemp(prefix=".skill-upload-", dir=skill_state.SKILL_ROOT))
        try:
            for name, content in files.items():
                path = staging.joinpath(*PurePosixPath(name).parts)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            target.parent.mkdir(parents=True, exist_ok=True)
            put_in_place(staging, target)
            conn.execute("""INSERT INTO skill_versions(id, version, status, content_hash, storage_path)
                VALUES (?, ?, 'pending_review', ?, ?)""",
                (manifest.id, manifest.version, content_hash(files), storage_path))
        except Exception:
            if target.exists():
                shutil.rmtree(target)
            raise
        finally:
            if staging.exists():
                shutil.rmtree(staging)
    return {"id": manifest.id, "version": manifest.version, "name": manifest.name,
            "enabled": False, "review_status": "pending_review", "skipped": [*manifest.skipped, *manifest.unrunnable]}


def _waiting_manifest(conn, skill_id: str, version: str):
    """The manifest of a version that waits for approval, its files unchanged since the upload."""
    version_row = conn.execute("""SELECT storage_path FROM skill_versions
        WHERE id=? AND version=? AND status='pending_review'""", (skill_id, version)).fetchone()
    if not version_row:
        raise HTTPException(404, "Không tìm thấy phiên bản đang chờ duyệt.")
    folder = (skill_state.SKILL_ROOT / version_row["storage_path"]).resolve()
    if not folder.is_relative_to(skill_state.SKILL_ROOT.resolve()):
        raise HTTPException(404, "Đường dẫn phiên bản không hợp lệ.")
    if skill_state._folder_hash(folder) != conn.execute("SELECT content_hash FROM skill_versions WHERE id=? AND version=?",
                                           (skill_id, version)).fetchone()["content_hash"]:
        raise HTTPException(409, "Nội dung gói đã thay đổi sau khi tải lên; hãy xóa và tải lại để duyệt.")
    manifest = skill_state.read_manifest(folder)
    if not manifest or manifest.id != skill_id or manifest.version != version:
        raise HTTPException(422, "Manifest không khớp với ID/phiên bản đang duyệt.")
    return manifest


def _checked_words(skill_id: str, version: str) -> tuple[str, str, str]:
    """The words of this version (id, name, description) once the rules and the model let them through; an HTTP error
    otherwise. The model is asked with no database connection open, and once per words (model_check.py)."""
    with skill_state.connection() as conn:
        skill_state.sync_folders(conn)
        manifest = _waiting_manifest(conn, skill_id, version)
        words = (manifest.id, manifest.name, manifest.description)
        ask = not screening.refusal(manifest.model_dump()) and model_check.kept(conn, *words) is None
    if ask:
        try:
            verdict = model_check.ask(*words)
        except model_check.CheckFailed as failed:
            raise HTTPException(503, f"{failed} Skill vẫn đang chờ duyệt.") from None
        with skill_state.connection() as conn:
            model_check.keep(conn, *words, verdict)
    with skill_state.connection() as conn:
        reason = model_check.refusal(conn, manifest.model_dump())
    if reason:
        raise HTTPException(422, f"Không duyệt được: tên hoặc mô tả {reason}.")
    return words


@router.post("/{skill_id}/versions/{version}/publish")
def publish_skill_version(skill_id: str, version: str, request: Request):
    """Approve a waiting version and turn it on, only when its words pass the rules and the model."""
    require_local_json(request)
    if not skill_state.SKILL_ID.fullmatch(skill_id) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise HTTPException(404, "Không tìm thấy phiên bản skill.")
    words = _checked_words(skill_id, version)
    with skill_state.connection() as conn:
        skill_state.sync_folders(conn)
        manifest = _waiting_manifest(conn, skill_id, version)
        if (manifest.id, manifest.name, manifest.description) != words:
            raise HTTPException(409, "Bản chờ duyệt vừa được thay bằng bản khác; hãy mở xem lại rồi duyệt.")
        active = conn.execute("SELECT version, enabled FROM skills WHERE id=?", (skill_id,)).fetchone()
        if active and skill_state._version_tuple(version) <= skill_state._version_tuple(active["version"]):
            raise HTTPException(409, "Không thể publish phiên bản cũ hơn hoặc bằng phiên bản đang hoạt động.")
        if active:
            conn.execute("UPDATE skill_versions SET status='archived' WHERE id=? AND version=? AND status='published'",
                         (skill_id, active["version"]))
            conn.execute("""UPDATE skills SET version=?, name=?, description=?, instructions='',
                enabled=?, created_at=CURRENT_TIMESTAMP WHERE id=?""",
                (version, manifest.name, manifest.description, active["enabled"], skill_id))
        else:
            conn.execute("""INSERT INTO skills(id, version, name, description, instructions, enabled)
                VALUES (?, ?, ?, ?, '', 1)""", (skill_id, version, manifest.name, manifest.description))
        conn.execute("UPDATE skill_versions SET status='published', reviewed_at=CURRENT_TIMESTAMP WHERE id=? AND version=?",
                     (skill_id, version))
    return {"id": skill_id, "version": version, "enabled": bool(active["enabled"]) if active else True,
            "review_status": "published"}


@router.delete("/{skill_id}/versions/{version}")
def discard_skill_version(skill_id: str, version: str, request: Request):
    require_loopback_origin(request)
    if not skill_state.SKILL_ID.fullmatch(skill_id) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise HTTPException(404, "Không tìm thấy phiên bản skill.")
    with skill_state.connection() as conn:
        row = conn.execute("""SELECT storage_path FROM skill_versions
            WHERE id=? AND version=? AND status='pending_review'""", (skill_id, version)).fetchone()
        if not row:
            raise HTTPException(404, "Không tìm thấy phiên bản đang chờ duyệt.")
        conn.execute("DELETE FROM skill_versions WHERE id=? AND version=?", (skill_id, version))
    folder = (skill_state.SKILL_ROOT / row["storage_path"]).resolve()
    if folder.is_relative_to(skill_state.SKILL_ROOT.resolve()) and folder.is_dir() and not folder.is_symlink():
        shutil.rmtree(folder)
    return {"discarded": {"id": skill_id, "version": version}}


@router.patch("/{skill_id}")
def set_enabled(skill_id: str, payload: SkillEnabled, request: Request):
    require_local_json(request)
    if skill_state.is_bundled(skill_id):
        raise HTTPException(409, "Đây là skill tích hợp sẵn, luôn bật; không tắt được.")
    if not skill_state.set_skill_enabled(skill_id, payload.enabled):
        raise HTTPException(404, "Không tìm thấy skill.")
    return {"id": skill_id, "enabled": payload.enabled}


@router.delete("/{skill_id}")
def delete_skill(skill_id: str, request: Request):
    require_loopback_origin(request)
    if not skill_state.SKILL_ID.fullmatch(skill_id):
        raise HTTPException(404, "Không tìm thấy skill.")
    if skill_state.is_bundled(skill_id):
        raise HTTPException(409, "Đây là skill tích hợp sẵn; không xóa được.")
    with skill_state.connection() as conn:
        skill_state.sync_folders(conn)
        result = conn.execute("DELETE FROM skills WHERE id=?", (skill_id,))
        pending = conn.execute("SELECT 1 FROM skill_versions WHERE id=?", (skill_id,)).fetchone()
        if not result.rowcount and not pending:
            raise HTTPException(404, "Không tìm thấy skill.")
        conn.execute("DELETE FROM skill_versions WHERE id=?", (skill_id,))
        folder = skill_state.SKILL_ROOT / skill_id
        if folder.is_dir() and not folder.is_symlink():
            shutil.rmtree(folder)
    return {"deleted": skill_id}
