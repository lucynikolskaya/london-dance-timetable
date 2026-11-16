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

/** Tells the two failures apart: no key configured at all, or the wrong key.
    Worth separating, because "not for you" sent Lucy hunting for a key that was
    never there. It admits only whether the site has an admin key, which is not
    a secret, and never anything about the key itself. */
function adminGate(request, env) {
  if (!env.ADMIN_KEY)
    return json({ error: "No admin key is set on this Worker. Add ADMIN_KEY as a Secret in "
                       + "Cloudflare under Settings \u2192 Variables and Secrets.",
                  code: "no_admin_key" }, 503);
  if (request.headers.get("x-admin-key") !== env.ADMIN_KEY)
    return bad("Not for you.", 403);
  return null;
}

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

/* ---- Dance Buddy ------------------------------------------------------
   The page talks to Claude through here, so the API key stays on the server.
   The model, its token ceiling and the request limits are all fixed here and
   cannot be raised by the page, or this would be an open proxy on Lucy's bill. */

const BUDDY_MODEL = "claude-haiku-4-5-20251001";
const BUDDY_MAX_TOKENS = 600;   // the answer is a short line plus at most six bullets
// Per visitor, and for the whole site in a day. Set for a site expecting a
// couple of questions a day, with room for one curious visitor to explore
// without using up everyone else's budget. Raise them when traffic arrives.
const LIMITS = { hour: 8, day: 20, globalDay: 100 };

async function hashIP(ip, salt) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(salt + "|" + ip));
  return [...new Uint8Array(buf)].slice(0, 10).map(b => b.toString(16).padStart(2, "0")).join("");
}

/** Adds one to a counter and says whether it went over. Never throws. */
async function bump(env, key, cap) {
  try {
    await env.DB.prepare(
      `INSERT INTO rate (k, n, seen_at) VALUES (?1, 1, ?2)
       ON CONFLICT(k) DO UPDATE SET n = n + 1, seen_at = ?2`
    ).bind(key, nowISO()).run();
    const row = await env.DB.prepare("SELECT n FROM rate WHERE k = ?").bind(key).first();
    return !row || row.n <= cap;
  } catch {
    return true;                       // a counter problem must not take the assistant down
  }
}

async function danceBuddy(request, env) {
  if (!env.ANTHROPIC_API_KEY)
    return json({ error: "Dance Buddy is not switched on yet.", code: "no_key" }, 503);

  let body;
  try { body = await request.json(); } catch { return bad("Could not read that."); }

  const messages = Array.isArray(body.messages) ? body.messages : null;
  if (!messages || !messages.length) return bad("Nothing to send.");
  if (messages.length > 24) return bad("That conversation is too long. Start a new one.");

  const system = typeof body.system === "string" ? body.system.slice(0, 12000) : "";
  const tools = Array.isArray(body.tools) ? body.tools.slice(0, 6) : [];

  const wire = JSON.stringify({ messages, tools });
  if (wire.length > 180000) return bad("That got too big. Start a new question.");

  // Per visitor, then for the site as a whole.
  const ip = request.headers.get("cf-connecting-ip") || "anon";
  const id = await hashIP(ip, env.ADMIN_KEY || "ldt");
  const now = new Date().toISOString();
  const day = now.slice(0, 10), hour = now.slice(0, 13);

  if (!(await bump(env, `${id}:${hour}`, LIMITS.hour)))
    return json({ error: "That is a lot of questions in one hour. Try again a bit later.", code: "rate_limited" }, 429);
  if (!(await bump(env, `${id}:${day}`, LIMITS.day)))
    return json({ error: "You have reached today's limit for Dance Buddy. It resets tomorrow.", code: "rate_limited" }, 429);
  if (!(await bump(env, `global:${day}`, LIMITS.globalDay)))
    return json({ error: "Dance Buddy has answered all it can today. It resets tomorrow, and the timetable itself works as usual.", code: "rate_limited" }, 429);

  let res;
  try {
    res = await fetch("https://api.anthropic.com/v1/messages", {
      method: "POST",
      headers: {
        "content-type": "application/json",
        "x-api-key": env.ANTHROPIC_API_KEY,
        "anthropic-version": "2023-06-01",
      },
      body: JSON.stringify({
        model: BUDDY_MODEL,
        max_tokens: BUDDY_MAX_TOKENS,
        ...(system ? { system } : {}),
        ...(tools.length ? { tools } : {}),
        messages,
      }),
    });
  } catch (e) {
    return json({ error: "Could not reach Claude. Please try again.", code: "upstream_error" }, 502);
  }

  const data = await res.json().catch(() => null);
  if (!res.ok || !data) {
    console.error("buddy upstream", res.status, data && data.error && data.error.message);
    const code = res.status === 429 ? "rate_limited" : "upstream_error";
    return json({ error: "Claude is not answering just now. Please try again.", code }, res.status === 429 ? 429 : 502);
  }

  // Only what the page needs; the rest of the upstream reply stays here.
  return json({ content: data.content || [], stop_reason: data.stop_reason });
}

/* ---- contact form ----------------------------------------------------
   Messages land in the database rather than an inbox, because the project has
   no mail server yet. Lucy reads them on the contact page with the admin key. */

const SUBJECTS = ["correction", "removal", "school", "other"];

async function postMessage(request, env) {
  let body;
  try { body = await request.json(); } catch { return bad("Could not read the form."); }

  if (cleanText(body.website, 100)) return json({ ok: true });   // a bot filled the hidden field

  const name = cleanText(body.name, 80);
  const email = cleanText(body.email, 160);
  const text = cleanText(body.body, 4000);
  const subject = SUBJECTS.includes(body.subject) ? body.subject : "other";

  if (!name) return bad("Please give a name we can reply to.");
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/.test(email)) return bad("That email address does not look right.");
  if (text.length < 10) return bad("Please say a little more, so the message is worth answering.");

  const ip = request.headers.get("cf-connecting-ip") || "anon";
  const id = await hashIP(ip, env.ADMIN_KEY || "ldt");
  const day = nowISO().slice(0, 10);
  if (!(await bump(env, `msg:${id}:${day}`, 5)))
    return json({ error: "You have sent a few messages today already. Email instead if it is urgent.", code: "rate_limited" }, 429);

  await env.DB.prepare(
    `INSERT INTO messages (id, name, email, subject, body, created_at) VALUES (?,?,?,?,?,?)`
  ).bind(newId() + newId().slice(0, 4), name, email, subject, text, nowISO()).run();

  return json({ ok: true }, 201);
}

async function listMessages(request, env) {
  const no = adminGate(request, env);
  if (no) return no;
  const { results } = await env.DB.prepare(
    `SELECT id, name, email, subject, body, created_at, handled
       FROM messages ORDER BY created_at DESC LIMIT 200`
  ).all();
  return json({ messages: results });
}

const CANONICAL_HOST = "dancetimetable.com";

const FILTER_PATH = /^\/(style|level|school|type|teacher|near|near-me)(\/|$)/;

/* ---- how busy the site is ---------------------------------------------
   Deliberately not analytics in the usual sense. Nothing identifies a person:
   no IP, no hash of an IP, no cookie, no id. Three counters per hour, and that
   is the whole of it, so "I collect nothing" on the about page stays true.

   The useful one is "app". classes.json is not linked from anywhere; the page
   fetches it with JavaScript on every load, so a crawler that only reads HTML
   never asks for it. Pages served against classes.json fetched is therefore a
   fair read on how much of the traffic is actually somebody looking. */

const BOT_UA = /bot|crawl|spider|slurp|facebookexternalhit|embedly|preview|monitor|uptime|headless|python-requests|curl|wget|scrapy|axios|go-http|java\/|okhttp/i;
const NOT_A_PAGE = /\.(?:json|png|jpe?g|webp|svg|ico|css|js|txt|xml|woff2?|map)$/i;

function londonParts(d = new Date()) {
  const f = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Europe/London", year: "numeric", month: "2-digit",
    day: "2-digit", hour: "2-digit", hour12: false,
  }).formatToParts(d).reduce((a, p) => (a[p.type] = p.value, a), {});
  return { day: `${f.year}-${f.month}-${f.day}`, hour: Number(f.hour) % 24 };
}

/** Which counter, if any, this request belongs in. */
function metricFor(url, ua) {
  if (url.pathname.startsWith("/api/")) return null;
  // Googlebot renders pages, so it asks for classes.json like a browser does.
  // Anything that names itself a crawler counts as one wherever it turns up.
  const bot = BOT_UA.test(ua);
  if (url.pathname === "/classes.json") return bot ? "bot" : "app";
  if (NOT_A_PAGE.test(url.pathname)) return null;      // a logo is not a visit
  return bot ? "bot" : "views";
}

async function countHit(env, url, ua) {
  const metric = metricFor(url, ua);
  if (!metric || !env.DB) return;
  const { day, hour } = londonParts();
  try {
    await env.DB.prepare(
      `INSERT INTO traffic (day, hour, metric, n) VALUES (?1, ?2, ?3, 1)
       ON CONFLICT(day, hour, metric) DO UPDATE SET n = n + 1`
    ).bind(day, hour, metric).run();
  } catch (e) {
    // The table is created by schema.sql; if it is not there yet, make it and
    // let the next request do the counting. Never fail a page over a counter.
    try {
      await env.DB.prepare(
        `CREATE TABLE IF NOT EXISTS traffic (day TEXT NOT NULL, hour INTEGER NOT NULL,
         metric TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (day, hour, metric))`
      ).run();
    } catch (e2) { /* nothing here is worth breaking the site for */ }
  }
}

async function listTraffic(request, env) {
  const no = adminGate(request, env);
  if (no) return no;
  const { results } = await env.DB.prepare(
    `SELECT day, hour, metric, n FROM traffic ORDER BY day DESC, hour DESC LIMIT 2000`
  ).all();
  const byDay = {};
  for (const r of results) {
    const d = (byDay[r.day] ||= { day: r.day, views: 0, app: 0, bot: 0, hours: {} });
    d[r.metric] = (d[r.metric] || 0) + r.n;
    (d.hours[r.hour] ||= { views: 0, app: 0, bot: 0 })[r.metric] += r.n;
  }
  return json({ days: Object.values(byDay) });
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);

    // One page, one address. http://, www. and http://www. all answered 200
    // with the same content, so Google held several copies of the site and
    // split the signals between them; it started showing /about for queries
    // the front page should win. Everything now lands on the canonical host
    // over https, permanently, before anything else runs.
    if (url.hostname !== CANONICAL_HOST || url.protocol !== "https:") {
      url.hostname = CANONICAL_HOST;
      url.protocol = "https:";
      url.port = "";
      return Response.redirect(url.toString(), 301);
    }

    // counted after the response goes out, so it costs the reader nothing
    ctx && ctx.waitUntil && ctx.waitUntil(countHit(env, url, request.headers.get("user-agent") || ""));

    // The timetable gets an address of its own, like every other tab, while the
    // bare domain keeps serving it for anyone who just types the name.
    if (url.pathname === "/timetable" || url.pathname === "/timetable/") {
      return env.ASSETS.fetch(new Request(new URL("/", url), request));
    }

    // Filters live in the address: /style/heels, /level/beginner, and combinations
    // of them. The single ones are real files, built nightly. A combination is
    // not, so the timetable itself answers and reads the filters off the path.
    if (FILTER_PATH.test(url.pathname)) {
      const hit = await env.ASSETS.fetch(request);
      if (hit.status !== 404) return hit;
      // No page was built for this address: a combination of filters, a slice
      // too thin to earn one, or a slug that never existed. A person still gets
      // the timetable, which reads the filters off the path. A crawler is told
      // not to index it, or /style/anything-at-all is a copy of the front page.
      const app = await env.ASSETS.fetch(new Request(new URL("/", url), request));
      const out = new Response(app.body, app);
      out.headers.set("X-Robots-Tag", "noindex, follow");
      return out;
    }

    // Everything that is not the cover-group API is a file in site/.
    if (!url.pathname.startsWith("/api/")) return env.ASSETS.fetch(request);

    // Dance Buddy needs no database, so it is reachable even if D1 is not bound.
    if (!env.DB && url.pathname !== "/api/buddy") return noDB();

    try {
      const method = request.method;

      if (url.pathname === "/api/contact") {
        if (method === "POST") return await postMessage(request, env);
        if (method === "GET") return await listMessages(request, env);
        return bad("Method not allowed.", 405);
      }

      if (url.pathname === "/api/stats") {
        if (method !== "GET") return bad("Method not allowed.", 405);
        return await listTraffic(request, env);
      }

      if (url.pathname === "/api/buddy") {
        if (method !== "POST") return bad("Method not allowed.", 405);
        return await danceBuddy(request, env);
      }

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
