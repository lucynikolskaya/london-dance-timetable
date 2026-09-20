// POST   /api/projects/:id  -> {action: join | leave | close | reopen}
// DELETE /api/projects/:id  -> the poster (owner_token) or the site owner (ADMIN_KEY)
import { json, bad, noDB, cleanHandle, cleanText, nowISO } from "../../_shared.js";

const isOwner = (req, env, project, token) =>
  (token && token === project.owner_token) ||
  (env.ADMIN_KEY && req.headers.get("x-admin-key") === env.ADMIN_KEY);

async function load(env, id) {
  return env.DB.prepare(`SELECT * FROM projects WHERE id = ?`).bind(id).first();
}

async function count(env, id) {
  const r = await env.DB.prepare(
    `SELECT COUNT(*) AS n FROM members WHERE project_id = ?`
  ).bind(id).first();
  return r ? r.n : 0;
}

export async function onRequestPost({ request, env, params }) {
  if (!env.DB) return noDB();

  let body;
  try { body = await request.json(); } catch { return bad("Could not read the form."); }

  const project = await load(env, params.id);
  if (!project || project.status === "removed") return bad("That project is gone.", 404);

  const action = body.action;

  if (action === "join") {
    if (project.status !== "open") return bad("That project is not taking anyone new.", 409);

    const handle = cleanHandle(body.handle);
    if (!handle) return bad("That does not look like an Instagram handle.");

    const existing = await env.DB.prepare(
      `SELECT handle FROM members WHERE project_id = ? AND handle = ?`
    ).bind(params.id, handle).first();
    if (existing) return bad("You are already on this one.", 409);

    if (await count(env, params.id) >= project.target_size)
      return bad("This group is already full.", 409);

    await env.DB.prepare(
      `INSERT INTO members (project_id, handle, note, joined_at) VALUES (?,?,?,?)`
    ).bind(params.id, handle, cleanText(body.note, 200), nowISO()).run();

    const n = await count(env, params.id);
    if (n >= project.target_size)
      await env.DB.prepare(`UPDATE projects SET status='full' WHERE id=?`).bind(params.id).run();

    return json({ ok: true, count: n, full: n >= project.target_size });
  }

  if (action === "leave") {
    const handle = cleanHandle(body.handle);
    if (!handle) return bad("Which handle should come off?");
    if (handle === project.organiser)
      return bad("The organiser cannot leave. Close the project instead.", 409);

    await env.DB.prepare(
      `DELETE FROM members WHERE project_id = ? AND handle = ?`
    ).bind(params.id, handle).run();

    // Somebody left a full group, so it is open again.
    const n = await count(env, params.id);
    if (project.status === "full" && n < project.target_size)
      await env.DB.prepare(`UPDATE projects SET status='open' WHERE id=?`).bind(params.id).run();

    return json({ ok: true, count: n });
  }

  if (action === "close" || action === "reopen") {
    if (!isOwner(request, env, project, body.owner_token))
      return bad("Only the person who posted this can change it.", 403);
    const status = action === "close" ? "done" : "open";
    await env.DB.prepare(`UPDATE projects SET status=? WHERE id=?`).bind(status, params.id).run();
    return json({ ok: true, status });
  }

  return bad("Unknown action.");
}

export async function onRequestDelete({ request, env, params }) {
  if (!env.DB) return noDB();

  const project = await load(env, params.id);
  if (!project) return bad("That project is gone.", 404);

  let body = {};
  try { body = await request.json(); } catch { /* an admin sends no body */ }

  if (!isOwner(request, env, project, body.owner_token))
    return bad("Only the person who posted this can remove it.", 403);

  await env.DB.prepare(`DELETE FROM members WHERE project_id=?`).bind(params.id).run();
  await env.DB.prepare(`DELETE FROM projects WHERE id=?`).bind(params.id).run();
  return json({ ok: true });
}
