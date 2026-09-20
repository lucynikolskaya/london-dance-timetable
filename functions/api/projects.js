// GET  /api/projects   -> every open project, newest first, with its members
// POST /api/projects   -> create a project
import { json, bad, noDB, cleanHandle, cleanText, newId, newToken, nowISO } from "../_shared.js";

const LEVELS = ["Beginner", "Beg/Int", "Intermediate", "Any level"];

export async function onRequestGet({ env }) {
  if (!env.DB) return noDB();

  const { results: projects } = await env.DB.prepare(
    `SELECT id, song, artist, area, level, target_size, timing, notes,
            organiser, needs_teacher, budget, created_at, status
       FROM projects WHERE status IN ('open','full') ORDER BY created_at DESC LIMIT 200`
  ).all();

  const { results: members } = await env.DB.prepare(
    `SELECT project_id, handle, note FROM members ORDER BY joined_at`
  ).all();

  const byProject = new Map();
  for (const m of members) {
    if (!byProject.has(m.project_id)) byProject.set(m.project_id, []);
    byProject.get(m.project_id).push({ handle: m.handle, note: m.note || "" });
  }

  return json({
    projects: projects.map((p) => ({
      ...p,
      needs_teacher: !!p.needs_teacher,
      members: byProject.get(p.id) || [],
    })),
  });
}

export async function onRequestPost({ request, env }) {
  if (!env.DB) return noDB();

  let body;
  try { body = await request.json(); } catch { return bad("Could not read the form."); }

  // A bot filling in every field trips this; a person never sees it.
  if (cleanText(body.website, 100)) return json({ ok: true, id: newId() });

  const organiser = cleanHandle(body.organiser);
  if (!organiser) return bad("That does not look like an Instagram handle.");

  const song = cleanText(body.song, 120);
  const artist = cleanText(body.artist, 120);
  if (!song || !artist) return bad("Please give the artist and the song.");

  const area = cleanText(body.area, 120);
  if (!area) return bad("Please say roughly where you want to rehearse.");

  const level = LEVELS.includes(body.level) ? body.level : "Any level";

  const size = Number(body.target_size);
  if (!Number.isInteger(size) || size < 2 || size > 30)
    return bad("A cover group is between 2 and 30 dancers.");

  const id = newId(), token = newToken();

  await env.DB.prepare(
    `INSERT INTO projects (id, song, artist, area, level, target_size, timing, notes,
                           organiser, needs_teacher, budget, created_at, status, owner_token)
     VALUES (?,?,?,?,?,?,?,?,?,?,?,?, 'open', ?)`
  ).bind(
    id, song, artist, area, level, size,
    cleanText(body.timing, 80), cleanText(body.notes, 400),
    organiser, body.needs_teacher ? 1 : 0, cleanText(body.budget, 80),
    nowISO(), token
  ).run();

  // The person who posts the project is its first dancer.
  await env.DB.prepare(
    `INSERT INTO members (project_id, handle, note, joined_at) VALUES (?,?,?,?)`
  ).bind(id, organiser, "organiser", nowISO()).run();

  return json({ ok: true, id, owner_token: token }, 201);
}
