"""ARC Dance Studio — arcscheduler.com, a server-rendered month calendar.

Every class sits in one <li class="classNN"> inside the day's cell. The <p>
holds the artist and song, and the block under it holds the time, the series
name, the teacher, the venue, the level and the price. Nothing needs a browser.

Months are paged by the same POST the site's own arrows use.
"""
import datetime, html, re

from .common import ClassRow, http_get, http_post, nearest_stations, postcode_from

BASE = "https://arcscheduler.com"
SCHOOL = "ARC Dance Studio"
HOME = "6 Aztec Row, 1 Berners Road, London"
HOME_PC = "N1 0PW"

# The colour class on each <li> is the series; the visible name sits in a <span>,
# but the class is the reliable key.
SERIES = {"class01": "Pop-Up", "class02": "Rookie", "class03": "K-Pop",
          "class04": "Kid's Series", "class05": "Foundation Series",
          "class06": "Groove", "class07": "Regular", "class08": "Dance Fitness"}

# The series is a programme, not a dance style: Pop-Up and Regular carry heels,
# contemporary and hip-hop as well as K-pop. So read the title first and fall
# back to the series only when the title names no style of its own.
SERIES_STYLE = {"Rookie": "K-Pop", "K-Pop": "K-Pop", "Regular": "K-Pop",
                "Pop-Up": "K-Pop", "Kid's Series": "K-Pop",
                "Foundation Series": "Hip-Hop Foundations",
                "Groove": "Groove", "Dance Fitness": "Dance Fitness"}

TITLE_STYLE = [("JAZZ FUNK", "Jazz Funk"), ("COMMERCIAL HIP HOP", "Commercial Hip-Hop"),
               ("HIP HOP", "Hip-Hop"), ("HIP-HOP", "Hip-Hop"), ("HEELS", "Heels"),
               ("CONTEMPORARY", "Contemporary"), ("WAACKING", "Waacking"),
               ("VOGUE", "Vogue"), ("DANCEHALL", "Dancehall"), ("AFRO", "Afro"),
               ("BREAKING", "Breaking"), ("POPPING", "Popping"), ("LOCKING", "Locking"),
               ("GIRLS", "Girls Hip-Hop"), ("K- FUSION", "K-Pop"), ("K-FUSION", "K-Pop"),
               ("CHOREOGRAPHY", "Choreography")]

COURSE = re.compile(r"masterclass|workshop|intensive|bootcamp|training lab", re.I)


def _style(title, series):
    up = title.upper()
    for needle, name in TITLE_STYLE:
        if needle in up:
            return name
    return SERIES_STYLE.get(series, "K-Pop")

CELL = re.compile(r"<td\b([^>]*)>(.*?)</td>", re.S)
ITEM = re.compile(r'<li class="(class\d\d)">(.*?)</li>', re.S)


def _txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _month(year, month):
    if (year, month) == _month.first:
        return http_get(f"{BASE}/calendar.php")
    return http_post(f"{BASE}/set_calendar.php",
                     {"alim_year": year, "alim_month": month, "alim_day": 1},
                     {"Referer": f"{BASE}/calendar.php"})


def _parse_month(page, year, month, out):
    for attrs, cell in CELL.findall(page):
        if "disable" in attrs:                      # a neighbouring month's day
            continue
        daym = re.search(r"<em[^>]*>\s*(\d{1,2})\s*</em>", cell)
        if not daym:
            continue
        try:
            date = datetime.date(year, month, int(daym.group(1)))
        except ValueError:
            continue
        for cls, item in ITEM.findall(cell):
            title = _txt(re.match(r"\s*<p>(.*?)</p>", item, re.S).group(1)) \
                if re.match(r"\s*<p>", item.strip()) else ""
            tm = re.search(r"<b>\s*(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})\s*</b>", item)
            if not (title and tm):
                continue
            body = _txt(item)
            series = SERIES.get(cls, "")
            teacher = ""
            tch = re.search(r"<span>[^<]*</span>\s*<p>([^<]{1,60})</p>", item)
            if tch:
                teacher = _txt(tch.group(1)).title()
            level = ""
            lv = re.search(r"<p>\s*LEVEL:\s*([^<]+?)\s*</p>", item, re.I)
            if lv:
                level = re.sub(r"\s*/\s*", "/", _txt(lv.group(1))).title()
            price = ""
            pr = re.search(r"<b[^>]*>\s*(?:&#163;|\u00a3)\s*([\d.]+)\s*</b>", item)
            if pr:
                price = f"\u00a3{float(pr.group(1)):g}"
            venue = "ARC Studio"
            vn = re.search(r"</p>\s*<p class=\"tex-wrap\">([^<]{2,60})", item)
            if vn and _txt(vn.group(1)):
                venue = _txt(vn.group(1)).title()
            # a workshop sometimes runs somewhere else entirely
            addr, pc = HOME, HOME_PC
            other = postcode_from(body)
            if other and other != HOME_PC:
                addr, pc = body, other

            start, end = tm.group(1), tm.group(2)
            dur = (datetime.datetime.strptime(end, "%H:%M")
                   - datetime.datetime.strptime(start, "%H:%M")).seconds // 60
            kids = cls == "class04"
            out.append(ClassRow(
                school=SCHOOL, class_name=title,
                style_raw=_style(title, series),
                level_raw=level or "All Level",
                date=date.isoformat(), start_time=start, end_time=end, duration_min=dur,
                teacher=teacher, teacher_instagram="",
                venue=venue, address=addr, postcode=pc, nearest_tube=nearest_stations(pc),
                price=price, price_note="",
                drop_in_or_course="Course / workshop" if COURSE.search(title) else "Drop-in",
                booking_url=f"{BASE}/calendar.php", source_url=f"{BASE}/calendar.php",
                description="", extra={"series": series,
                                       "audience": "Kids/Teens" if kids else ""}))


def scrape(days=14):
    today = datetime.date.today()
    horizon = today + datetime.timedelta(days)
    _month.first = (today.year, today.month)

    rows, seen = [], set()
    y, m = today.year, today.month
    while (y, m) <= (horizon.year, horizon.month):
        _parse_month(_month(y, m), y, m, rows)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)

    out = []
    for r in rows:
        if not (today.isoformat() <= r.date <= horizon.isoformat()):
            continue
        key = (r.date, r.start_time, r.class_name)
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out
