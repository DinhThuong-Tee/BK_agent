import unittest

from app.db.runner import apply_migrations


class FakeResult:
    def __init__(self, rows=()):
        self.rows = list(rows)

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self):
        self.versions = set()
        self.statements = []

    def execute(self, statement, params=None):
        self.statements.append((statement, params))
        if statement == "SELECT version FROM schema_migrations":
            return FakeResult((version,) for version in self.versions)
        if statement == "INSERT INTO schema_migrations(version) VALUES (%s)":
            self.versions.add(params[0])
        return FakeResult()


class PostgresMigrationTests(unittest.TestCase):
    def test_migrations_are_versioned_and_idempotent(self):
        connection = FakeConnection()
        self.assertEqual(apply_migrations(connection), ["0001", "0002", "0003", "0004", "0005"])
        before = len(connection.statements)
        self.assertEqual(apply_migrations(connection), [])
        migration_sql = [statement for statement, _ in connection.statements if "CREATE TABLE IF NOT EXISTS conversations" in statement]
        self.assertEqual(len(migration_sql), 1)
        self.assertGreater(len(connection.statements), before)

    def test_initial_schema_is_additive_and_has_approval_idempotency(self):
        connection = FakeConnection()
        apply_migrations(connection)
        sql = "\n".join(statement for statement, _ in connection.statements)
        self.assertIn("CREATE TABLE IF NOT EXISTS messages", sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS request_receipts", sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS pending_actions", sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS projects", sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS events", sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS reminders", sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS notification_log", sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS outbox_events", sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS skill_catalog", sql)
        self.assertIn("idempotency_key TEXT NOT NULL UNIQUE", sql)
        self.assertNotRegex(sql, r"(?i)\bDROP\s+(TABLE|COLUMN|DATABASE)\b")

    def test_lock_is_taken_before_any_ddl(self):
        """F148: CREATE schema_migrations used to run before the lock and raced on an empty database."""
        connection = FakeConnection()
        apply_migrations(connection)
        self.assertIn("pg_advisory_xact_lock", connection.statements[0][0])

    def test_runtime_tables_come_from_a_migration(self):
        """F008: the chat_* and study_* tables the app uses were inline DDL, outside the migrations."""
        connection = FakeConnection()
        apply_migrations(connection)
        sql = "\n".join(statement for statement, _ in connection.statements)
        for table in ("chat_sessions", "chat_receipts", "chat_attachments", "chat_hust_attempts", "chat_messages",
                      "study_projects", "study_documents", "study_sessions"):
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {table}", sql)

    def test_schema_is_applied_once_per_database(self):
        """F088: project_store ran five DDL statements on every call; now migrations run once per process."""
        from unittest.mock import patch
        from app.db.repositories import chat_postgres

        class Conn(FakeConnection):
            commits = 0

            def commit(self):
                self.commits += 1

        with patch.object(chat_postgres, "_initialized", set()):
            first, second = Conn(), Conn()
            chat_postgres.ensure_schema(first, "postgresql://test")
            chat_postgres.ensure_schema(second, "postgresql://test")
        self.assertTrue(first.statements and first.commits == 1)
        self.assertEqual(second.statements, [])


if __name__ == "__main__":
    unittest.main()
