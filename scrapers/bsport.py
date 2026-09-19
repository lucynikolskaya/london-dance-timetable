"""Base Dance Studios — bsport public API (company 1091)."""
import re, datetime, json, os
from .common import ClassRow, http_json, nearest_stations, LEVEL_RE, DATA_DIR

API = "https://api.production.bsport.io/api/v1"
COMPANY = 1091
COACH_CACHE = os.path.join(DATA_DIR, "bsport_coaches.json")

def _coaches():
    return json.load(open(COACH_CACHE)) if os.path.exists(COACH_CACHE) else {}

def _coach(cid, cache):
    k = str(cid)
    if k not in cache:
        try:
            c = http_json(f"{API}/coach/{cid}/")
            nm = (c.get("user") or {}).get("name", "").strip(); nm = " ".join(dict.fromkeys(nm.split())) if len(set(nm.split())) < len(nm.split()) else nm
            cache[k] = {"name": nm, "instagram": c.get("instagram_url") or ""}
        except Exception:
            cache[k] = {"name": "", "instagram": ""}
        os.makedirs(DATA_DIR, exist_ok=True); json.dump(cache, open(COACH_CACHE, "w"), indent=1)
    return cache[k]

META_CACHE = os.path.join(DATA_DIR, "bsport_meta.json")
def _meta_level(mid, cache):
    k = str(mid)
    if k not in cache:
        try:
            m = http_json(f"{API}/meta-activity/{mid}/")
            lm = re.search(r"Level\s*:\s*([^\n\r]+)", m.get("description") or "", re.I)
            cache[k] = {"level": lm.group(1).strip() if lm else "", "name": m.get("name", ""), "description": (m.get("description") or "")[:600]}
        except Exception:
            cache[k] = {"level": "", "name": "", "description": ""}
        os.makedirs(DATA_DIR, exist_ok=True); json.dump(cache, open(META_CACHE, "w"), indent=1, ensure_ascii=False)
    return cache[k]

def _establishments():
    d = http_json(f"{API}/establishment/?company={COMPANY}&page_size=50")
    return {e["id"]: e for e in d["results"]}

def scrape(days=14):
    today = datetime.date.today()
    mn, mx = today.isoformat(), (today + datetime.timedelta(days)).isoformat()
    offers, url = [], f"{API}/offer/?company={COMPANY}&min_date={mn}&max_date={mx}&page_size=100"
    while url:
        d = http_json(url); offers += d["results"]; url = (d.get("links") or {}).get("next")
        if url and url.startswith("https://api.production.bsport.io/book/"): url = url.replace("/book/v1/", "/api/v1/")
    est = _establishments(); coaches = _coaches()
    metas = json.load(open(META_CACHE)) if os.path.exists(META_CACHE) else {}
    rows = []
    for o in offers:
        if o.get("manager_only") or not o.get("available", True): continue
        e = est.get(o.get("establishment_override") or o["establishment"], {})
        loc = e.get("location", {})
        st = datetime.datetime.fromisoformat(o["date_start"]).astimezone()
        et = st + datetime.timedelta(minutes=o["duration_minute"])
        coach = _coach(o.get("coach_override") or o["coach"], coaches)
        raw = o.get("name_override") or o["activity_name"]
        # 'Teacher - Style' is Base's naming convention
        parts = re.split(r"\s+-\s*|\s*-\s+", raw, maxsplit=1)   # Base convention: 'Teacher - Class'
        if len(parts) == 2:
            cls = parts[1].strip()
            if not coach["name"]: coach = {"name": parts[0].strip(), "instagram": ""}
        else:
            cls = raw.strip()
        meta = _meta_level(o["meta_activity"], metas)
        lm = LEVEL_RE.search(cls)
        level = meta["level"] or (lm.group(0) if lm else "")
        kind = "Course / workshop" if re.search(r"workshop|course|intensive|masterclass|flashmob", raw, re.I) else "Drop-in"
        credits = o.get("credit_price_override") or o.get("credit_price") or 0
        rows.append(ClassRow(
            school="Base Dance Studios", class_name=cls, style_raw=re.sub(r"\b(beginners?|improvers?|intermediate|advanced|all levels?)\b", "", cls, flags=re.I).strip(" -–&") or cls,
            level_raw=level, date=st.date().isoformat(), start_time=st.strftime("%H:%M"), end_time=et.strftime("%H:%M"),
            duration_min=o["duration_minute"], teacher=coach["name"], teacher_instagram=coach["instagram"],
            venue=f"Base – {e.get('title','')}".strip(" –"), address=f"{loc.get('address_line_1','')}, {loc.get('address_line_2','')}, London".replace(", ,", ","),
            postcode=loc.get("zipcode", ""), nearest_tube=nearest_stations(loc.get("zipcode", ""), loc.get("latitude"), loc.get("longitude")),
            price=(f"£12–15 ({credits} Base credit{'s' if credits != 1 else ''})" if credits else ""), price_note="1 Base credit = £12–15 depending on pack (per Lucy, Sep 2026); sold via the Base app",
            drop_in_or_course=kind, booking_url="https://www.basedancestudios.com/book-your-class",
            source_url="https://www.basedancestudios.com/weekly-timetable-2", description=(o.get("description_override") or meta["description"])[:600],
            extra={"spots_left": (o.get("effectif") or 0) - (o.get("validated_booking_count") or 0), "full": o.get("full")}))
    return rows
