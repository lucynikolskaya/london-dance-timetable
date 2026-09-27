"""How full do classes actually get?

Three of the nine schools publish a live booking count next to each class.
Between them they are about three quarters of the timetable:

    Pineapple          Mindbody widget   "20 of 22 open"
    The Manor / MVMT   Lemonbar API      capacity / booked
    Base               bsport API        effectif / validated_booking_count

Run this on a schedule and it appends one row per class per run to
research/fill_log.csv. A class disappears from these feeds once it has started,
so the last row recorded for a class is its final observed booking count —
which, with walk-ins on top, is the closest thing to real attendance that
can be read from outside.

Danceworks turns the availability display off in its widget, and the
Bookwhen schools do not publish counts, so 26% of the timetable is missing.
"""
import csv, datetime, json, os, re, sys, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scrapers.common import http_get, http_json
from scrapers.lemonbar import API as LEMON_API, H as LEMON_H
from scrapers import bsport

OUT = "research/fill_log.csv"
COLS = ["observed_at", "school", "class_id", "start_local", "class_name",
        "teacher", "room", "capacity", "booked"]


def pineapple():
    """The widget markup carries "<n> of <m> open" and the date in the cart link."""
    raw = http_get(
        "https://widgets.mindbodyonline.com/widgets/schedules/4a14005545cf/load_markup?callback=cb",
        {"Referer": "https://www.pineapple.uk.com/pages/studio-classes-timetable"})
    s = (raw.replace('\\"', '"').replace("\\/", "/")
            .replace("\\u003c", "<").replace("\\u003e", ">").replace("\\u0026", "&"))
    # each session object: its id, then the cart link holding the date and name, then the count
    pat = re.compile(r'"(\d{5,9})":\{.{0,3500}?item%5Binfo%5D=([^"&\\]+)'
                     r'.{0,3500}?item%5Bname%5D=([^"&\\]+).{0,3500}?open-(\d+)-(\d+)', re.S)
    seen, out = set(), []
    for cid, info, name, open_, cap in pat.findall(s):
        if cid in seen:
            continue
        seen.add(cid)
        when = urllib.parse.unquote_plus(info)          # "Mon. Sep 28, 2026  6:00 pm"
        m = re.match(r"\w+\.\s+(\w+)\s+(\d+),\s+(\d{4})\s+(.+)", when)
        if not m:
            continue
        d = datetime.datetime.strptime(f"{m.group(1)} {m.group(2)} {m.group(3)}", "%b %d %Y").date()
        t = m.group(4).strip()
        out.append({"school": "Pineapple Dance Studios", "class_id": cid,
                    "start_local": f"{d.isoformat()} {t}",
                    "class_name": urllib.parse.unquote_plus(name).strip(),
                    "teacher": "", "room": "",
                    "capacity": int(cap), "booked": int(cap) - int(open_)})
    return out


def manor(days=8):
    today = datetime.date.today()
    dates = [(today + datetime.timedelta(d)).isoformat() for d in range(days)]
    q = urllib.parse.urlencode({"dates": json.dumps(dates), "location_id": 1})
    data = http_json(f"{LEMON_API}/admin/booking_sessions?{q}", LEMON_H)
    out = []
    for day, sessions in data.items():
        for s in sessions or []:
            cap = s.get("capacity")
            if not cap:
                continue
            # Lemonbar gives the time as {"hour": 19, "minutes": 0}, not a string
            t = s.get("start_time")
            hhmm = (f"{int(t['hour']):02d}:{int(t.get('minutes') or 0):02d}"
                    if isinstance(t, dict) and t.get("hour") is not None else str(t or "").strip())
            out.append({"school": "The Manor LDN", "class_id": s.get("id") or s.get("slot_id"),
                        "start_local": f"{day} {hhmm}".strip(),
                        "class_name": s.get("class_name") or "",
                        "teacher": s.get("instructor_name") or "",
                        "room": s.get("studio_name") or "",
                        "capacity": cap, "booked": s.get("booked") or 0})
    return out


def base(days=8):
    today = datetime.date.today()
    mn, mx = today.isoformat(), (today + datetime.timedelta(days)).isoformat()
    url = f"{bsport.API}/offer/?company=1091&min_date={mn}&max_date={mx}&page_size=100"
    out = []
    while url:
        d = http_json(url)
        for o in d["results"]:
            cap = o.get("effectif")
            if not cap:
                continue
            out.append({"school": "Base Dance Studios", "class_id": o["id"],
                        "start_local": (o.get("date_start") or "").replace("T", " ")[:16],
                        "class_name": o.get("activity_name") or o.get("name_override") or "",
                        "teacher": "", "room": "",
                        "capacity": cap, "booked": o.get("validated_booking_count") or 0})
        url = (d.get("links") or {}).get("next")
        if url and "/book/v1/" in url:
            url = url.replace("/book/v1/", "/api/v1/")
    return out


def main():
    stamp = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()
    rows, report = [], []
    for name, fn in (("Pineapple", pineapple), ("Manor", manor), ("Base", base)):
        try:
            got = fn()
            rows += got
            report.append(f"{name}: {len(got)}")
        except Exception as e:                       # one feed being down must not lose the others
            report.append(f"{name}: FAILED ({e})")
    for r in rows:
        r["observed_at"] = stamp

    new = not os.path.exists(OUT)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        if new:
            w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in COLS})
    print(f"{stamp}  " + "  ".join(report) + f"  -> {len(rows)} rows appended")
    if not rows:
        sys.exit("nothing recorded from any school")


if __name__ == "__main__":
    main()
