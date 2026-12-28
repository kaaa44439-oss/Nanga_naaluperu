-- Peer teach-back is a social feature: a topic-based request to another account.
CREATE TABLE IF NOT EXISTS teach_back_requests (
  id SERIAL PRIMARY KEY,
  requester_id INTEGER NOT NULL CHECK (requester_id > 0),
  recipient_id INTEGER NOT NULL CHECK (recipient_id > 0),
  topic TEXT NOT NULL CHECK (char_length(btrim(topic)) BETWEEN 1 AND 200),
  group_id INTEGER REFERENCES groups(id) ON DELETE CASCADE,
  kind TEXT NOT NULL DEFAULT 'audio' CHECK (kind IN ('audio', 'video')),
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted', 'declined', 'cancelled', 'completed', 'expired')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  expires_at TIMESTAMPTZ NOT NULL DEFAULT (now() + INTERVAL '24 hours'),
  CHECK (requester_id <> recipient_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS teach_back_pending_unique
  ON teach_back_requests (requester_id, recipient_id, lower(btrim(topic)), COALESCE(group_id, 0))
  WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS teach_back_incoming ON teach_back_requests (recipient_id, status, id DESC);
CREATE INDEX IF NOT EXISTS teach_back_outgoing ON teach_back_requests (requester_id, status, id DESC);
