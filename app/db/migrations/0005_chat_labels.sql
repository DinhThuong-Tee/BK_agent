-- The student's own title of a conversation and when it was pinned; no row means neither.
CREATE TABLE IF NOT EXISTS chat_labels (
    session TEXT PRIMARY KEY,
    title TEXT,
    pinned_at TIMESTAMPTZ
);
