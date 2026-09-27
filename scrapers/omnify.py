"""Studio 68 London — the Omnify booking API behind their widget.

Omnify stores a weekly template rather than dated classes: each entry carries
the weekday it runs on, its time, and the span of dates the template is live
for. So the scraper expands each template across the horizon itself.

Three things in the payload cannot be trusted:
  durationInMinutes  often says 120 for a thirty-minute class, so the length
                     is worked out from the start and end times instead.
  enddate            is "0000-00-00" when a class simply runs until further
                     notice, which is most of them.
  staff              is the same id for every class. The teacher's name is in
                     the class title, where the studio actually writes it.
"""
import datetime, html, re

from .common import ClassRow, http_json, nearest_stations

API = "https://app.getomnify.com/v1/businesses"
BUSINESS = 21788
SCHOOL = "Studio 68 London"
SITE = "https://studio68london.getomnify.com/home?b=t&"
POSTCODE = "SE1 0BS"
ADDRESS = "68 Ewer Street, London"

WEEKDAY = {d: i for i, d in enumerate(
    ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])}

# A pass is a product, not a class on a timetable.
NOT_A_CLASS = re.compile(r"class pass|membership|voucher|gift", re.I)
FITNESS = re.compile(r"\bhiit\b|circuit|step aerobic|step-bands|aerobic|conditioning", re.I)


def _clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _parse_title(title):
    """Studio 68 writes TEACHER "Style" (Level), fairly consistently."""
    t = _clean(title)
    level = ""
    lm = re.search(r"\(([^)]*(?:level|beginner|improver|intermediate|advanced)[^)]*)\)", t, re.I)
    if lm:
        level = re.sub(r"['’]s\b", "", lm.group(1)).strip().title()
        t = (t[:lm.start()] + t[lm.end():]).strip()
    t = re.sub(r"\bdrop[- ]?in\b\.?", "", t, flags=re.I).strip(" .-")

    style = ""
    sm = re.search(r"[\"“]([^\"”]+)[\"”]", t)
    if sm:
        style = sm.group(1).strip()
        teacher = t[:sm.start()].strip(" -–")
        name = style
    else:
        wm = re.search(r"\bwith\s+(.+)$", t, re.I)
        teacher = wm.group(1).strip() if wm else ""
        name = (t[:wm.start()] if wm else t).strip(" -–")
        style = name

    # a leading run of capitals is the teacher; anything else is part of the name
    if teacher and not re.fullmatch(r"[A-Z][A-Za-z'’.\- ]*", teacher):
        teacher = ""
    teacher = re.sub(r"['’]s\b", "", teacher).strip()
    if teacher.isupper():
        teacher = teacher.title()
    teacher = re.sub(r"\s+", " ", teacher.replace("'", "'")).strip()

    if FITNESS.search(name):
        style = name
    return name or t, style or name or t, teacher, level or "All Level"


def scrape(days=14):
    today = datetime.date.today()
    horizon = today + datetime.timedelta(days)
    d = http_json(f"{API}/{BUSINESS}/home.json?timezone=Europe%2FLondon",
                  {"Referer": "https://studio68london.getomnify.com/"})

    tube = nearest_stations(POSTCODE)
    rows = []
    for c in (d.get("data") or {}).get("classes") or []:
        title = c.get("name") or ""
        if NOT_A_CLASS.search(title):
            continue
        start, end = (c.get("starttime") or "")[:5], (c.get("endtime") or "")[:5]
        if not start or not end:
            continue
        try:
            dur = int((datetime.datetime.strptime(end, "%H:%M")
                       - datetime.datetime.strptime(start, "%H:%M")).seconds / 60)
        except ValueError:
            continue
        if dur <= 0:
            continue

        first = (c.get("startdate") or "")[:10]
        last = (c.get("enddate") or "")[:10]
        try:
            first = datetime.date.fromisoformat(first)
        except ValueError:
            first = today
        try:
            last = datetime.date.fromisoformat(last)
        except ValueError:
            last = horizon                      # "0000-00-00": runs until further notice

        name, style, teacher, level = _parse_title(title)
        desc = _clean(c.get("description"))[:600]
        price = f"£{float(c['price']):g}" if c.get("price") else ""
        book = c.get("checkoutUrl") or SITE

        for wd in c.get("days") or []:
            if wd not in WEEKDAY:
                continue
            day = today
            while day <= horizon:
                if (day.weekday() == WEEKDAY[wd] and first <= day <= last):
                    rows.append(ClassRow(
                        school=SCHOOL, class_name=name, style_raw=style, level_raw=level,
                        date=day.isoformat(), start_time=start, end_time=end, duration_min=dur,
                        teacher=teacher, teacher_instagram="",
                        venue="Studio 68", address=ADDRESS, postcode=POSTCODE, nearest_tube=tube,
                        price=price, price_note="", drop_in_or_course="Drop-in",
                        booking_url=book, source_url=SITE, description=desc,
                        extra={"capacity": c.get("strength")}))
                day += datetime.timedelta(1)
    return rows
