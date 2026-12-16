-- data/telegram-calendar.sqlite3 as the app made it before calendar_schema (2026-12-16): the old CALENDAR_DDL,
-- the acknowledgements table the review route adds, and no schema_version. Used by
-- tests/personal_calendar/test_calendar_schema_migrations.py.
CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS deliveries (
  event_id TEXT, occurrence TEXT, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
  retry_at REAL NOT NULL DEFAULT 0, PRIMARY KEY(event_id, occurrence));
CREATE TABLE IF NOT EXISTS chat_notices (event_id TEXT, occurrence TEXT, PRIMARY KEY(event_id, occurrence));
CREATE TABLE IF NOT EXISTS delivery_acknowledgements (
  event_id TEXT NOT NULL, occurrence TEXT NOT NULL, acknowledged_at TEXT NOT NULL,
  PRIMARY KEY (event_id, occurrence));

INSERT INTO events VALUES ('ev-old', '{"id": "ev-old", "summary": "Họp nhóm đồ án", "start": "2026-11-03T08:00:00+07:00", "end": "2026-11-03T09:00:00+07:00", "reminder_minutes": 30}');
INSERT INTO deliveries VALUES ('ev-old', '2026-11-03T08:00:00+07:00', 'sent', 1, 0);
INSERT INTO deliveries VALUES ('ev-old', '2026-11-10T08:00:00+07:00', 'unknown', 2, 1793000000.5);
INSERT INTO chat_notices VALUES ('ev-old', '2026-11-10T08:00:00+07:00');
INSERT INTO delivery_acknowledgements VALUES ('ev-old', '2026-11-10T08:00:00+07:00', '2026-11-10T09:00:00+07:00');
