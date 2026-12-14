-- PLANNED SCHEMA, NOT USED YET (F008): no runtime code reads or writes these tables. The tables the app uses
-- are in 0003_runtime_tables.sql. Kept because migrations are append-only and may already be applied.
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS project_documents (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    media_type TEXT NOT NULL,
    checksum TEXT NOT NULL,
    extracted_content TEXT,
    object_ref TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (extracted_content IS NULL OR object_ref IS NULL)
);
CREATE INDEX IF NOT EXISTS ix_project_documents_project ON project_documents(project_id, created_at);

CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    start_at TIMESTAMPTZ NOT NULL,
    end_at TIMESTAMPTZ NOT NULL,
    timezone TEXT NOT NULL,
    recurrence_rule TEXT,
    exclusions JSONB NOT NULL DEFAULT '[]'::jsonb,
    category TEXT NOT NULL DEFAULT 'personal',
    status TEXT NOT NULL DEFAULT 'active',
    source TEXT NOT NULL,
    provider TEXT NOT NULL DEFAULT 'local',
    external_id TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (end_at > start_at)
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_events_provider_external
    ON events(provider, external_id) WHERE external_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_events_start_status ON events(start_at, status);

CREATE TABLE IF NOT EXISTS reminders (
    id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    channel TEXT NOT NULL,
    minutes_before INTEGER NOT NULL CHECK (minutes_before >= 0),
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    next_due_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(event_id, channel, minutes_before)
);
CREATE INDEX IF NOT EXISTS ix_reminders_due ON reminders(next_due_at) WHERE enabled = TRUE;

CREATE TABLE IF NOT EXISTS telegram_links (
    id TEXT PRIMARY KEY,
    chat_id TEXT UNIQUE,
    pairing_code_hash TEXT,
    pairing_expires_at TIMESTAMPTZ,
    pairing_attempts INTEGER NOT NULL DEFAULT 0 CHECK (pairing_attempts >= 0),
    linked_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (pairing_code_hash IS NULL OR chat_id IS NULL)
);

CREATE TABLE IF NOT EXISTS notification_log (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reminder_id TEXT NOT NULL REFERENCES reminders(id) ON DELETE CASCADE,
    occurrence_at TIMESTAMPTZ NOT NULL,
    channel TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('pending', 'leased', 'sent', 'failed', 'unknown', 'cancelled')),
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    lease_until TIMESTAMPTZ,
    next_retry_at TIMESTAMPTZ,
    provider_status TEXT,
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(reminder_id, occurrence_at, channel)
);
CREATE INDEX IF NOT EXISTS ix_notification_due ON notification_log(state, next_retry_at, lease_until);

CREATE TABLE IF NOT EXISTS outbox_events (
    id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    aggregate_id TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    payload JSONB NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'leased', 'completed', 'failed', 'unknown')),
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    lease_until TIMESTAMPTZ,
    available_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_outbox_claim ON outbox_events(status, available_at, lease_until);

CREATE TABLE IF NOT EXISTS skill_catalog (
    skill_id TEXT NOT NULL,
    version TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('quarantined', 'pending_review', 'enabled', 'disabled', 'archived')),
    content_hash TEXT NOT NULL,
    publisher TEXT NOT NULL,
    permissions JSONB NOT NULL DEFAULT '[]'::jsonb,
    storage_ref TEXT NOT NULL,
    reviewer TEXT,
    reviewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY(skill_id, version)
);
