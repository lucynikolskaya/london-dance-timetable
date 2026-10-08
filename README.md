# London Dance Timetable

One timetable for drop-in dance classes across London schools: Pineapple, Danceworks, The Manor / MVMT,
Base, XY Studio, Studio 808, K-pop in London, DGC and Lumix.

## How it works
- `scrapers/` — one module per booking platform (Mindbody, Lemonbar, bsport, Bookwhen). Standard library only.
- `build_table.py` — runs every scraper, applies the level/style groupings and teacher Instagram lookup,
  writes `data/classes.json` and the slim `site/classes.json` the website reads.
- `site/` — the website: `index.html` (the timetable), `groups.html` (the cover-group board),
  plus `classes.json`, `travel.json` (journey times by postcode district) and `logos/`.
- `worker/index.js` — the Cloudflare Worker. It serves `site/` as static assets and answers `/api/*`.
- `wrangler.jsonc` — the Worker's config: the assets directory and the D1 binding.
- `schema.sql` — the D1 tables behind the cover-group board.
- `.github/workflows/update.yml` — GitHub Actions: re-scrapes every 2 hours and commits the data.
  Cloudflare rebuilds the Worker on each commit, so the repository stays private.

## Editable data (hand-maintained)
- `data/level_groups.csv` and `data/style_groups.csv` — how each school's wording maps to the filter groups.
- `data/teacher_instagram.csv` — teacher name → Instagram URL.
- `data/teacher_overrides.csv` — teacher per class for schools that publish teachers only as images (K-pop in London).

## Run locally
```bash
python3 build_table.py          # rebuild data
python3 -m http.server 8765 -d site   # then open http://localhost:8765
```
`compute_travel.py` rebuilds `site/travel.json` (slow; only needed when venues change).

## Build diary
`blog/*.html` holds one source file per post: a `<!--meta -->` block, then the article's
HTML. `python3 build_blog.py` wraps each one in the site's chrome and writes
`site/blog/`, plus `posts.json`, which `build_seo.py` reads so the posts reach the sitemap.
Run it after editing a post; nothing else rebuilds it.

## Cover-group board
`site/groups.html` lets anyone post a song they want to learn and film, and anyone else join.
Contact happens on Instagram, so no accounts and no email addresses are stored.

| Route | Method | Does |
|---|---|---|
| `/api/projects` | GET | the open projects, with their members |
| `/api/projects` | POST | create one |
| `/api/projects/:id` | POST | `{action: join / leave / close / reopen}` |
| `/api/projects/:id` | DELETE | the poster, or the site owner |

The poster keeps a token in their own browser, which is what lets them remove their project.

## The admin key
One secret, `ADMIN_KEY`, set on the Worker in the Cloudflare dashboard under
**Settings → Variables and Secrets**. Cloudflare secrets are write-only: once saved the value
cannot be read back, only overwritten, so keep a copy somewhere you control. It unlocks three
things, each by visiting the page once with `?admin=THEKEY`, which stores the key in that
browser and wipes it from the address bar:

| Page | What it unlocks |
|---|---|
| `/groups` | a Remove button on every cover-group project |
| `/contact` | the messages people have left |
| `/stats` | the traffic counters |

Changing the key takes effect immediately, with no redeploy. The only side effect is that the
Dance Buddy rate limiter uses it to salt its visitor hashes, so the per-visitor hourly and daily
counters start from zero again.

If the D1 binding is ever missing, the endpoints answer 503 with `code: "no_db"` and the page
says the board is being set up, rather than breaking.
