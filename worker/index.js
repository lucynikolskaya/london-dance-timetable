// The site is a Worker that serves site/ as static assets. Anything that is not
// a file in site/ arrives here, which is how /api/* is reached.

const json = (data, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });

const bad = (message, status = 400) => json({ error: message }, status);
const noDB = () => json({ error: "The groups database is not connected yet.", code: "no_db" }, 503);

/** Instagram handles only: 1-30 of letters, digits, dot, underscore. */
function cleanHandle(v) {
  const h = String(v || "").trim().replace(/^@+/, "").replace(/\/+$/, "");
  return /^[A-Za-z0-9._]{1,30}$/.test(h) ? h : null;
}

function cleanText(v, max) {
  return String(v ?? "").replace(/\s+/g, " ").trim().slice(0, max);
}

const newId = () => crypto.randomUUID().slice(0, 8);
const newToken = () => crypto.randomUUID().replace(/-/g, "");
const nowISO = () => new Date().toISOString();

const LEVELS = ["Beginner", "Beg/Int", "Intermediate", "Any level"];
const KINDS = ["cover", "group"];

const memberCount = async (env, id) => {
  const r = await env.DB.prepare("SELECT COUNT(*) AS n FROM members WHERE project_id = ?").bind(id).first();
  return r ? r.n : 0;
};

const mayManage = (request, env, project, token) =>
  (!!token && token === project.owner_token) ||
  (!!env.ADMIN_KEY && request.headers.get("x-admin-key") === env.ADMIN_KEY);

async function listProjects(env) {
  const { results: projects } = await env.DB.prepare(
    `SELECT id, kind, song, artist, area, level, target_size, timing, notes,
            organiser, needs_teacher, budget, created_at, status
       FROM projects WHERE status IN ('open','full') ORDER BY created_at DESC LIMIT 200`
  ).all();

  const { results: members } = await env.DB.prepare(
    "SELECT project_id, handle, note FROM members ORDER BY joined_at"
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

async function createProject(request, env) {
  let body;
  try { body = await request.json(); } catch { return bad("Could not read the form."); }

  // A bot filling in every field trips this; a person never sees it.
  if (cleanText(body.website, 100)) return json({ ok: true, id: newId() });

  const organiser = cleanHandle(body.organiser);
  if (!organiser) return bad("That does not look like an Instagram handle.");

  const kind = KINDS.includes(body.kind) ? body.kind : "cover";
  const level = LEVELS.includes(body.level) ? body.level : "Any level";
  const notes = cleanText(body.notes, 400);

  // "song" carries the headline: the track for a cover, the group's name otherwise.
  const song = cleanText(body.song, 120);
  let artist = "", area = "", size = 0;

  if (kind === "cover") {
    artist = cleanText(body.artist, 120);
    if (!song || !artist) return bad("Please give the artist and the song.");

    area = cleanText(body.area, 120);
    if (!area) return bad("Please say roughly where you want to rehearse.");

    size = Number(body.target_size);
    if (!Number.isInteger(size) || size < 2 || size > 30)
      return bad("A cover group is between 2 and 30 dancers.");
  } else {
    if (!song) return bad("Please give the group a name.");
    if (!notes) return bad("Please say what the group is for.");
    area = cleanText(body.area, 120);          // size stays 0: a standing group never fills up
  }

  const id = newId(), token = newToken();

  await env.DB.prepare(
    `INSERT INTO projects (id, kind, song, artist, area, level, target_size, timing, notes,
                           organiser, needs_teacher, budget, created_at, status, owner_token)
     VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?, 'open', ?)`
  ).bind(
    id, kind, song, artist, area, level, size,
    cleanText(body.timing, 80), notes,
    organiser, body.needs_teacher ? 1 : 0, cleanText(body.budget, 80),
    nowISO(), token
  ).run();

  // The person who posts the project is its first dancer.
  await env.DB.prepare(
    "INSERT INTO members (project_id, handle, note, joined_at) VALUES (?,?,?,?)"
  ).bind(id, organiser, "organiser", nowISO()).run();

  return json({ ok: true, id, owner_token: token }, 201);
}

async function actOnProject(request, env, id) {
  let body;
  try { body = await request.json(); } catch { return bad("Could not read the form."); }

  const project = await env.DB.prepare("SELECT * FROM projects WHERE id = ?").bind(id).first();
  if (!project || project.status === "removed") return bad("That project is gone.", 404);

  const action = body.action;

  if (action === "join") {
    if (project.status !== "open") return bad("That project is not taking anyone new.", 409);

    const handle = cleanHandle(body.handle);
    if (!handle) return bad("That does not look like an Instagram handle.");

    const existing = await env.DB.prepare(
      "SELECT handle FROM members WHERE project_id = ? AND handle = ?"
    ).bind(id, handle).first();
    if (existing) return bad("You are already on this one.", 409);

    if (project.target_size > 0 && (await memberCount(env, id)) >= project.target_size)
      return bad("This group is already full.", 409);

    await env.DB.prepare(
      "INSERT INTO members (project_id, handle, note, joined_at) VALUES (?,?,?,?)"
    ).bind(id, handle, cleanText(body.note, 200), nowISO()).run();

    const n = await memberCount(env, id);
    const full = project.target_size > 0 && n >= project.target_size;
    if (full) await env.DB.prepare("UPDATE projects SET status='full' WHERE id=?").bind(id).run();

    return json({ ok: true, count: n, full });
  }

  if (action === "leave") {
    const handle = cleanHandle(body.handle);
    if (!handle) return bad("Which handle should come off?");
    if (handle === project.organiser)
      return bad("The organiser cannot leave. Close the project instead.", 409);

    await env.DB.prepare(
      "DELETE FROM members WHERE project_id = ? AND handle = ?"
    ).bind(id, handle).run();

    // Somebody left a full group, so it is open again.
    const n = await memberCount(env, id);
    if (project.status === "full" && project.target_size > 0 && n < project.target_size)
      await env.DB.prepare("UPDATE projects SET status='open' WHERE id=?").bind(id).run();

    return json({ ok: true, count: n });
  }

  if (action === "close" || action === "reopen") {
    if (!mayManage(request, env, project, body.owner_token))
      return bad("Only the person who posted this can change it.", 403);
    const status = action === "close" ? "done" : "open";
    await env.DB.prepare("UPDATE projects SET status=? WHERE id=?").bind(status, id).run();
    return json({ ok: true, status });
  }

  return bad("Unknown action.");
}

async function deleteProject(request, env, id) {
  const project = await env.DB.prepare("SELECT * FROM projects WHERE id = ?").bind(id).first();
  if (!project) return bad("That project is gone.", 404);

  let body = {};
  try { body = await request.json(); } catch { /* the site owner sends no body */ }

  if (!mayManage(request, env, project, body.owner_token))
    return bad("Only the person who posted this can remove it.", 403);

  await env.DB.prepare("DELETE FROM members WHERE project_id=?").bind(id).run();
  await env.DB.prepare("DELETE FROM projects WHERE id=?").bind(id).run();
  return json({ ok: true });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    // Everything that is not the cover-group API is a file in site/.
    if (!url.pathname.startsWith("/api/")) return env.ASSETS.fetch(request);

    if (!env.DB) return noDB();

    try {
      const method = request.method;

      if (url.pathname === "/api/projects") {
        if (method === "GET") return await listProjects(env);
        if (method === "POST") return await createProject(request, env);
        return bad("Method not allowed.", 405);
      }

      const m = url.pathname.match(/^\/api\/projects\/([A-Za-z0-9]{1,32})$/);
      if (m) {
        if (method === "POST") return await actOnProject(request, env, m[1]);
        if (method === "DELETE") return await deleteProject(request, env, m[1]);
        return bad("Method not allowed.", 405);
      }

      return bad("No such endpoint.", 404);
    } catch (e) {
      // A database error must not leak its message to the page.
      console.error("api error", url.pathname, e && e.message);
      return json({ error: "Something went wrong. Please try again." }, 500);
    }
  },
};
