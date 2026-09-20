// Helpers shared by the noticeboard endpoints.

export const json = (data, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });

export const bad = (message, status = 400) => json({ error: message }, status);

/** No database bound yet: say so plainly instead of throwing a 500. */
export const noDB = () =>
  json({ error: "The groups database is not connected yet.", code: "no_db" }, 503);

/** Instagram handles only: 1-30 of letters, digits, dot, underscore. */
export function cleanHandle(v) {
  const h = String(v || "").trim().replace(/^@+/, "").replace(/\/+$/, "");
  return /^[A-Za-z0-9._]{1,30}$/.test(h) ? h : null;
}

export function cleanText(v, max) {
  const t = String(v ?? "").replace(/\s+/g, " ").trim();
  return t.slice(0, max);
}

export const newId = () => crypto.randomUUID().slice(0, 8);
export const newToken = () => crypto.randomUUID().replace(/-/g, "");
export const nowISO = () => new Date().toISOString();
