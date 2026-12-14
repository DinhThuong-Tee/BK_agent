"""Apply ordered SQL migrations for PostgreSQL without altering legacy stores."""
from __future__ import annotations

from pathlib import Path


MIGRATION_DIR = Path(__file__).resolve().parent / "migrations"
MIGRATION_LOCK = 73492108


def migration_files() -> list[tuple[str, Path]]:
    return sorted(
        (path.stem.split("_", 1)[0], path)
        for path in MIGRATION_DIR.glob("[0-9][0-9][0-9][0-9]_*.sql")
    )


def apply_migrations(conn) -> list[str]:
    """Apply unseen migrations atomically; safe to call on every connection."""
    # Lock first: two first requests on an empty database used to race on CREATE schema_migrations and one
    # failed with UniqueViolation (F148). The lock is held until the caller's transaction ends.
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATION_LOCK,))
    conn.execute(
        """CREATE TABLE IF NOT EXISTS schema_migrations (
               version TEXT PRIMARY KEY,
               applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
           )"""
    )
    applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations").fetchall()}
    newly_applied: list[str] = []
    for version, path in migration_files():
        if version in applied:
            continue
        conn.execute(path.read_text(encoding="utf-8"))
        conn.execute("INSERT INTO schema_migrations(version) VALUES (%s)", (version,))
        newly_applied.append(version)
    return newly_applied
