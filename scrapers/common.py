"""Shared helpers: HTTP, the class record, venue/tube lookup."""
import json, os, re, time, urllib.request, urllib.parse
from dataclasses import dataclass, asdict, field

UA = "Mozilla/5.0 (compatible; LondonDanceTimetable/0.1)"
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
VENUE_CACHE = os.path.join(DATA_DIR, "venues.json")

def http_get(url, headers=None, timeout=40, retries=2):
    h = {"User-Agent": UA}
    if headers: h.update(headers)
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            if attempt == retries: raise
            time.sleep(1.5)

def http_post(url, fields, headers=None, timeout=40, retries=2):
    """Form POST. ARC pages its calendar this way; nothing else needs it yet."""
    body = urllib.parse.urlencode(fields).encode()
    h = {"User-Agent": UA, "Content-Type": "application/x-www-form-urlencoded",
         "X-Requested-With": "XMLHttpRequest"}
    if headers: h.update(headers)
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=body, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception:
            if attempt == retries: raise
            time.sleep(1.5)

def http_json(url, headers=None):
    return json.loads(http_get(url, headers))

@dataclass
class ClassRow:
    school: str
    class_name: str
    style_raw: str
    level_raw: str
    date: str            # YYYY-MM-DD
    start_time: str      # HH:MM local
    end_time: str
    duration_min: int
    teacher: str
    teacher_instagram: str
    venue: str
    address: str
    postcode: str
    nearest_tube: str
    price: str
    price_note: str
    drop_in_or_course: str
    booking_url: str
    source_url: str
    description: str = ""
    extra: dict = field(default_factory=dict)

    def as_dict(self):
        d = asdict(self); d.pop("extra"); return d

# ---------- venue → nearest stations (postcodes.io + TfL) ----------
def _load_cache():
    if os.path.exists(VENUE_CACHE):
        return json.load(open(VENUE_CACHE))
    return {}

def _save_cache(c):
    os.makedirs(DATA_DIR, exist_ok=True)
    json.dump(c, open(VENUE_CACHE, "w"), indent=1, ensure_ascii=False)

_cache = None
LINE_NAMES = {"bakerloo": "Bakerloo", "central": "Central", "circle": "Circle", "district": "District", "hammersmith-city": "Hammersmith & City",
              "jubilee": "Jubilee", "metropolitan": "Metropolitan", "northern": "Northern", "piccadilly": "Piccadilly", "victoria": "Victoria",
              "waterloo-city": "Waterloo & City", "elizabeth": "Elizabeth line", "dlr": "DLR", "london-overground": "Overground",
              "liberty": "Overground", "lioness": "Overground", "mildmay": "Overground", "suffragette": "Overground", "weaver": "Overground", "windrush": "Overground",
              "tram": "Tram", "thameslink": "Thameslink"}

def station_details(postcode, lat=None, lon=None):
    """Structured nearest stations for a postcode: [{name, lines, modes, distance_m}], nearest first. Cached in data/venues.json.
    Always the 2 nearest; more when they are within 600 m (max 4)."""
    global _cache
    if _cache is None: _cache = _load_cache()
    key = re.sub(r"\s+", "", (postcode or "").upper())
    if not key: return []
    if key in _cache and "list" in _cache[key]: return _cache[key]["list"]
    out = []
    try:
        if lat is None:
            pc = http_json(f"https://api.postcodes.io/postcodes/{urllib.parse.quote(key)}")["result"]
            lat, lon = pc["latitude"], pc["longitude"]
        q = urllib.parse.urlencode({"lat": lat, "lon": lon, "radius": 1000,
             "stopTypes": "NaptanMetroStation,NaptanRailStation", "useStopPointHierarchy": "true"})
        sp = http_json(f"https://api.tfl.gov.uk/StopPoint?{q}")
        for s in sorted(sp.get("stopPoints", []), key=lambda x: x.get("distance", 9e9)):
            name = re.sub(r" (Underground|Rail|DLR|Overground) Station$| \(.*\)$| LL$", "", s["commonName"]).strip()
            name = re.sub(r"^London | LL$", "", name).strip()
            modes = [m for m in s.get("modes", []) if m in ("tube", "dlr", "overground", "elizabeth-line", "national-rail", "tram")]
            if not modes: continue
            existing = next((x for x in out if x["name"] == name), None)   # same station, different entrance/mode: merge lines
            lines = []
            for l in s.get("lines", []):
                nm = LINE_NAMES.get(l["id"], l.get("name", ""))
                if nm and nm not in lines and l["id"] not in ("national-rail",) and not l["id"].startswith(("bus", "n")) or nm in LINE_NAMES.values():
                    if nm not in lines and nm in LINE_NAMES.values(): lines.append(nm)
            if "national-rail" in modes and "National Rail" not in lines: lines.append("National Rail")
            if existing:
                existing["lines"] += [l for l in lines if l not in existing["lines"]]
                existing["modes"] += [m for m in modes if m not in existing["modes"]]
                continue
            out.append({"name": name, "lines": lines, "modes": modes, "distance_m": int(s.get("distance", 0))})
        keep = [x for i, x in enumerate(out) if i < 2 or x["distance_m"] <= 600][:4]
        out = keep
    except Exception:
        out = []
    _cache[key] = {"list": out, "lat": lat, "lon": lon}
    _save_cache(_cache)
    return out

def nearest_stations(postcode, lat=None, lon=None):
    """Human-readable: 'Vauxhall (Victoria, National Rail); Pimlico (Victoria)'"""
    return "; ".join(f"{s['name']} ({', '.join(s['lines'])})" if s["lines"] else s["name"] for s in station_details(postcode, lat, lon))

def postcode_from(text):
    m = re.search(r"\b([A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2})\b", (text or "").upper())
    return re.sub(r"\s+", " ", m.group(1)) if m else ""

def clean(s):
    import html
    s = html.unescape(s or "")
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()

# Level words used when a title carries the level inline (Bookwhen schools etc.)
LEVEL_WORDS = r"(absolute beginners?|beginners?|beg|rookie|improvers?|elem(?:entary)?|gen(?:eral)?|int(?:ermediate)?|adv(?:anced)?|pro(?:fessional)?|open|all levels?|all level|mixed)"
LEVEL_RE = re.compile(rf"\b{LEVEL_WORDS}(?:\s*/\s*{LEVEL_WORDS})?\b", re.I)
