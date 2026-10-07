"""Make the timetable readable without JavaScript.

The page fetches classes.json and draws the list in the browser. Googlebot
renders JavaScript eventually, but the crawlers behind AI answers — GPTBot,
ClaudeBot, PerplexityBot and the rest — read the HTML as served and run
nothing. Before this, all any of them saw was "Loading classes…": 909
characters and not one class.

So the build writes the next few days of classes straight into index.html,
between markers, and the page's own script replaces them the moment it runs.
The same classes, the same words — what a crawler reads is what a visitor
sees, which is the line that separates progressive enhancement from cloaking.

It also writes robots.txt and sitemap.xml, which the site did not have.
"""
import datetime, html, json, pathlib, re

import build_facets

SITE = "https://dancetimetable.com"
SSR_DAYS = 7          # days of classes written into the HTML. A week is what
                      # someone planning actually wants, and what a crawler
                      # gets to read.
SSR_MAX = 300         # a crawler needs a fair sample of the week, not every
                      # class in it; beyond this the page is weight, not content.
LD_EVENTS = 40        # classes described as schema.org Events. Counted from
                      # now rather than "today", or the markup empties out
                      # every evening once the day's classes have run.

# Without the extension, because that is where each one actually answers:
# /about.html redirects to /about, and a sitemap should name the destination,
# not the doorway.
PAGES = [("/", "1.0", "hourly"), ("/groups", "0.5", "daily"),
         ("/studios", "0.7", "weekly"), ("/about", "0.5", "monthly"),
         ("/contact", "0.3", "monthly")]


def _e(s):
    return html.escape(str(s or ""), quote=True)


def _between(text, marker, body):
    """Replace whatever sits between <!--marker--> and <!--/marker-->."""
    pat = re.compile(f"(<!--{marker}-->).*?(<!--/{marker}-->)", re.S)
    if not pat.search(text):
        raise SystemExit(f"index.html has no {marker} markers to fill")
    return pat.sub(lambda m: m.group(1) + body + m.group(2), text)


def _upcoming(rows, days):
    """What is still to come, not what the day happened to contain.

    Listing this morning's classes at nine in the evening is wrong for a reader
    and wrong for a search result. A class counts as still coming until it ends.
    """
    now = datetime.datetime.now()
    today = now.date().isoformat()
    hhmm = now.strftime("%H:%M")
    last = (now.date() + datetime.timedelta(days - 1)).isoformat()

    def ahead(r):
        if r["date"] != today:
            return today < r["date"] <= last
        return (r.get("end_time") or r["start_time"]) >= hhmm

    out = [r for r in rows
           if ahead(r) and not r.get("cancelled") and r.get("audience") != "Kids/Teens"]
    return sorted(out, key=lambda r: (r["date"], r["start_time"]))


def ssr_list(rows, total=None):
    """The class list as plain HTML, grouped by day."""
    out, day = [], None
    for r in rows:
        if r["date"] != day:
            day = r["date"]
            nice = datetime.date.fromisoformat(day).strftime("%A, %-d %B %Y")
            out.append(f'<h3 class="ssrday">{_e(nice)}</h3>')
        bits = [f'<b>{_e(r["start_time"])}</b>']
        if r.get("end_time"):
            bits.append(f'&ndash; {_e(r["end_time"])}')
        line = " ".join(bits)
        who = f' with {_e(r["teacher"])}' if r.get("teacher") else ""
        lvl = r.get("level_raw") or r.get("level_group") or ""
        meta = " &middot; ".join(filter(None, [
            _e(r.get("style_group")), _e(lvl), _e(r.get("school")),
            _e(r.get("venue")), _e(r.get("price"))]))
        href = r.get("booking_url") or ""
        name = _e(r.get("class_name"))
        title = (f'<a href="{_e(href)}" rel="nofollow noopener">{name}</a>'
                 if href else name)
        out.append(f'<p class="ssrrow">{line} &mdash; {title}{who}<br>'
                   f'<span>{meta}</span></p>')
    rest = (total or len(rows)) - len(rows)
    if rest > 0:
        out.append(f'<p class="ssrrow"><span>and {rest} more over the next {SSR_DAYS} days</span></p>')
    return "\n".join(out)


def ld_events(rows):
    """schema.org Events, so a search engine can show times and prices."""
    ev = []
    for r in rows:
        start = f'{r["date"]}T{r["start_time"]}:00+01:00'
        item = {
            "@type": "Event",
            "name": r.get("class_name") or "Dance class",
            "startDate": start,
            "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
            "eventStatus": "https://schema.org/EventScheduled",
            "location": {
                "@type": "Place",
                "name": r.get("venue") or r.get("school"),
                "address": {"@type": "PostalAddress",
                            "streetAddress": r.get("address") or "",
                            "postalCode": r.get("postcode") or "",
                            "addressLocality": "London",
                            "addressCountry": "GB"},
            },
            "organizer": {"@type": "Organization", "name": r.get("school")},
            "isAccessibleForFree": False,
        }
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
        item["description"] = d      # already an extract, see build_table.short_description
        if r.get("end_time"):
            item["endDate"] = f'{r["date"]}T{r["end_time"]}:00+01:00'
        if r.get("teacher"):
            item["performer"] = {"@type": "Person", "name": r["teacher"]}
        if r.get("booking_url"):
            item["url"] = r["booking_url"]
        money = re.search(r"\d+(?:\.\d+)?", r.get("price") or "")
        if money:
            item["offers"] = {"@type": "Offer", "price": money.group(0),
                              "priceCurrency": "GBP",
                              "availability": "https://schema.org/InStock",
                              "url": r.get("booking_url") or SITE}
        ev.append(item)
    return ev


def ld_block(rows, n_classes, n_schools):
    site = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebSite", "@id": f"{SITE}/#website", "url": SITE + "/",
             "name": "London Dance Timetable",
             "description": (f"{n_classes} drop-in dance classes from {n_schools} London "
                             "dance schools in one timetable, refreshed every two hours."),
             "inLanguage": "en-GB"},
            {"@type": "ItemList", "name": "Dance classes in London",
             "numberOfItems": len(rows),
             "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": e}
                                 for i, e in enumerate(ld_events(rows))]},
        ],
    }
    return ('<script type="application/ld+json">'
            + json.dumps(site, ensure_ascii=False, separators=(",", ":"))
            + "</script>")


def links_block(urls):
    """Links to every page built from the timetable.

    A page the site never links to is a page the site is not voting for; until
    now these existed only in the sitemap. They are useful to a reader too:
    seeing only heels classes took a trip into the filter panel.
    """
    groups = {"near": ("Dance classes by station", []), "style": ("By style", []),
              "level": ("By level", []), "school": ("By school", [])}
    for p in urls:
        if p["kind"] in groups:
            groups[p["kind"]][1].append((p["label"], p["url"]))
    out = []
    for kind in ("style", "level", "school", "near"):
        title, items = groups[kind]
        if not items:
            continue
        li = "".join(f'<li><a href="{_e(u)}">{_e(n)}</a></li>' for n, u in sorted(items))
        out.append(f"<section><h2>{_e(title)}</h2><ul>{li}</ul></section>")
    return "\n".join(out)


def robots():
    return f"""# Everything here is public and meant to be found, by search
# engines and by the crawlers behind AI answers alike.
User-agent: *
Allow: /
Disallow: /api/
Disallow: /stats

# One filter in the address is a page worth finding: /style/heels, /level/beginner,
# /school/pineapple. Combining them is useful to a person and worth a link they
# can send, but there are tens of thousands of combinations and every one is a
# near-copy of the others, so they stay out of the index.
Disallow: /style/*/
Disallow: /level/*/
Disallow: /school/*/
Disallow: /type/
Disallow: /teacher/
Disallow: /near/
Disallow: /near-me

Sitemap: {SITE}/sitemap.xml
"""


def blog_pages():
    """The diary posts, as build_blog.py last wrote them."""
    stamp = pathlib.Path("site/blog/posts.json")
    if not stamp.exists():
        return []
    posts = json.loads(stamp.read_text(encoding="utf-8"))
    return [("/blog/", "0.6", "weekly")] + [(p["url"], "0.7", "monthly") for p in posts]


def sitemap(extra=()):
    today = datetime.date.today().isoformat()
    # only the pages that exist as files belong in the sitemap
    entries = (list(PAGES) + blog_pages()
               + [(p["url"], "0.6", "daily") for p in extra if p.get("page")])
    body = "\n".join(
        f"  <url><loc>{SITE}{p}</loc><lastmod>{today}</lastmod>"
        f"<changefreq>{freq}</changefreq><priority>{pri}</priority></url>"
        for p, pri, freq in entries)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.w3.org/1999/sitemap/0.9">\n'
            f"{body}\n</urlset>\n").replace(
                "http://www.w3.org/1999/sitemap/0.9",
                "http://www.sitemaps.org/schemas/sitemap/0.9")


def run(dicts, n_schools, venues=None):
    site = pathlib.Path("site")
    ssr_rows = _upcoming(dicts, SSR_DAYS)
    ld_rows = ssr_rows[:LD_EVENTS]

    idx = site / "index.html"
    s = idx.read_text(encoding="utf-8")
    s = _between(s, "SSR", "\n" + ssr_list(ssr_rows[:SSR_MAX], len(ssr_rows)) + "\n")
    s = _between(s, "LD", "\n" + ld_block(ld_rows, len(dicts), n_schools) + "\n")
    idx.write_text(s, encoding="utf-8")

    # The landing pages are rebuilt once a day; the rest of the time the ones
    # already on disk are simply listed in the sitemap again.
    facets = build_facets.existing()
    rebuild = build_facets.due()

    s = idx.read_text(encoding="utf-8")
    idx.write_text(_between(s, "LINKS", "\n" + links_block(facets) + "\n"), encoding="utf-8")

    (site / "robots.txt").write_text(robots(), encoding="utf-8")
    # Built last, from an index.html that already carries the links, so every
    # landing page cross-links to all the others.
    if rebuild:
        facets = build_facets.build(dicts, venues)
        s = idx.read_text(encoding="utf-8")
        idx.write_text(_between(s, "LINKS", "\n" + links_block(facets) + "\n"), encoding="utf-8")
    pages = [p for p in facets if p.get("page")]
    built = (f"{len(pages)} landing pages {'rebuilt' if rebuild else 'left as they are'}, "
             f"{len(facets) - len(pages)} more slices linked")

    (site / "sitemap.xml").write_text(sitemap(facets), encoding="utf-8")

    print(f"seo: {len(ssr_rows)} classes written into index.html, "
          f"{len(ld_rows)} as schema.org Events, {built}, "
          f"sitemap has {len(PAGES) + len(pages)} urls")
