"""Run Langfuse on this machine with Docker, for the traces of BK-Agent's chat turns (docs/tracing.md).

    .venv\\Scripts\\python.exe -X utf8 scripts/langfuse_local.py up       # start (first run: makes the secrets)
    .venv\\Scripts\\python.exe -X utf8 scripts/langfuse_local.py status   # containers and the UI's health
    .venv\\Scripts\\python.exe -X utf8 scripts/langfuse_local.py env      # the LANGFUSE_* lines for .env
    .venv\\Scripts\\python.exe -X utf8 scripts/langfuse_local.py down     # stop (data stays in Docker volumes)
    .venv\\Scripts\\python.exe -X utf8 scripts/langfuse_local.py password [--generate]   # new sign-in password
    .venv\\Scripts\\python.exe -X utf8 scripts/langfuse_local.py sync    # sign-in = email/password edited in langfuse.env

Langfuse's own docker-compose.yml comes from its GitHub repository (cloned to T:\\~\\ref\\langfuse; another path:
--compose or LANGFUSE_COMPOSE). ops/langfuse/compose.override.yml keeps every port on 127.0.0.1 and leaves out the
ones BK-Agent does not need. The first ``up`` writes data/langfuse/langfuse.env (gitignored) with random secrets
in place of the compose file's CHANGEME defaults, Langfuse's usage telemetry off, and an organisation, project,
API keys and a sign-in for the UI created at the first start (LANGFUSE_INIT_*). Nothing here is paid.
"""
from __future__ import annotations

import argparse
import getpass
import os
import secrets
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / "data" / "langfuse" / "langfuse.env"
OVERRIDE = ROOT / "ops" / "langfuse" / "compose.override.yml"
DEFAULT_COMPOSE = Path(r"T:\~\ref\langfuse\docker-compose.yml")
PROJECT = "bk-langfuse"
UI = "http://localhost:3000"


def make_env() -> dict[str, str]:
    token = lambda: secrets.token_hex(24)
    postgres, minio = token(), token()
    return {
        "TELEMETRY_ENABLED": "false",
        "NEXTAUTH_URL": UI,
        "NEXTAUTH_SECRET": token(),
        "SALT": token(),
        "ENCRYPTION_KEY": secrets.token_hex(32),
        "POSTGRES_PASSWORD": postgres,
        "DATABASE_URL": f"postgresql://postgres:{postgres}@postgres:5432/postgres",
        "CLICKHOUSE_PASSWORD": token(),
        "REDIS_AUTH": token(),
        "MINIO_ROOT_PASSWORD": minio,
        "LANGFUSE_S3_EVENT_UPLOAD_SECRET_ACCESS_KEY": minio,
        "LANGFUSE_S3_MEDIA_UPLOAD_SECRET_ACCESS_KEY": minio,
        "LANGFUSE_S3_BATCH_EXPORT_SECRET_ACCESS_KEY": minio,
        "LANGFUSE_INIT_ORG_ID": "bk-agent",
        "LANGFUSE_INIT_ORG_NAME": "BK-Agent",
        "LANGFUSE_INIT_PROJECT_ID": "bk-agent",
        "LANGFUSE_INIT_PROJECT_NAME": "BK-Agent",
        "LANGFUSE_INIT_PROJECT_PUBLIC_KEY": "pk-lf-" + secrets.token_hex(16),
        "LANGFUSE_INIT_PROJECT_SECRET_KEY": "sk-lf-" + secrets.token_hex(16),
        "LANGFUSE_INIT_USER_EMAIL": "owner@bk-agent.local",
        "LANGFUSE_INIT_USER_NAME": "BK-Agent owner",
        "LANGFUSE_INIT_USER_PASSWORD": secrets.token_urlsafe(18),
    }


def read_env() -> dict[str, str]:
    found = {}
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            found[key.strip()] = value.strip()
    return found


def ensure_env() -> dict[str, str]:
    if not ENV_FILE.exists():
        ENV_FILE.parent.mkdir(parents=True, exist_ok=True)
        lines = ["# Secrets of the local Langfuse (scripts/langfuse_local.py). Do not commit; do not share."]
        lines += [f"{key}={value}" for key, value in make_env().items()]
        ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Đã tạo {ENV_FILE.relative_to(ROOT)} (bí mật ngẫu nhiên).")
    return read_env()


def compose(path: Path, *args: str) -> int:
    if not path.exists():
        sys.exit(f"Không thấy {path}. Clone https://github.com/langfuse/langfuse vào T:\\~\\ref\\langfuse "
                 "hoặc truyền --compose <đường dẫn docker-compose.yml>.")
    command = ["docker", "compose", "-p", PROJECT, "-f", str(path), "-f", str(OVERRIDE),
               "--env-file", str(ENV_FILE), *args]
    return subprocess.call(command)


def env_lines(values: dict[str, str]) -> str:
    return "\n".join([
        "LANGFUSE_ENABLED=true",
        f"LANGFUSE_BASE_URL={UI}",
        f"LANGFUSE_PUBLIC_KEY={values['LANGFUSE_INIT_PROJECT_PUBLIC_KEY']}",
        f"LANGFUSE_SECRET_KEY={values['LANGFUSE_INIT_PROJECT_SECRET_KEY']}",
    ])


def healthy() -> bool:
    try:
        with urllib.request.urlopen(f"{UI}/api/public/health", timeout=5) as response:
            return response.status == 200
    except OSError:
        return False


BCRYPTJS = "/app/node_modules/.pnpm/bcryptjs@2.4.3/node_modules/bcryptjs"
# Read the password from stdin (never the command line, which other processes can see) and print its bcrypt hash,
# with the library and cost Langfuse itself uses (web/src/features/auth-credentials/lib/passwordHash.ts).
HASH_JS = ("let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{let b;try{b=require('bcryptjs')}catch(e){b=require('"
           + BCRYPTJS + "')}b.hash(s,12).then(h=>process.stdout.write(h))})")


def _psql(sql: str) -> str:
    done = subprocess.run(["docker", "exec", "-i", f"{PROJECT}-postgres-1", "psql", "-U", "postgres", "-d", "postgres",
                           "-tA", "-v", "ON_ERROR_STOP=1"], input=sql.encode("utf-8"), capture_output=True)
    if done.returncode:
        sys.exit("Không đọc/ghi được cơ sở dữ liệu của Langfuse (Langfuse có đang chạy không?); chưa đổi gì.")
    return done.stdout.decode("utf-8").strip()


def _quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def apply_login(values: dict[str, str]) -> None:
    """Make the UI sign-in what langfuse.env says (LANGFUSE_INIT_USER_EMAIL/PASSWORD). Langfuse reads those two only
    when it first creates the account, and its own «Change Password» mails a code, which this install cannot send: so
    the one account's email and bcrypt hash are written into its database. Organisation, project and traces stay."""
    email, password = values["LANGFUSE_INIT_USER_EMAIL"].strip(), values["LANGFUSE_INIT_USER_PASSWORD"]
    if len(password) < 8:
        sys.exit("Mật khẩu cần ít nhất 8 ký tự; chưa đổi gì.")
    accounts = [line for line in _psql("SELECT email FROM users;").splitlines() if line]
    if len(accounts) != 1:
        sys.exit(f"Langfuse có {len(accounts)} tài khoản; lệnh này chỉ đổi khi có đúng một. Chưa đổi gì.")
    hashed = subprocess.run(["docker", "exec", "-i", f"{PROJECT}-langfuse-web-1", "node", "-e", HASH_JS],
                            input=password.encode("utf-8"), capture_output=True)
    digest = hashed.stdout.decode().strip()
    if hashed.returncode or not digest.startswith("$2"):
        sys.exit("Không tạo được mã băm trong container langfuse-web (Langfuse có đang chạy không?); chưa đổi gì.")
    if "UPDATE 1" not in _psql(f"UPDATE users SET email = {_quote(email)}, password = {_quote(digest)} "
                               f"WHERE email = {_quote(accounts[0])};"):
        sys.exit("Không cập nhật được tài khoản; chưa đổi gì.")
    was = f" (trước là {accounts[0]})" if accounts[0] != email else ""
    print(f"Đăng nhập Langfuse: {email}{was}, mật khẩu như LANGFUSE_INIT_USER_PASSWORD trong {ENV_FILE.relative_to(ROOT)}.")


def set_password(values: dict[str, str], generate: bool) -> None:
    """A new password (typed twice, hidden, or random), written to langfuse.env and then to the account."""
    if generate:
        password = secrets.token_urlsafe(18)
    else:
        password = getpass.getpass("Mật khẩu mới (ít nhất 8 ký tự): ")
        if password != getpass.getpass("Nhập lại: "):
            sys.exit("Hai lần nhập không khớp; chưa đổi gì.")
    if len(password) < 8:
        sys.exit("Mật khẩu cần ít nhất 8 ký tự; chưa đổi gì.")
    apply_login({**values, "LANGFUSE_INIT_USER_PASSWORD": password})
    lines = [f"LANGFUSE_INIT_USER_PASSWORD={password}" if line.startswith("LANGFUSE_INIT_USER_PASSWORD=") else line
             for line in ENV_FILE.read_text(encoding="utf-8").splitlines()]
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["up", "down", "status", "env", "password", "sync"])
    parser.add_argument("--generate", action="store_true", help="password: một mật khẩu ngẫu nhiên thay vì tự nhập")
    parser.add_argument("--compose", type=Path, default=Path(os.getenv("LANGFUSE_COMPOSE") or DEFAULT_COMPOSE))
    args = parser.parse_args()
    values = ensure_env()
    if args.action == "up":
        code = compose(args.compose, "up", "-d")
        if code:
            sys.exit(code)
        print(f"\nLangfuse: {UI} (đăng nhập {values['LANGFUSE_INIT_USER_EMAIL']}, mật khẩu trong "
              f"{ENV_FILE.relative_to(ROOT)}: LANGFUSE_INIT_USER_PASSWORD). Lần đầu cần 1–3 phút để khởi động.")
        print("Thêm vào .env của BK-Agent:\n" + env_lines(values))
    elif args.action == "down":
        sys.exit(compose(args.compose, "down"))
    elif args.action == "status":
        compose(args.compose, "ps")
        print("UI:", "sẵn sàng" if healthy() else "chưa trả lời", UI)
    elif args.action == "password":
        set_password(values, args.generate)
    elif args.action == "sync":
        apply_login(values)
    else:
        print(env_lines(values))


if __name__ == "__main__":
    main()
