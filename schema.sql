-- Cover-group noticeboard. One person posts a project, others join.
-- Contact happens on Instagram, so no accounts and no email are stored.

CREATE TABLE IF NOT EXISTS projects (
  id           TEXT PRIMARY KEY,
  kind         TEXT NOT NULL DEFAULT 'cover',  -- cover | group
  song         TEXT NOT NULL,           -- "DRIP", or the group's name
  artist       TEXT NOT NULL,           -- "BABYMONSTER"; empty for a group
  area         TEXT NOT NULL,           -- "Vauxhall / Base"; may be empty for a group
  level        TEXT NOT NULL,           -- Beginner | Beg/Int | Intermediate | Any
  target_size  INTEGER NOT NULL,        -- how many dancers it needs; 0 means no fixed number
  timing       TEXT,                    -- free text: "filming in October"
  notes        TEXT,
  organiser    TEXT NOT NULL,           -- instagram handle, without the @
  needs_teacher INTEGER NOT NULL DEFAULT 0,
  budget       TEXT,                    -- what they would pay a teacher, free text
  created_at   TEXT NOT NULL,
  status       TEXT NOT NULL DEFAULT 'open',   -- open | full | done | removed
  owner_token  TEXT NOT NULL            -- lets the poster manage their own project
);

CREATE TABLE IF NOT EXISTS members (
  project_id TEXT NOT NULL,
  handle     TEXT NOT NULL,             -- instagram handle, without the @
  note       TEXT,
  joined_at  TEXT NOT NULL,
  PRIMARY KEY (project_id, handle)
);

CREATE INDEX IF NOT EXISTS idx_projects_status ON projects(status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_members_project ON members(project_id);

-- Applied to the live database on 2026-09-20, after the board already existed:
--   ALTER TABLE projects ADD COLUMN kind TEXT NOT NULL DEFAULT 'cover';

-- Counts Dance Buddy requests so one visitor cannot run up the bill.
-- Keys look like "<hashed ip>:2026-09-23" (a day) or "...:2026-09-23T14" (an hour).
CREATE TABLE IF NOT EXISTS rate (
  k       TEXT PRIMARY KEY,
  n       INTEGER NOT NULL DEFAULT 0,
  seen_at TEXT NOT NULL
);

-- Messages left on the contact page. Read from the page itself with the admin key.
CREATE TABLE IF NOT EXISTS messages (
  id         TEXT PRIMARY KEY,
  name       TEXT NOT NULL,
  email      TEXT NOT NULL,
  subject    TEXT NOT NULL,          -- correction | removal | school | other
  body       TEXT NOT NULL,
  created_at TEXT NOT NULL,
  handled    INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_messages_new ON messages(handled, created_at DESC);

-- How busy the site is, counted without knowing anything about anybody.
-- Only totals: no IP, no hash of an IP, no cookie, no identifier of any kind,
-- so the promise on the about page stays true. "views" is pages served,
-- "app" is fetches of classes.json, which only a browser running the page's
-- JavaScript asks for, so it is the closest honest measure of real readers.
-- "bot" is requests whose user agent names itself a crawler.
CREATE TABLE IF NOT EXISTS traffic (
  day    TEXT NOT NULL,              -- YYYY-MM-DD, Europe/London
  hour   INTEGER NOT NULL,           -- 0-23, Europe/London
  metric TEXT NOT NULL,              -- views | app | bot
  n      INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (day, hour, metric)
);
