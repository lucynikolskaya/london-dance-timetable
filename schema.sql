-- Cover-group noticeboard. One person posts a project, others join.
-- Contact happens on Instagram, so no accounts and no email are stored.

CREATE TABLE IF NOT EXISTS projects (
  id           TEXT PRIMARY KEY,
  song         TEXT NOT NULL,           -- "DRIP"
  artist       TEXT NOT NULL,           -- "BABYMONSTER"
  area         TEXT NOT NULL,           -- "Vauxhall / Base"
  level        TEXT NOT NULL,           -- Beginner | Beg/Int | Intermediate | Any
  target_size  INTEGER NOT NULL,        -- how many dancers the cover needs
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
