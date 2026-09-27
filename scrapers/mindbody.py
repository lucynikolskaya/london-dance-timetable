"""Mindbody 'healcode' schedule widget scraper. Used by Pineapple and Danceworks."""
import re, json, datetime
from .common import ClassRow, http_get, clean, nearest_stations

def _sessions(widget_id, referer):
    url = f"https://widgets.mindbodyonline.com/widgets/schedules/{widget_id}/load_markup?callback=cb"
    raw = http_get(url, {"Referer": referer})
    data = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
    return data["class_sessions"]

def scrape(school, widget_id, referer, venue, address, postcode, booking_page,
           name_parser, allowed_locations=None):
    mk = _sessions(widget_id, referer)
    rows = []
    # split into day blocks
    for day in re.split(r'<div class="bw-widget__day">', mk)[1:]:
        m = re.search(r'date-(\d{4}-\d{2}-\d{2})', day)
        if not m: continue
        date = m.group(1)
        for sess in re.findall(r'(<div class="bw-session"[^>]*>.*?)(?=<div class="bw-session"|$)', day, re.S):
            g = lambda pat, default="": (lambda mm: clean(mm.group(1)) if mm else default)(re.search(pat, sess, re.S))
            outer = re.match(r'<div class="([^"]*)"', sess).group(1)
            cancelled = "cancel" in outer.lower()
            location = g(r'bw-session__location[^>]*>(.*?)</div>')
            if allowed_locations and not any(a.lower() in location.lower() for a in allowed_locations):
                continue
            st = g(r'hc_starttime" datetime="[^"]*T(\d\d:\d\d)')
            et = g(r'hc_endtime" datetime="[^"]*T(\d\d:\d\d)')
            name_html = re.search(r'<div class="bw-session__name">(.*?)</div>\s*<div class="bw-session__meta">', sess, re.S)
            typ = g(r'bw-session__type[^>]*>(.*?)</span>').rstrip(" -").strip()
            full_name = clean(re.sub(r'<span class="bw-session__type".*?</span>', "", name_html.group(1))) if name_html else ""
            level = g(r'bw-session__level[^>]*>(.*?)</div>')
            staff = g(r'bw-session__staff[^>]*>(.*?)</div>')
            room = g(r'Room:</span>(.*?)</div>')
            desc = g(r'bw-session__description[^>]*>(.*?)</div>\s*</div>')
            book = g(r'data-url="([^"]+)"').replace("&amp;", "&")
            dur = 0
            if st and et:
                s = datetime.datetime.strptime(st, "%H:%M"); e = datetime.datetime.strptime(et, "%H:%M")
                dur = int((e - s).total_seconds() // 60) % (24 * 60)
            staff = re.sub(r"\s*\((?:cover|substitute)\)", "", staff, flags=re.I).strip()
            if staff != g(r'bw-session__staff[^>]*>(.*?)</div>'): staff += " (cover)"
            parsed = name_parser(full_name, typ, level, staff)
            r = ClassRow(school=school, class_name=parsed["class_name"], style_raw=parsed.get("style", typ),
                         level_raw=parsed.get("level", level) or level, date=date, start_time=st, end_time=et,
                         duration_min=dur, teacher=parsed.get("teacher", staff) or staff, teacher_instagram="",
                         venue=f"{venue} – {room}" if room else venue, address=address, postcode=postcode,
                         nearest_tube=nearest_stations(postcode), price=parsed.get("price", ""),
                         price_note=parsed.get("price_note", ""), drop_in_or_course=parsed.get("kind", "Drop-in"),
                         booking_url=book or booking_page, source_url=referer, description=desc[:600],
                         extra={"cancelled": cancelled, "location": location, "raw_name": full_name})
            if cancelled:
                r.price_note = (r.price_note + " CANCELLED").strip()
            rows.append(r)
    return rows

# ---------- per-school name parsers ----------
_PRICE = re.compile(r"£\s?(\d+(?:\.\d\d)?)(\s*per\s*\w+)?", re.I)

def pineapple_parser(name, typ, level, staff):
    """'Jazz (Beg) £12 Karen' / 'Improvers Ballet £14 Adam' / "Kids' K-Pop (9-13yrs) £13 Hsing Ya" """
    out = {"price": "", "price_note": ""}
    pm = _PRICE.search(name)
    if pm:
        out["price"] = f"£{pm.group(1)}"
        if pm.group(2): out["price_note"] = pm.group(0).strip()
    before = name[:pm.start()].strip() if pm else name
    after = name[pm.end():].strip() if pm else ""
    # after the price comes the teacher's first name (sometimes company name)
    out["teacher"] = staff or after
    out["class_name"] = re.sub(r"\s*\((?:[^()]*)\)\s*$", "", before).strip() or before  # drop trailing '(Beg)'
    # keep the human-readable level if the widget's code is empty
    lm = re.search(r"\(([^()]*)\)\s*$", before)
    out["level"] = level or (lm.group(1) if lm else "")
    out["style"] = typ
    kind = "Drop-in"
    if re.search(r"\bcourse\b|\bworkshop\b|intensive|masterclass", name, re.I): kind = "Course / workshop"
    out["kind"] = kind
    return out

def danceworks_parser(name, typ, level, staff):
    """'Locking (Campbellocking) - Noel Rodriguez - ALL - £12'"""
    out = {"price": "", "price_note": ""}
    parts = [p.strip() for p in re.split(r"\s+-\s+", name)]
    pm = _PRICE.search(name)
    if pm: out["price"] = f"£{pm.group(1)}"
    # parts: [class, teacher, LEVEL, £price] in the common case
    cls = parts[0] if parts else name
    teacher = staff
    if not teacher and len(parts) >= 2 and not _PRICE.search(parts[1]): teacher = parts[1]
    lvl_code = next((p for p in parts[1:] if re.fullmatch(r"[A-Z0-9 /.]+", p) and not p.startswith("£")), "")
    out.update(class_name=cls, teacher=teacher, level=level or lvl_code, style=typ,
               kind="Course / workshop" if re.search(r"course|workshop|intensive|masterclass|pop-up", name, re.I) else "Drop-in")
    return out

def playground_parser(name, typ, level, staff):
    """Playground writes the level into the title as well as its own field, and
    gives single-name teachers a trailing full stop ("Moririn ."). Their site
    states a flat £14 for a standard class."""
    n = clean(name)
    n = re.sub(r"\s*\((?:beg|int|adv|all)[^)]*\)\s*$", "", n, flags=re.I).strip(" -\u2013")
    up = f"{n} {typ}".upper()
    style = ("Heels" if "HEELS" in up else
             "Hip-Hop" if re.search(r"HIP\s?HOP", up) else
             "Choreography")
    teacher = re.sub(r"\s+\.$", "", clean(staff)).strip()
    return dict(class_name=n.title() if n.isupper() else n, style=style,
                level=clean(level), teacher=teacher, price="\u00a314",
                price_note="standard class price from their schedule page")
