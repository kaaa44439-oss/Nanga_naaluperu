-- Keep social data independent of accounts-service tables.
CREATE TABLE IF NOT EXISTS friendships (
  id SERIAL PRIMARY KEY,
  requester_id INTEGER NOT NULL CHECK (requester_id > 0),
  addressee_id INTEGER NOT NULL CHECK (addressee_id > 0),
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted')),
  CHECK (requester_id <> addressee_id)
);

-- One relationship per pair, including requests in opposite directions.
CREATE UNIQUE INDEX IF NOT EXISTS friendships_unique_pair
  ON friendships (LEAST(requester_id, addressee_id), GREATEST(requester_id, addressee_id));
CREATE INDEX IF NOT EXISTS friendships_requester ON friendships (requester_id, status);
CREATE INDEX IF NOT EXISTS friendships_addressee ON friendships (addressee_id, status);

CREATE TABLE IF NOT EXISTS groups (
  id SERIAL PRIMARY KEY,
  name TEXT NOT NULL CHECK (char_length(btrim(name)) BETWEEN 1 AND 120),
  created_by INTEGER NOT NULL CHECK (created_by > 0)
);

CREATE TABLE IF NOT EXISTS group_members (
  group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL CHECK (user_id > 0),
  PRIMARY KEY (group_id, user_id)
);
CREATE INDEX IF NOT EXISTS group_members_user ON group_members (user_id, group_id);

CREATE TABLE IF NOT EXISTS messages (
  id SERIAL PRIMARY KEY,
  group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL CHECK (user_id > 0),
  body TEXT NOT NULL CHECK (char_length(btrim(body)) BETWEEN 1 AND 4000),
  sent_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  FOREIGN KEY (group_id, user_id) REFERENCES group_members(group_id, user_id)
);
CREATE INDEX IF NOT EXISTS messages_group_history ON messages (group_id, id DESC);
