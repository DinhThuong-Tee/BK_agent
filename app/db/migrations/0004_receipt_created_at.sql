-- Request receipts are replay protection only; they are pruned 30 days after they were claimed (F126).
-- Additive: existing receipts get now() as their claim time, so they are kept for another 30 days.
ALTER TABLE chat_receipts ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now();

CREATE INDEX IF NOT EXISTS chat_receipts_created_idx ON chat_receipts(created_at);
