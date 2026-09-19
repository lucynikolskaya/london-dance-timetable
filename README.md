# London Dance Timetable

One timetable for drop-in dance classes across London schools: Pineapple, Danceworks, The Manor / MVMT,
Base, XY Studio, Studio 808, K-pop in London, DGC and Lumix.

## How it works
- `scrapers/` — one module per booking platform (Mindbody, Lemonbar, bsport, Bookwhen). Standard library only.
- `build_table.py` — runs every scraper, applies the level/style groupings and teacher Instagram lookup,
  writes `data/classes.json` and the slim `site/classes.json` the website reads.
- `site/` — the website: `index.html` plus `classes.json`, `travel.json` (journey times by postcode district) and `logos/`.
- `.github/workflows/update.yml` — GitHub Actions: re-scrapes every 2 hours and publishes `site/` to GitHub Pages.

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
