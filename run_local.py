"""Start the local app and open its timetable screen."""
import logging
import re
import threading
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn

LOG_DIR = Path(__file__).resolve().parent / "logs"
LOG_BYTES = 2_000_000
LOG_BACKUPS = 3


def rotate_if_large(path: Path, limit: int = LOG_BYTES, backups: int = LOG_BACKUPS) -> None:
    """Roll a log another library appends to (GraphRAG's query.log) once it passes ``limit``; it never rotates."""
    try:
        if not path.is_file() or path.stat().st_size <= limit:
            return
        for index in range(backups - 1, 0, -1):
            older = path.with_name(f"{path.name}.{index}")
            if older.exists():
                older.replace(path.with_name(f"{path.name}.{index + 1}"))
        path.replace(path.with_name(f"{path.name}.1"))
    except OSError:
        pass  # a locked or missing log must not stop the app from starting


class RedactSecrets(logging.Filter):
    """Mask credentials a library may print, such as the Telegram bot token inside an API URL."""

    PATTERNS = (
        (re.compile(r"bot\d+:[A-Za-z0-9_-]+"), "bot[token đã che]"),
        (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"), r"\1[token đã che]"),
        (re.compile(r"(?i)((?:access|refresh)_token[\"']?\s*[=:]\s*[\"']?)[^\s\"'&,]+"), r"\1[token đã che]"),
    )

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = message
        for pattern, replacement in self.PATTERNS:
            redacted = pattern.sub(replacement, redacted)
        if redacted != message:
            record.msg, record.args = redacted, None
        return True


def configure_logging(log_dir: Path = LOG_DIR, console: bool = True) -> None:
    """Timestamped errors on the console and in logs/app.log (rotated), so they survive closing the app.

    ``console=False`` for the desktop window under pythonw.exe, which has no console."""
    log_dir.mkdir(parents=True, exist_ok=True)
    rotate_if_large(log_dir / "query.log")
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    file_handler = RotatingFileHandler(log_dir / "app.log", maxBytes=LOG_BYTES, backupCount=LOG_BACKUPS, encoding="utf-8")
    handlers: list[logging.Handler] = [file_handler, logging.StreamHandler()] if console else [file_handler]
    for handler in handlers:
        handler.setFormatter(formatter)
        handler.addFilter(RedactSecrets())
    logging.basicConfig(level=logging.INFO, handlers=handlers, force=True)
    # httpx logs every request URL at INFO, and Telegram puts the bot token in the URL path.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


if __name__ == "__main__":
    configure_logging()
    threading.Timer(2, lambda: webbrowser.open("http://127.0.0.1:8000/")).start()
    # OAuth callback query strings carry short-lived authorization codes.
    # log_config=None keeps the handlers above instead of uvicorn's own untimestamped console format.
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, access_log=False, log_config=None)
