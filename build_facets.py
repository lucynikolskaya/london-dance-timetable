"""Landing pages built from the timetable itself.

The site had five addresses, so there was nothing for "k-pop dance classes
London" to land on. This writes one page per style, per school and per level,
each carrying the real classes coming up in that slice, in the HTML, for
readers and crawlers alike.

Only slices with at least MIN_CLASSES get a page: a page with four classes on
it helps nobody and reads as filler.

These are rebuilt once a day, not on every refresh. A landing page being a few
hours behind costs nothing, while rewriting thirty-one files nine times a day
would add a few hundred megabytes to the repository every month.
"""
import collections, datetime, html, json, pathlib, re

SITE = "https://dancetimetable.com"
MIN_CLASSES = 12
DAYS = 7
STAMP = pathlib.Path("site/.facets-built")

SKIP_STYLES = {"Other", "World & Other", "Not dance"}


def _e(s):
    return html.escape(str(s or ""), quote=True)


def slug(s):
    s = s.lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def _day(iso):
    return datetime.date.fromisoformat(iso).strftime("%A, %-d %B")


def _price_range(rows):
    nums = []
    for r in rows:
        m = re.search(r"\d+(?:\.\d+)?", r.get("price") or "")
        if m:
            nums.append(float(m.group(0)))
    if not nums:
        return ""
    lo, hi = min(nums), max(nums)
    return f"£{lo:g}" if lo == hi else f"£{lo:g}–£{hi:g}"


PAGE = """<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{url}">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Anton&family=Archivo:wght@400;500;600;700&family=Barlow+Condensed:wght@500;600&display=swap">
<style>
:root{{color-scheme:light;
  --bg:#F2EFE4; --surface:#FBF9F2; --ink:#14140F; --muted:#6C6A5E; --line:#DED9C7;
  --bar:#141410; --bar-ink:#F6F4EA; --lime:#C8F24E;
  --display:"Anton","Arial Narrow",Impact,sans-serif;
  --cond:"Barlow Condensed","Arial Narrow",Arial,sans-serif;
  --body:"Archivo","Helvetica Neue",Arial,sans-serif;}}
*{{box-sizing:border-box}}
body{{background:var(--bg);color:var(--ink);font-family:var(--body);font-size:15px;line-height:1.5;margin:0}}
a{{color:inherit}}
.wrap{{max-width:960px;margin:0 auto;padding-inline:24px}}
@media (max-width:560px){{.wrap{{padding-inline:16px}}}}
.topbar{{background:var(--bar);color:var(--bar-ink)}}
.wordmark{{font-family:var(--display);font-size:23px;letter-spacing:.015em;text-transform:uppercase;
  text-decoration:none;line-height:1;display:inline-flex;align-items:center;gap:7px;padding-block:12px}}
.wordmark i{{width:9px;height:9px;border-radius:50%;background:var(--lime);display:inline-block}}
.tabs{{display:flex;gap:18px;font-size:13px;border-top:1px solid #2A2A22;overflow-x:auto;scrollbar-width:none}}
.tabs::-webkit-scrollbar{{display:none}}
.tabs a{{color:#9B998D;text-decoration:none;padding-block:10px;white-space:nowrap}}
.tabs a:hover{{color:var(--bar-ink)}}
h1{{font-family:var(--display);font-size:clamp(28px,5vw,44px);line-height:1.02;text-transform:uppercase;
  margin:26px 0 8px;text-wrap:balance}}
.lead{{font-size:16px;color:var(--muted);max-width:62ch;margin:0 0 6px}}
.cta{{display:inline-block;background:var(--bar);color:var(--lime);text-decoration:none;font-weight:700;
  padding:11px 19px;border-radius:8px;margin:16px 0 4px}}
h2{{font-family:var(--display);font-size:22px;text-transform:uppercase;margin:34px 0 10px}}
.day{{font-family:var(--cond);font-weight:600;font-size:15px;letter-spacing:.07em;text-transform:uppercase;
  color:var(--muted);margin:22px 0 0}}
.row{{display:grid;grid-template-columns:74px minmax(0,1fr) auto;gap:4px 14px;padding:12px 0;
  border-top:1px solid var(--line);align-items:start}}
.row .t{{font-family:var(--cond);font-weight:600;font-size:17px}}
.row .t small{{display:block;font-family:var(--body);font-weight:400;font-size:11px;color:var(--muted)}}
.row .n{{font-weight:700}}
.row .m{{color:var(--muted);font-size:13px}}
.row .p{{font-family:var(--cond);font-weight:600;font-size:16px;white-space:nowrap}}
@media (max-width:560px){{.row{{grid-template-columns:62px minmax(0,1fr) auto}}}}
.links{{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 0;padding:0;list-style:none}}
.links a{{display:inline-block;border:1px solid var(--line);background:var(--surface);border-radius:999px;
  padding:6px 13px;font-size:13.5px;text-decoration:none}}
.links a:hover{{border-color:var(--ink)}}
footer{{border-top:1px solid var(--line);margin-top:44px;padding:20px 0 40px;color:var(--muted);font-size:13px}}
</style>

<header class="topbar">
  <div class="wrap">
    <a class="wordmark" href="/">Dance Timetable<i></i></a>
    <nav class="tabs">
      <a href="/">All classes</a><a href="/groups.html">Groups</a><a href="/studios.html">Studios</a>
      <a href="/about.html">About</a><a href="/contact.html">Contact</a>
    </nav>
  </div>
</header>

<main class="wrap">
  <h1>{h1}</h1>
  <p class="lead">{lead}</p>
  <a class="cta" href="{filter_url}">Open this in the timetable &rarr;</a>

  <h2>Coming up</h2>
  {classes}

  {related}

  <footer>
    Every class here is read from the school&rsquo;s own booking page and refreshed through the day.
    Times and prices can change &mdash; the school&rsquo;s page is always the last word.
    <a href="/">See the full London timetable</a>.
  </footer>
</main>
{ld}
"""


def _room(school, venue):
    """What the venue adds beyond the school's own name.

    Pineapple writes "Pineapple Dance Studios - Studio 9", where the room is
    worth keeping; ARC writes "Arc Studio" against the school "ARC Dance
    Studio", which says nothing twice.
    """
    if not venue:
        return ""
    rest = re.sub(re.escape(school), "", venue, flags=re.I).strip(" \u2013\u2014-\u00b7")
    if rest == venue and slug(venue).split("-")[0] == slug(school).split("-")[0]:
        rest = " ".join(venue.split()[1:])          # same first word, drop it
    if slug(rest) in ("", "studio", "studios", "dance-studio", "dance-studios"):
        return ""
    return rest


def _rows_html(rows):
    out, day = [], None
    for r in rows:
        if r["date"] != day:
            day = r["date"]
            out.append(f'<p class="day">{_e(_day(day))}</p>')
        when = _e(r["start_time"]) + (f' &ndash; {_e(r["end_time"])}' if r.get("end_time") else "")
        mins = f'<small>{r["duration_min"]} min</small>' if r.get("duration_min") else ""
        school, venue = r.get("school") or "", r.get("venue") or ""
        venue = _room(school, venue)
        bits = [b for b in (r.get("teacher"), r.get("level_raw") or r.get("level_group"),
                            school, venue) if b]
        href = r.get("booking_url") or ""
        name = _e(r.get("class_name"))
        title = f'<a href="{_e(href)}" rel="nofollow noopener">{name}</a>' if href else name
        out.append(
            f'<div class="row"><div class="t">{when}{mins}</div>'
            f'<div><div class="n">{title}</div>'
            f'<div class="m">{" &middot; ".join(_e(b) for b in bits)}</div></div>'
            f'<div class="p">{_e(r.get("price"))}</div></div>')
    return "\n".join(out) or "<p>No classes in this slice at the moment.</p>"


def _ld(rows, name, url):
    ev = []
    for r in rows[:40]:
        item = {"@type": "Event", "name": r.get("class_name") or name,
                "startDate": f'{r["date"]}T{r["start_time"]}:00+01:00',
                "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
                "eventStatus": "https://schema.org/EventScheduled",
                "location": {"@type": "Place", "name": r.get("venue") or r.get("school"),
                             "address": {"@type": "PostalAddress",
                                         "streetAddress": r.get("address") or "",
                                         "postalCode": r.get("postcode") or "",
                                         "addressLocality": "London", "addressCountry": "GB"}},
                "organizer": {"@type": "Organization", "name": r.get("school")}}
        if r.get("end_time"):
            item["endDate"] = f'{r["date"]}T{r["end_time"]}:00+01:00'
        # Google asks for an image and a description on an Event. The cover photo
        # is the honest choice: a school's logo is a brand mark, not a picture of
        # the class. A class with no description of its own gets a plain factual
        # one rather than nothing.
        item["image"] = f"{SITE}/img/og-cover.jpg"
        d = re.sub(r"\s+", " ", (r.get("description") or "")).strip()
        if len(d) < 40:                     # "Level: Beginners" is not a description
            who = f" with {r['teacher']}" if r.get("teacher") else ""
            lvl = r.get("level_raw") or r.get("level_group") or ""
            d = (f"{r.get('class_name')}{who} at {r.get('school')}, London"
                 + (f". Level: {lvl}." if lvl else "."))
        item["description"] = d[:300]
        if r.get("teacher"):
            item["performer"] = {"@type": "Person", "name": r["teacher"]}
        if r.get("booking_url"):
            item["url"] = r["booking_url"]
        ev.append(item)
    doc = {"@context": "https://schema.org", "@type": "ItemList", "name": name, "url": url,
           "numberOfItems": len(rows),
           "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": e}
                               for i, e in enumerate(ev)]}
    return ('<script type="application/ld+json">'
            + json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "</script>")


def _related(title, items):
    if not items:
        return ""
    li = "".join(f'<a href="{_e(u)}">{_e(t)}</a>' for t, u in items)
    return f'<h2>{_e(title)}</h2>\n<ul class="links">{li}</ul>'


def _write(path, **kw):
    p = pathlib.Path("site") / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(PAGE.format(**kw), encoding="utf-8")
    return "/" + path[:-5] if path.endswith(".html") else "/" + path


def build(rows):
    """Write every page worth writing; return the URLs for the sitemap."""
    today = datetime.date.today()
    last = (today + datetime.timedelta(DAYS - 1)).isoformat()
    live = [r for r in rows
            if today.isoformat() <= r["date"] <= last
            and not r.get("cancelled") and r.get("audience") != "Kids/Teens"]
    live.sort(key=lambda r: (r["date"], r["start_time"]))

    by_style = collections.defaultdict(list)
    for r in live:
        for g in r.get("style_groups") or [r.get("style_group")]:
            if g and g not in SKIP_STYLES:
                by_style[g].append(r)
    by_school = collections.defaultdict(list)
    by_level = collections.defaultdict(list)
    for r in live:
        by_school[r["school"]].append(r)
        if r.get("level_group"):
            by_level[r["level_group"]].append(r)

    big_styles = {k: v for k, v in by_style.items() if len(v) >= MIN_CLASSES}
    style_links = sorted((k, f"/style/{slug(k)}") for k in big_styles)
    urls = []

    for name, rs in big_styles.items():
        schools = sorted({r["school"] for r in rs})
        url = f"{SITE}/style/{slug(name)}"
        lead = (f"{len(rs)} {name.lower()} classes across {len(schools)} London dance schools "
                f"over the next {DAYS} days, {_price_range(rs)} a class. "
                "Every one links straight through to the school&rsquo;s own booking page.")
        urls.append(_write(
            f"style/{slug(name)}.html",
            title=f"{name} classes in London — this week&rsquo;s timetable",
            desc=f"{len(rs)} {name.lower()} drop-in classes in London this week, from {len(schools)} schools.",
            url=url, h1=f"{name} classes in London", lead=lead,
            filter_url=f"/?style={_e(name)}", classes=_rows_html(rs),
            related=(_related("Schools teaching this", [(s, f"/school/{slug(s)}") for s in schools])
                     + _related("Other styles", [(t, u) for t, u in style_links if t != name])),
            ld=_ld(rs, f"{name} classes in London", url)))

    for name, rs in by_school.items():
        if len(rs) < MIN_CLASSES:
            continue
        styles = sorted({g for r in rs for g in (r.get("style_groups") or []) if g not in SKIP_STYLES})
        url = f"{SITE}/school/{slug(name)}"
        lead = (f"{len(rs)} drop-in classes at {name} over the next {DAYS} days, "
                f"{_price_range(rs)} a class. Read from their own booking page and refreshed "
                "through the day; booking happens with the school, not here.")
        urls.append(_write(
            f"school/{slug(name)}.html",
            title=f"{name} timetable — drop-in dance classes",
            desc=f"{len(rs)} drop-in classes at {name} this week, with times, teachers and prices.",
            url=url, h1=f"{name} timetable", lead=lead,
            filter_url=f"/?school={_e(name)}", classes=_rows_html(rs),
            related=_related("Styles taught here",
                             [(s, f"/style/{slug(s)}") for s in styles if s in big_styles]),
            ld=_ld(rs, f"{name} timetable", url)))

    for name, rs in by_level.items():
        if len(rs) < MIN_CLASSES:
            continue
        url = f"{SITE}/level/{slug(name)}"
        lead = (f"{len(rs)} {name.lower()} classes in London over the next {DAYS} days, "
                f"{_price_range(rs)} a class, across "
                f"{len({r['school'] for r in rs})} schools.")
        urls.append(_write(
            f"level/{slug(name)}.html",
            title=f"{name} dance classes in London",
            desc=f"{len(rs)} {name.lower()} dance classes in London this week.",
            url=url, h1=f"{name} dance classes in London", lead=lead,
            filter_url=f"/?level={_e(name)}", classes=_rows_html(rs),
            related=_related("By style", style_links),
            ld=_ld(rs, f"{name} dance classes in London", url)))

    STAMP.write_text(today.isoformat(), encoding="utf-8")
    return sorted(urls)


def due():
    """Once a day is enough for a landing page."""
    try:
        return STAMP.read_text(encoding="utf-8").strip() != datetime.date.today().isoformat()
    except FileNotFoundError:
        return True


def existing():
    out = []
    for d in ("style", "school", "level"):
        for p in sorted(pathlib.Path("site", d).glob("*.html")):
            out.append(f"/{d}/{p.stem}")
    return out
