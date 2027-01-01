"""Run every scraper and write data/classes.csv + data/classes.json + London dance timetable.xlsx"""
import sys, os, re, json, csv, collections, datetime, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scrapers import common, mindbody, lemonbar, bsport, bookwhen, arc, omnify, grouping
import build_seo

# Four weeks. Measured 1 Nov: Base and The Manor publish 41 days out, XY 30,
# K-pop in London and Ventures 28, LUM3X 23. A fortnight was cutting off more
# than half of what the schools had already announced, and LUM3X posted a week
# of classes to Instagram that the site could not show. The payload is fine:
# classes.json compresses to about 77KB on the wire, not the 900KB on disk.
DAYS = int(os.environ.get("DAYS", 28))

WORKSHOPS = os.path.join("data", "workshops.csv")


def add_workshops(rows):
    """One-off workshops entered by hand in data/workshops.csv.

    They are announced further ahead than the timetable reaches, so they skip
    the horizon. A school may list the same workshop itself, usually with no
    teacher and a link to its whole timetable; the entry here knows more, so it
    replaces the school's row rather than sitting beside it.
    """
    if not os.path.exists(WORKSHOPS):
        return rows
    today = datetime.date.today().isoformat()
    for w in csv.DictReader(open(WORKSHOPS, encoding="utf-8")):
        if w["date"] < today:
            continue
        same = lambda r: (r.school == w["school"] and r.date == w["date"] and r.start_time == w["start_time"]
                          and w["teacher"].lower() in f"{r.class_name} {r.teacher}".lower())
        rows = [r for r in rows if not same(r)]
        mins = lambda t: int(t[:2]) * 60 + int(t[3:])
        rows.append(common.ClassRow(
            school=w["school"], class_name=w["class_name"], style_raw=w["style_raw"], level_raw=w["level_raw"],
            date=w["date"], start_time=w["start_time"], end_time=w["end_time"],
            duration_min=mins(w["end_time"]) - mins(w["start_time"]),
            teacher=w["teacher"], teacher_instagram="", venue=w["venue"], address=w["address"],
            postcode=w["postcode"], nearest_tube="", price=w["price"], price_note=w["price_note"],
            drop_in_or_course=w["type"], booking_url=w["booking_url"], source_url=w["booking_url"],
            description=w["description"], extra={"pinned": True}))
    return rows


def run():
    all_rows, report = [], []
    jobs = [
        ("Pineapple", lambda: mindbody.scrape("Pineapple Dance Studios", "4a14005545cf", "https://www.pineapple.uk.com/pages/studio-classes-timetable",
            "Pineapple Dance Studios", "7 Langley Street, Covent Garden, London", "WC2H 9JA",
            "https://www.pineapple.uk.com/pages/studio-classes-timetable", mindbody.pineapple_parser, allowed_locations=["Studio"])),
        ("Danceworks", lambda: mindbody.scrape("Danceworks", "2314186103cf", "https://www.danceworks.com/london/classes/timetable/",
            "Danceworks", "16 Balderton Street, Mayfair, London", "W1K 6TN",
            "https://www.danceworks.com/london/classes/timetable/", mindbody.danceworks_parser)),
        ("The Manor / MVMT", lambda: lemonbar.scrape(DAYS)),
        ("Base", lambda: bsport.scrape(DAYS)),
        ("Bookwhen schools", lambda: bookwhen.scrape(DAYS)),
        ("ARC", lambda: arc.scrape(DAYS)),
        ("Studio 68", lambda: omnify.scrape(DAYS)),
        ("Playground", lambda: mindbody.scrape("Playground London", "1c20102199ec",
            "https://playgroundlondon.dance/schedule",
            "Playground London", "Manningtree Street, Whitechapel, London", "E1 1LG",
            "https://playgroundlondon.dance/schedule", mindbody.playground_parser)),
    ]
    # if a school's site is down at scrape time, keep its rows from the previous successful run
    previous = json.load(open("data/classes.json"))["classes"] if os.path.exists("data/classes.json") else []
    SCHOOL_KEYS = {"Pineapple": ["Pineapple Dance Studios"], "Danceworks": ["Danceworks"], "The Manor / MVMT": ["The Manor LDN", "MVMT (The Manor LDN)"],
                   "Base": ["Base Dance Studios"], "Bookwhen schools": ["XY Studio", "Studio 808", "K-pop in London", "DGC Dance", "LUM3X", "Ventures Studio"],
                   "ARC": ["ARC Dance Studio"],
                   "Studio 68": ["Studio 68 London"],
                   "Playground": ["Playground London"]}
    for name, fn in jobs:
        try:
            rows = fn(); all_rows += rows; report.append(f"{name}: {len(rows)} classes")
        except Exception as e:
            kept = [common.ClassRow(**{k: v for k, v in d.items() if k in common.ClassRow.__dataclass_fields__ and k != "extra"}) for d in previous if d["school"] in SCHOOL_KEYS[name]]
            all_rows += kept; report.append(f"{name}: FAILED ({e}); kept {len(kept)} rows from previous run"); traceback.print_exc()
    today = datetime.date.today().isoformat(); horizon = (datetime.date.today() + datetime.timedelta(DAYS)).isoformat()
    all_rows = [r for r in all_rows if today <= r.date <= horizon]
    all_rows = add_workshops(all_rows)
    # manual teacher overrides (e.g. read from a school's Instagram schedule image)
    ov_path = "data/teacher_overrides.csv"
    if os.path.exists(ov_path):
        for ov in csv.DictReader(open(ov_path)):
            for r in all_rows:
                if r.school == ov["school"] and r.date == ov["date"] and ov["class_name_contains"].lower() in r.class_name.lower() and not r.teacher:
                    r.teacher = ov["teacher"]; r.extra["teacher_source"] = ov["source"]
    # teacher Instagram lookup (found by hand/web search; matched on name, optionally restricted to a school)
    ig_path = "data/teacher_instagram.csv"
    if os.path.exists(ig_path):
        lookup = {}
        for row in csv.DictReader(open(ig_path)):
            lookup[(row["teacher"].strip().lower(), (row.get("school") or "").strip())] = row["instagram_url"].strip()
        def norm(n): return re.sub(r"\s*\(.*?\)|\s+(cover|substitute)$", "", n, flags=re.I).strip().lower()
        for r in all_rows:
            if r.teacher_instagram or not r.teacher: continue
            n = norm(r.teacher)
            r.teacher_instagram = lookup.get((n, r.school)) or lookup.get((n, "")) or next((v for (k, sch), v in lookup.items() if k == n), "")
    # One teacher, one spelling. Schools write the same person differently ("Zoe"/"Zoë",
    # "Sammi Lee Jayne"/"Sammi Lee-Jayne"), which split them into separate filter entries.
    import unicodedata
    def fold(n):
        n = unicodedata.normalize("NFKD", n or "").encode("ascii", "ignore").decode().lower()
        return re.sub(r"[^a-z0-9]+", " ", n).strip()
    variants = collections.defaultdict(collections.Counter)
    for r in all_rows:
        if r.teacher: variants[fold(r.teacher)][r.teacher] += 1
    canonical = {}
    for key, spellings in variants.items():
        if len(spellings) > 1:
            # prefer the spelling that keeps its accents, then the most common one
            best = sorted(spellings.items(), key=lambda kv: (-sum(1 for c in kv[0] if ord(c) > 127), -kv[1], kv[0]))[0][0]
        else:
            best = next(iter(spellings))
        for sp in spellings: canonical[sp] = best
    merged = sum(1 for k, v in canonical.items() if k != v)
    for r in all_rows:
        if r.teacher: r.teacher = canonical.get(r.teacher, r.teacher)
    if merged: report.append(f"teacher spellings merged: {merged}")

    # a class taught by two people should be findable under either name.
    # A company whose name simply contains "&" ("Heels & Feels") must not be torn in half,
    # so only split when every part is a plausible person: two words, or a name seen on its own elsewhere.
    solo = {t for t in (r.teacher for r in all_rows) if t and not re.search(r"\s*(?:/|&| and | x )\s*", t)}
    def splits(name):
        parts = [p.strip() for p in re.split(r"\s*(?:/|&| and | x )\s*", name) if p.strip()]
        if len(parts) < 2: return None
        ok = all(len(p.split()) >= 2 or p in solo for p in parts)
        return [canonical.get(p, p) for p in parts] if ok else None
    split_count = 0
    for r in all_rows:
        parts = splits(r.teacher) if r.teacher else None
        if parts: split_count += 1
        r.extra["teachers"] = list(dict.fromkeys(parts)) if parts else ([r.teacher] if r.teacher else [])
    if split_count: report.append(f"joint classes listed under each teacher: {split_count}")

    grouping.apply(all_rows)
    # unified school order used whenever classes share a date and start time
    SCHOOL_ORDER = ["Pineapple Dance Studios", "Danceworks", "The Manor LDN", "MVMT (The Manor LDN)", "Base Dance Studios",
                    "XY Studio", "Studio 808", "K-pop in London", "DGC Dance", "LUM3X"]
    rank = {s: i for i, s in enumerate(SCHOOL_ORDER)}
    all_rows.sort(key=lambda r: (r.date, r.start_time, rank.get(r.school, 99), r.class_name))
    os.makedirs("data", exist_ok=True)
    dicts = [r.as_dict() for r in all_rows]
    for d, r in zip(dicts, all_rows):
        d["cancelled"] = bool(r.extra.get("cancelled"))
        d["pinned"] = bool(r.extra.get("pinned"))
        for k in ("level_group", "style_group", "audience", "level_review", "style_review"): d[k] = r.extra.get(k, "")
        d["style_groups"] = r.extra.get("style_groups") or ([d["style_group"]] if d["style_group"] else [])
        d["level_groups"] = r.extra.get("level_groups") or ([d["level_group"]] if d["level_group"] else [])
        d["teachers"] = r.extra.get("teachers", [r.teacher] if r.teacher else [])
    review = [d for d in dicts if d["level_review"] or d["style_review"]]
    print(f"needs review: {len(review)} rows with labels not in the locked mappings")
    warn_about_vanished_schools(dicts)
    with open("data/classes.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(dicts[0].keys())); w.writeheader(); w.writerows(dicts)
    json.dump({"generated_at": datetime.datetime.now().isoformat(timespec="seconds"), "classes": dicts}, open("data/classes.json", "w"), ensure_ascii=False, indent=0)
    print("\n".join(report)); print("total", len(all_rows))
    # data/ keeps the full text, because the level rules read it and it is not
    # published. Everything below this line ends up on the open web.
    public = [dict(d, description=short_description(d.get("description"))) for d in dicts]
    kept = sum(1 for d in public if d["description"])
    full = sum(1 for d in dicts if len((d.get("description") or "").strip()) >= 40)
    print(f"descriptions: {kept} extracts published, trimmed from {full} full ones")

    write_site_data(public)
    schools = len({r["school"].replace("MVMT (The Manor LDN)", "The Manor LDN") for r in dicts})
    venues = json.load(open("site/classes.json")).get("venues", {})
    build_seo.run(public, schools, venues)
    return dicts


EXTRACT_CHARS = 180

# 93 descriptions open with "Level: Beginners" before the prose starts. The card
# already shows the level, so spending the extract on it would say nothing twice.
# Matched against a list of level words rather than "everything up to a capital",
# so a class actually called "Level up your technique" is left alone.
_LEVEL_PREFIX = re.compile(
    r"^levels?\s*[:\u2013-]\s*"
    r"(?:(?:all|open|general|mixed|absolute|beginners?|improvers?|elementary|intermediate|"
    r"advanced|professionals?|pro|rookie|foundation|int|adv|beg|gen|levels?|friendly|"
    r"and|to|or|[/&+,\u2013-])\s*)+", re.I)


def short_description(text):
    """An extract of the school's description, not the whole of it.

    The facts in a timetable — time, price, level, teacher, where it is — are
    nobody's property. The paragraph a school writes to sell its class is, and
    republishing it in full is the one real claim anybody could make against
    this site. So the page carries an opening line and sends the reader to the
    school for the rest; Book already goes there.

    Returns "" for the short labels some feeds put in the description field,
    like "Level: Beginners", which are facts repeated and worth nothing here.
    """
    t = re.sub(r"\s+", " ", (text or "")).strip()
    t = _LEVEL_PREFIX.sub("", t)
    if len(t) < 40:
        return ""
    if len(t) <= EXTRACT_CHARS:
        return t
    # a whole sentence reads better than a cut one, if there is one to be had
    end = max(t.rfind(". ", 0, EXTRACT_CHARS + 1),
              t.rfind("! ", 0, EXTRACT_CHARS + 1),
              t.rfind("? ", 0, EXTRACT_CHARS + 1))
    if end >= 90:
        return t[:end + 1]
    cut = t.rfind(" ", 0, EXTRACT_CHARS)
    return t[:cut].rstrip(" ,;:-\u2013\u2014") + "\u2026"


def warn_about_vanished_schools(dicts):
    """Say out loud when a school stops turning up.

    A scraper that breaks is loud: it raises, and the run keeps the previous
    rows. A school that quietly publishes nothing is silent, and the only sign
    is a number in the header going down by one. Studio 68 left that way and
    nobody noticed for a fortnight.
    """
    stamp = os.path.join("data", "school_counts.json")
    now = collections.Counter(r["school"] for r in dicts)
    was = {}
    if os.path.exists(stamp):
        try:
            was = json.load(open(stamp))
        except (json.JSONDecodeError, OSError):
            was = {}

    gone = sorted(s for s, n in was.items() if n and not now.get(s))
    back = sorted(s for s in now if was.get(s) == 0)
    thin = sorted(s for s, n in now.items()
                  if was.get(s, 0) >= 10 and 0 < n <= was[s] // 4)

    for s in gone:
        print(f"!! {s} has no classes at all this run (had {was[s]}). "
              "Check whether the school stopped publishing or the feed moved.")
    for s in thin:
        print(f"!  {s} is down to {now[s]} classes from {was[s]}.")
    for s in back:
        print(f"   {s} is publishing again: {now[s]} classes.")

    # A school that has gone quiet stays in the stamp at zero, so that coming
    # back is something the next run can see rather than a silent reappearance.
    keep = {s: now.get(s, 0) for s in set(was) | set(now)}
    json.dump(keep, open(stamp, "w"), indent=0, sort_keys=True)
    return gone


def write_site_data(dicts):
    """Slim JSON for the website (site/classes.json) with venue coordinates and stations."""
    import re as _re
    v = json.load(open(common.VENUE_CACHE)) if os.path.exists(common.VENUE_CACHE) else {}
    keep = ["school","class_name","style_group","style_groups","style_raw","level_group","level_groups","level_raw","audience","date","start_time","end_time","duration_min",
            "teacher","teachers","teacher_instagram","venue","address","postcode","price","price_note","drop_in_or_course","booking_url","description","cancelled"]
    rows = [{k: r.get(k, "") for k in keep} for r in dicts if r.get("style_group") != "Not dance"]   # singing etc. stays out of the dance timetable
    for row, r in zip(rows, [r for r in dicts if r.get("style_group") != "Not dance"]):
        if r.get("pinned"): row["pinned"] = True
    venues = {_re.sub(r"\s+","",k).upper(): {"lat": x.get("lat"), "lon": x.get("lon"), "stations": x.get("list", [])} for k, x in v.items()}
    os.makedirs("site", exist_ok=True)
    json.dump({"generated_at": datetime.datetime.now().isoformat(timespec="seconds"), "classes": rows, "venues": venues},
              open("site/classes.json", "w"), ensure_ascii=False, separators=(",", ":"))

if __name__ == "__main__":
    run()
