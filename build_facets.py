"""Landing pages built from the timetable page itself.

The site had five addresses, so "k-pop dance classes London" had nothing to
land on. There is now one page per style, per school and per level.

Each one *is* the timetable page, not a second design: the same markup, the
same script, the same behaviour, with its filter already chosen and its panel
already open, so a visitor lands on something they recognise and can carry on
using. What differs is the title, the description, the canonical link, the
classes written into the HTML for crawlers that run no scripts, and the
structured data.

Only slices with at least MIN_CLASSES get a page: a page with four classes on
it helps nobody and reads as filler.

They are rebuilt once a day. A landing page a few hours behind costs nothing,
while rewriting thirty files nine times a day would bloat the repository.
"""
import collections, datetime, html, json, pathlib, re
from zoneinfo import ZoneInfo

SITE = "https://dancetimetable.com"
MIN_CLASSES = 12
DAYS = 7
STAMP = pathlib.Path("site/.facets-built")
SKIP_STYLES = {"Other", "World & Other", "Not dance"}

# The address should read the way people say the name: /school/pineapple, not
# /school/pineapple-dance-studios. These are the same short names the timetable
# already shows in its filter.
SHORT = {"Pineapple Dance Studios": "Pineapple", "The Manor LDN": "The Manor",
         "MVMT (The Manor LDN)": "MVMT", "Base Dance Studios": "Base",
         "DGC Dance": "DGC",
         "Ventures Studio": "Ventures", "ARC Dance Studio": "ARC",
         "Studio 68 London": "Studio 68", "Playground London": "Playground"}

FACET_OF = {"style": "style_groups", "school": "school", "level": "level_groups",
            "near": "stations"}


VENUES = {}


def _pc(s):
    return (s or "").replace(" ", "").upper()


def _stations(r):
    """Every station the page itself would list for this class's venue."""
    v = VENUES.get(_pc(r.get("postcode"))) or {}
    return [s["name"] for s in (v.get("stations") or []) if s.get("name")]


def _e(s):
    return html.escape(str(s or ""), quote=True)


def slug(s):
    s = s.lower().replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def _between(text, marker, body):
    pat = re.compile(f"(<!--{marker}-->).*?(<!--/{marker}-->)", re.S)
    if not pat.search(text):
        raise SystemExit(f"index.html has no {marker} markers")
    return pat.sub(lambda m: m.group(1) + body + m.group(2), text)


def _price_range(rows):
    nums = [float(m.group(0)) for r in rows
            for m in [re.search(r"\d+(?:\.\d+)?", r.get("price") or "")] if m]
    if not nums:
        return ""
    lo, hi = min(nums), max(nums)
    return f"£{lo:g}" if lo == hi else f"£{lo:g}–£{hi:g}"


SSR_MAX = 120


def _ssr(rows, heading):
    """The same plain list the timetable writes for crawlers, narrowed to this slice."""
    shown, rest = rows[:SSR_MAX], max(0, len(rows) - SSR_MAX)
    out = [f'<h2 class="ssrday">{_e(heading)}</h2>']
    day = None
    for r in shown:
        if r["date"] != day:
            day = r["date"]
            nice = datetime.date.fromisoformat(day).strftime("%A, %-d %B %Y")
            out.append(f'<h3 class="ssrday">{_e(nice)}</h3>')
        when = _e(r["start_time"]) + (f' &ndash; {_e(r["end_time"])}' if r.get("end_time") else "")
        who = f' with {_e(r["teacher"])}' if r.get("teacher") else ""
        meta = " &middot; ".join(_e(x) for x in (
            r.get("style_group"), r.get("level_raw") or r.get("level_group"),
            r.get("school"), r.get("venue"), r.get("price")) if x)
        href, name = r.get("booking_url") or "", _e(r.get("class_name"))
        title = f'<a href="{_e(href)}" rel="nofollow noopener">{name}</a>' if href else name
        out.append(f'<p class="ssrrow">{when} &mdash; {title}{who}<br><span>{meta}</span></p>')
    if rest:
        out.append(f'<p class="ssrrow"><span>and {rest} more in the next {DAYS} days</span></p>')
    return "\n".join(out)


def _ld(rows, name, url):
    ev = []
    for r in rows[:40]:
        item = {"@type": "Event", "name": r.get("class_name") or name,
                "startDate": london_iso(r["date"], r["start_time"]),
                "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
                "eventStatus": "https://schema.org/EventScheduled",
                "image": f"{SITE}/img/og-cover.jpg",
                "location": {"@type": "Place", "name": r.get("venue") or r.get("school"),
                             "address": {"@type": "PostalAddress",
                                         "streetAddress": r.get("address") or "",
                                         "postalCode": r.get("postcode") or "",
                                         "addressLocality": "London", "addressCountry": "GB"}},
                "organizer": {"@type": "Organization", "name": r.get("school")}}
        if r.get("end_time"):
            item["endDate"] = london_iso(r["date"], r["end_time"])
        d = re.sub(r"\s+", " ", (r.get("description") or "")).strip()
        if len(d) < 40:
            who = f" with {r['teacher']}" if r.get("teacher") else ""
            lvl = r.get("level_raw") or r.get("level_group") or ""
            d = (f"{r.get('class_name')}{who} at {r.get('school')}, London"
                 + (f". Level: {lvl}." if lvl else "."))
        item["description"] = d[:300]
        if r.get("teacher"):
            item["performer"] = {"@type": "Person", "name": r["teacher"]}
        money = re.search(r"\d+(?:\.\d+)?", r.get("price") or "")
        if money:
            item["offers"] = {"@type": "Offer", "price": money.group(0), "priceCurrency": "GBP",
                              "availability": "https://schema.org/InStock",
                              "url": r.get("booking_url") or SITE}
        if r.get("booking_url"):
            item["url"] = r["booking_url"]
        ev.append(item)
    doc = {"@context": "https://schema.org", "@type": "ItemList", "name": name, "url": url,
           "numberOfItems": len(rows),
           "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": e}
                               for i, e in enumerate(ev)]}
    return ('<script type="application/ld+json">'
            + json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "</script>")


LONDON = ZoneInfo("Europe/London")


def london_iso(date, hhmm):
    """A class time with the offset London actually has on that day.

    The offset was written out as +01:00, which is right from late March to late
    October and an hour wrong for the rest of the year: after the clocks went
    back, every event in the markup started an hour early.
    """
    return datetime.datetime.fromisoformat(f"{date}T{hhmm}:00").replace(tzinfo=LONDON).isoformat()

def _page(template, *, path, title, desc, facet, value, ssr, ld, heading):
    url = f"{SITE}/{path[:-5]}"
    s = template
    s = re.sub(r"<title>.*?</title>", f"<title>{_e(title)}</title>", s, count=1, flags=re.S)
    s = re.sub(r'<meta name="description" content="[^"]*">',
               f'<meta name="description" content="{_e(desc)}">', s, count=1)
    s = re.sub(r'<link rel="canonical" href="[^"]*">',
               f'<link rel="canonical" href="{_e(url)}">', s, count=1)
    # All of these pages used to say "Find your dance class", the front page's
    # heading, under forty-five different titles.
    s, n = re.subn(r"<h1>.*?</h1>", f'<h1 class="long">{_e(heading)}</h1>', s, count=1, flags=re.S)
    if n != 1:
        raise SystemExit("index.html has no <h1> for the landing pages to replace")
    s = re.sub(r'<meta property="og:title" content="[^"]*">',
               f'<meta property="og:title" content="{_e(title)}">', s, count=1)
    s = re.sub(r'<meta property="og:description" content="[^"]*">',
               f'<meta property="og:description" content="{_e(desc)}">', s, count=1)
    s = re.sub(r'<meta property="og:url" content="[^"]*">',
               f'<meta property="og:url" content="{_e(url)}">', s, count=1)
    # The page sits a folder deep while every asset it asks for is written
    # relative to the site root, so it has to be told where the root is.
    preset = ('\n<base href="/">\n<script>window.PRESET='
              + json.dumps({"facet": facet, "value": value}, ensure_ascii=False)
              + ";</script>\n")
    s = _between(s, "PRESET", preset)
    s = _between(s, "PROMO", "")          # the workshop banner is the front page's alone
    s = _between(s, "SSR", "\n" + ssr + "\n")
    s = _between(s, "LD", "\n" + ld + "\n")
    p = pathlib.Path("site") / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s, encoding="utf-8")
    return "/" + path[:-5]


def build(rows, venues=None):
    global VENUES
    VENUES = venues or {}
    now = datetime.datetime.now()
    today, hhmm = now.date().isoformat(), now.strftime("%H:%M")
    last = (now.date() + datetime.timedelta(DAYS - 1)).isoformat()

    def ahead(r):
        if r["date"] != today:
            return today < r["date"] <= last
        return (r.get("end_time") or r["start_time"]) >= hhmm

    live = sorted((r for r in rows if ahead(r) and not r.get("cancelled")
                   and r.get("audience") != "Kids/Teens"),
                  key=lambda r: (r["date"], r["start_time"]))

    groups = {"style": collections.defaultdict(list),
              "school": collections.defaultdict(list),
              "level": collections.defaultdict(list),
              "near": collections.defaultdict(list)}
    for r in live:
        for g in r.get("style_groups") or [r.get("style_group")]:
            if g and g not in SKIP_STYLES:
                groups["style"][g].append(r)
        groups["school"][r["school"]].append(r)
        for g in r.get("level_groups") or [r.get("level_group")]:
            if g:
                groups["level"][g].append(r)
        for st in _stations(r):
            groups["near"][st].append(r)

    template = pathlib.Path("site/index.html").read_text(encoding="utf-8")
    urls = []
    for kind, buckets in groups.items():
        for name, rs in buckets.items():
            sl = slug(SHORT.get(name, name)) if kind == "school" else slug(name)
            label = SHORT.get(name, name) if kind == "school" else name
            # Every slice gets a link, because a list of schools missing four of
            # them looks broken. Only the substantial ones get a page of their
            # own and a place in the sitemap; the rest are the timetable with
            # that filter on, which the worker serves from the same address.
            if len(rs) < MIN_CLASSES:
                urls.append({"url": f"/{kind}/{sl}", "label": label,
                             "kind": kind, "page": False})
                continue
            path = f"{kind}/{sl}.html"
            url = f"{SITE}/{kind}/{sl}"
            schools = len({r["school"] for r in rs})
            price = _price_range(rs)
            if kind == "style":
                title = f"{name} classes in London — this week’s timetable"
                desc = (f"{len(rs)} {name.lower()} drop-in classes across {schools} London dance "
                        f"schools over the next {DAYS} days, {price} a class.")
                heading = f"{name} classes in London"
            elif kind == "school":
                title = f"{name} timetable — drop-in dance classes in London"
                desc = (f"{len(rs)} drop-in classes at {name} over the next {DAYS} days, "
                        f"{price} a class, with times, teachers and prices.")
                heading = f"{name} timetable"
            elif kind == "near":
                title = f"Dance classes near {name} — this week’s timetable"
                desc = (f"{len(rs)} drop-in dance classes a short walk from {name}, over the "
                        f"next {DAYS} days, {price} a class, across {schools} schools.")
                heading = f"Dance classes near {name}"
            else:
                title = f"{name} dance classes in London — this week’s timetable"
                desc = (f"{len(rs)} {name.lower()} dance classes across {schools} London schools "
                        f"over the next {DAYS} days, {price} a class.")
                heading = f"{name} dance classes in London"
            u = _page(template, path=path, title=title, desc=desc,
                      facet=FACET_OF[kind], value=name, heading=heading,
                      ssr=_ssr(rs, heading), ld=_ld(rs, heading, url))
            urls.append({"url": u, "label": label, "kind": kind, "page": True})

    # A slice that has dropped below the threshold since the last build still
    # has its page on disk, out of the sitemap and slowly going stale.
    keep = {p["url"] for p in urls if p.get("page")}
    for kind in FACET_OF:
        for old_page in pathlib.Path("site", kind).glob("*.html"):
            if f"/{kind}/{old_page.stem}" not in keep:
                old_page.unlink()

    urls.sort(key=lambda p: p["url"])
    STAMP.write_text(json.dumps({"date": now.date().isoformat(), "pages": urls},
                                ensure_ascii=False), encoding="utf-8")
    return urls


def _stamp():
    try:
        return json.loads(STAMP.read_text(encoding="utf-8"))
    except Exception:
        return {}


def due():
    return _stamp().get("date") != datetime.date.today().isoformat()


def existing():
    """The pages already on disk, for the runs that do not rebuild them.

    Their real names come from the stamp the last build left, so a link can say
    "Afro, Dancehall & Twerk" rather than what is left after slugging it. The
    folders come from FACET_OF rather than a list of their own: when stations
    were added, a hand-written list here quietly dropped eighteen pages out of
    the sitemap while the files sat on disk.
    """
    known = {p["url"]: p for p in _stamp().get("pages", [])}
    out = [p for p in known.values() if not p.get("page")]   # the linked-only ones
    for kind in FACET_OF:
        for p in sorted(pathlib.Path("site", kind).glob("*.html")):
            u = f"/{kind}/{p.stem}"
            out.append(known.get(u) or {"url": u, "kind": kind, "page": True,
                                        "label": p.stem.replace("-", " ").title()})
    out.sort(key=lambda p: p["url"])
    return out
