"""Bookwhen public schedule pages. One scraper, per-school title rules."""
import re, datetime, html, concurrent.futures as cf
from .common import ClassRow, http_get, clean, nearest_stations, postcode_from, LEVEL_RE

def _list_events(slug, horizon):
    """Event codes from the first page plus paginated 'more rows' until past the horizon."""
    page = http_get(f"https://bookwhen.com/{slug}")
    evs = list(dict.fromkeys(re.findall(r'data-event="(ev-[^"]+)"', page)))
    m = re.search(r'data-options="([^"]*)"', page)
    cal = re.search(r'&quot;calendar&quot;:&quot;([a-z0-9]+)&quot;', m.group(0)) if m else None
    offset = 20
    for _ in range(10):
        if not evs or not cal: break
        last_date = datetime.datetime.strptime(evs[-1].split("-")[-1][:8], "%Y%m%d").date()
        if last_date > horizon: break
        more = http_get(f"https://bookwhen.com/{slug}/calendar_items?offset={offset}&row_count=20&limit=20&calendar={cal.group(1)}&context=api",
                        {"Accept": "text/javascript", "X-Requested-With": "XMLHttpRequest"})
        new = [e for e in re.findall(r'data-event=\\?"(ev-[^"\\]+)', more) if e not in evs]
        if not new: break
        evs += new; offset += 20
    return evs

def _teacher_tags(slug, param, marker, endmark):
    """Schools like DGC ('Filter by Instructor') and Lumix ('TEACHERS') tag each event with the teacher.
    Read the teacher buttons from the page, then load the page filtered by each tag to learn which events carry it."""
    import urllib.parse
    s = html.unescape(http_get(f"https://bookwhen.com/{slug}"))
    i = s.find(marker)
    if i < 0: return {}
    j = s.find(endmark, i + len(marker)); block = s[i:j if j > 0 else i + 3000]
    names = re.findall(rf'href="[^"]*\?{param}=([^"]+)"[^>]*>([^<]+)</a>', block)
    mapping = {}
    for v, t in names:
        t = re.sub(r"[^\w\s'-]", "", html.unescape(t)).strip()
        if not t or t.lower() == "all instructors" or v == "Class": continue
        page = http_get(f"https://bookwhen.com/{slug}?{param}={urllib.parse.quote_plus(urllib.parse.unquote_plus(v))}")
        for e in re.findall(r'data-event="(ev-[^"]+)"', page):
            mapping.setdefault(e, []).append(t)
    return {e: ", ".join(dict.fromkeys(v)) for e, v in mapping.items()}

def _event(slug, ev):
    s = http_get(f"https://bookwhen.com/{slug}/e/{ev}")
    t = re.sub(r"<script.*?</script>|<style.*?</style>|<nav.*?</nav>|<footer.*?</footer>", "", s, flags=re.S)
    t = re.sub(r"<[^>]+>", " | ", t); t = re.sub(r"(\s*\|\s*)+", " | ", html.unescape(t))
    h1 = re.search(r'class="event_title[^"]*"[^>]*>(.*?)</', s, re.S) or re.search(r"<h1[^>]*>(.*?)</h1>", s, re.S)
    title = clean(h1.group(1)) if h1 else ""
    m = re.search(r"\| ([A-Z][a-z]+day, \d+ \w+ '\d\d) \| ([^|]+?) \| [A-Z]{3,4} \| ([^|]+?) \|", t)
    when, timespan, location = (m.group(1), m.group(2).strip(), m.group(3).strip()) if m else ("", "", "")
    prices = re.findall(r"\| £ \| ([\d.]+) \| (?:\(inc\. VAT\) \| )?Add to basket", t)
    passes = re.findall(r"\| ([^|]*Pass[^|]*) \| £ \| ([\d.]+) / (\d+) uses", t)
    desc = ""
    dm = re.search(r"\| Details \| (.*?) \| Tickets", t)
    if dm: desc = dm.group(1).strip(" |")[:600]
    # Bookwhen names whoever leads the class in its own field, under the title:
    # <div class="... event_header_leaders">with <a ...>Chaerin Kim</a></div>.
    # It is the same markup for every school on the platform, and far more
    # reliable than digging the name out of a class title.
    lm = re.search(r'event_header_leaders[^>]*>(.*?)</div>', s, re.S)
    leaders = ""
    if lm:
        names = re.findall(r'<a[^>]*>(.*?)</a>', lm.group(1), re.S) or [lm.group(1)]
        leaders = ", ".join(dict.fromkeys(
            n for n in (clean(re.sub(r"^\s*with\s+", "", html.unescape(x), flags=re.I)) for x in names) if n))
    return dict(code=ev, title=title, when=when, timespan=timespan, location=location, prices=prices, passes=passes,
                description=desc, leaders=leaders, url=f"https://bookwhen.com/{slug}/e/{ev}")

def _parse_time(span):
    def one(x):
        x = x.strip().lower().replace(".", "")
        m = re.match(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)", x)
        if not m: return None
        h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
        if ap == "pm" and h != 12: h += 12
        if ap == "am" and h == 12: h = 0
        return h, mi
    parts = re.split(r"\s*[–-]\s*", span)
    if len(parts) != 2: return "", "", 0
    a, b = one(parts[0]), one(parts[1])
    if not a or not b: return "", "", 0
    dur = (b[0] * 60 + b[1]) - (a[0] * 60 + a[1])
    return f"{a[0]:02d}:{a[1]:02d}", f"{b[0]:02d}:{b[1]:02d}", dur

def _title_level(title):
    """Level in (...) or [...] or 【...】 brackets, else anywhere in the title."""
    for br in re.findall(r"[\(\[【]([^\)\]】]{2,40})[\)\]】]", title):
        lm = LEVEL_RE.search(br)
        if lm and len(br) < 30: return lm.group(0)
    lm = LEVEL_RE.search(title)
    return lm.group(0) if lm else ""

def _strip_brackets(title):
    return clean(re.sub(r"\s*[\(\[【][^\)\]】]*[\)\]】]", "", title))

# -------- per-school rules: return dict(class_name, style, teacher, instagram, level) --------
def rule_xy(title):
    insta = re.search(r"@([A-Za-z0-9_.]+)", title)
    teacher = re.search(r"\bwith\s+([A-Z][\w'.-]+(?:\s+[A-Z][\w'.-]+)?)", title) or (lambda m: m if m and not re.match(r"(?i)^(hip\s?hop|commercial|k-?pop|heels|jazz\s?funk|contemporary|house|waacking|choreography)$", m.group(1)) else None)(re.search(r"^([A-Z][\w'.-]+(?:\s+[A-Z][\w'.-]+)?)\s+Choreography\b", title))
    style = re.split(r"\s*[\"“'‘]", title, 1)[0]
    style = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]|@\S+", "", style)                       # drop (BEG/INT), [2 Hours], @handle
    style = re.sub(r"^\s*(beginners?|improvers?|intermediate|advanced|open)\s+", "", style, flags=re.I).strip(" -:")
    style = re.sub(r"\s+with\s+.*$", "", style).strip()
    style = re.sub(r"^[A-Z][\w'.-]+(?:\s+[A-Z][\w'.-]+)?\s+(?=Choreography\b)", "", style)   # 'Andi Vega Choreography' -> 'Choreography'
    style = re.sub(r"\s+", " ", style).strip(" -:/")
    return dict(style=style, teacher=teacher.group(1).strip() if teacher else "",
                instagram=f"https://www.instagram.com/{insta.group(1).rstrip('.')}/" if insta else "", level=_title_level(title))

def rule_808(title):
    br = re.search(r"\[([^\]]+)\]\s*$", title)
    style, level = "", ""
    if br:
        inner = br.group(1); lm = LEVEL_RE.search(inner)
        level = lm.group(0) if lm else ""
        style = inner.replace(level, "").strip() if level else inner
    teacher = re.search(r"\bwith\s+([A-Z][\w'.-]+)", title) or re.search(r"\(([A-Z][\w'.-]+)\s+Choreo\)", title)
    return dict(style=style, teacher=teacher.group(1) if teacher else "", instagram="", level=level)

def rule_kpopinlondon(title):
    br = re.search(r"【([^】]+)】", title)
    inner = br.group(1).strip() if br else ""
    lm = LEVEL_RE.search(inner) if inner else None
    level = lm.group(0) if lm and len(inner) < 20 else ""
    style = "K-Pop" if (not inner or level or inner.lower() in ("all age",)) else f"K-Pop – {inner}"
    teacher = re.search(r"\[([A-Z][\w'.-]+?)(?:'s| s)?\s+original choreography\]", title, re.I)
    return dict(style=style, teacher=teacher.group(1) if teacher else "", instagram="", level=level)

def rule_dgc(title):
    return dict(style="K-Pop", teacher="", instagram="", level=_title_level(title))

def rule_lumix(title):
    teacher = re.search(r"\(([A-Z][\w'.-]+)\s+Choreography\)", title) or re.search(r"\bwith\s+([A-Z][\w'.-]+)", title)
    return dict(style="K-Pop", teacher=teacher.group(1) if teacher else "", instagram="", level=_title_level(title))

def _titlecase(s):
    """Capitalise each word at its first letter, wherever that letter sits.

    str.title() breaks on apostrophes (I'Ll) and on accented letters
    (Beyonc\u00c9), and a quote at the front of a word hides the letter after it.
    """
    def word(m):
        w = m.group(0)
        i = next((k for k, c in enumerate(w) if c.isalpha()), None)
        return w if i is None else w[:i] + w[i].upper() + w[i + 1:].lower()
    return re.sub(r"\S+", word, s)

# Ventures titles are strict: TEACHER [(@handle)] [STYLE] CHOREOGRAPHY - ARTIST 'SONG' [LEVEL].
# The song is the part dancers actually choose by, so it becomes the class name.
_LEVELISH = re.compile(r"beginner|absolute|improver|intermediate|advanced|"
                       r"\bbeg\b|\bint\b|\badv\b|all level|open|general|pro\b", re.I)

_VENT_STYLES = [("HIP HOP", "Hip-Hop"), ("HIP-HOP", "Hip-Hop"), ("AFRO", "Afro"),
                ("HEELS", "Heels"), ("DANCEHALL", "Dancehall"), ("WAACKING", "Waacking"),
                ("VOGUE", "Vogue"), ("FOUNDATION", "Foundations")]

def rule_ventures(title):
    t = title.strip()
    # A title can end with several bracket groups: [ABSOLUTE BEGINNERS] [BRING A +1
    # FOR FREE]. Only one of them is a level, so take the one that reads like one
    # and leave the rest out of the level entirely.
    groups = list(re.finditer(r"\[([^\]]+)\]", t))
    lvl = next((g for g in reversed(groups) if _LEVELISH.search(g.group(1))), None)
    level = lvl.group(1).strip().title() if lvl else ""
    body = t[:groups[0].start()].strip() if groups else t
    ig = re.search(r"\(@([\w.]+)\)", body)
    handle = ig.group(1) if ig else ""
    # the teacher is everything before the first bracket, "CHOREOGRAPHY" or " - "
    head = re.split(r"\s*\(|\s+CHOREOGRAPHY\b|\s+-\s+", body, maxsplit=1)[0]
    teacher = re.sub(r"\s+", " ", head).strip(" -\u2013").title()
    up = body.upper()
    style = next((v for k, v in _VENT_STYLES if k in up), "Choreography")
    # after the dash sits the song, unless the class has no set track
    tail = body.split(" - ", 1)[1].strip() if " - " in body else ""
    tail = tail.replace("\u2018", "'").replace("\u2019", "'").strip('" ')
    if len(tail) > 1 and tail[0] == "'" and tail[-1] == "'":
        tail = tail[1:-1].strip()                  # the whole thing was quoted, not a song
    elif tail.count("'") == 1:                     # ARTIST 'SONG closes but never opens
        tail += "'"
    name = _titlecase(tail) if tail and not tail.upper().startswith("CHOREOGRAPHY CLASS") else ""
    if not name:                                   # a class with no set track is still a class
        name = "Foundation techniques" if "FOUNDATION" in up else "Choreography class"
    return dict(style=style, teacher=teacher, instagram=(f"https://www.instagram.com/{handle}/" if handle else ""),
                level=level or "All Level", name=name)

SCHOOLS = {
    "xystudio": ("XY Studio", rule_xy),
    "studio808": ("Studio 808", rule_808),
    "kpopinlondonmin": ("K-pop in London", rule_kpopinlondon),
    "dgcdance": ("DGC Dance", rule_dgc),
    "lum3x": ("Lumix (LUM3X)", rule_lumix),
    "ventures-studio": ("Ventures Studio", rule_ventures),
}
# (query param, heading text that precedes the teacher buttons, text that ends the block)
TEACHER_FILTERS = {
    "dgcdance": ("tag", "Filter by Instructor", "<strong>"),
    "lum3x": ("tags", "TEACHERS", "###"),
}

def scrape(days=14):
    today = datetime.date.today(); horizon = today + datetime.timedelta(days)
    rows = []
    for slug, (school, rule) in SCHOOLS.items():
        evs = _list_events(slug, horizon)
        tag_teachers = _teacher_tags(slug, *TEACHER_FILTERS[slug]) if slug in TEACHER_FILTERS else {}
        evs = [e for e in evs if today <= datetime.datetime.strptime(e.split("-")[-1][:8], "%Y%m%d").date() <= horizon]
        with cf.ThreadPoolExecutor(6) as ex:
            events = list(ex.map(lambda e: _event(slug, e), evs))
        for ev in events:
            if not ev["when"]: continue
            date = datetime.datetime.strptime(ev["when"], "%A, %d %B '%y").date()
            st, et, dur = _parse_time(ev["timespan"])
            r = rule(ev["title"])
            if not r["teacher"] and ev["code"] in tag_teachers: r["teacher"] = tag_teachers[ev["code"]]
            if not r["teacher"]: r["teacher"] = ev.get("leaders", "")
            level = r["level"] or "All Level"          # Lucy's rule: unspecified level = All Level
            pc = postcode_from(ev["location"])
            venue = ev["location"].split(",")[0].strip()
            kind = "Course / workshop" if re.search(r"course|workshop|intensive|training|bootcamp|filming", ev["title"], re.I) else "Drop-in"
            price = f"£{float(ev['prices'][0]):g}" if ev["prices"] else ""
            note = ""
            if ev["passes"]:
                cheapest = min(float(p[1]) / int(p[2]) for p in ev["passes"])
                note = f"class passes from £{cheapest:.2f}/class"
            if not price and ev["passes"]: price = f"Pass only (from £{cheapest:.2f}/class)"
            rows.append(ClassRow(
                school=school, class_name=r.get("name") or _strip_brackets(re.sub(r"\s+with\s+[A-Z][\w'.-]+(?:\s+[A-Z][\w'.-]+)?\s*$|\s+with\s+[A-Z][\w'.-]+(?=\s*[\(\[@])|@\S+", "", ev["title"])).strip(" -–"), style_raw=r["style"], level_raw=level,
                date=date.isoformat(), start_time=st, end_time=et, duration_min=dur, teacher=r["teacher"],
                teacher_instagram=r["instagram"], venue=venue, address=ev["location"], postcode=pc,
                nearest_tube=nearest_stations(pc), price=price, price_note=note, drop_in_or_course=kind,
                booking_url=ev["url"], source_url=f"https://bookwhen.com/{slug}", description=ev["description"],
                extra={"raw_title": ev["title"]}))
    return rows
