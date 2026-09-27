"""Maps each school's raw level/style wording to Lucy's groups.
Locked decisions live in data/level_groups.csv and data/style_groups.csv; keyword rules cover labels never seen before
(those rows are flagged needs_review so Lucy can confirm them)."""
import csv, os, re
from .common import DATA_DIR

RULES = [
    (r"k[- ]?pop", "K-Pop"),
    (r"heels?\b|heel[’']ography|heelsup", "Heels"),
    (r"\btap\b", "Tap"),
    (r"pointe|ballet|cecchetti|floor barre", "Ballet"),
    (r"musical theatre|theatre jazz|broadway|hamilton|les mis|showgirl|dance for actors|audition ready|fosse|industry jazz", "Musical Theatre"),
    (r"burlesque|sensual jazz", "Jazz"),
    (r"contemporary|lyrical|graham|horton|cunningham|floorwork|experimental|moveslikewaters", "Contemporary"),
    (r"\bjazz\b(?!\s*funk)|jazz styles|jazz technique|jazz fusion|jazz pop", "Jazz"),
    (r"jazz\s*funk|jazzfunk", "Jazz Funk / Commercial"),
    (r"bolly|bhangra|semi.?classical|south asian|capoeira|belly ?dance", "Bollywood & World"),
    (r"vogu|waack|popping|poppin|locking|breaking|krump|waving|shuffl|house\b|frame up|old ?way|new way|street|battle|80s/90s|foundation", "Hip-Hop / Street Styles"),
    (r"michael jackson|\bmj\b", "Jazz Funk / Commercial"),
    (r"afro|amapiano|dancehall|azonto|twerk", "Afro, Dancehall & Twerk"),
    (r"salsa|bachata|reggaeton|latin|ballroom|tango|samba|strictly|line danc|kizomba|zouk", "Latin & Ballroom"),
    (r"stepper|stepping", "Fitness & Conditioning"),
    (r"flamenco|andalusian", "Latin & Ballroom"),
    (r"belly ?dance", "Bollywood & World"),
    (r"hula|folk|line danc", "World & Other"),
    (r"zumba|yoga|stretch|barre|pilates|hiit|cardio|aerobic|tumbling|conditioning|posture|warm up|lengthen|sculpt|fitness|workout|acro", "Fitness & Conditioning"),
    (r"hip.?hop|smooth|rnb|r&b|urban|soul", "Hip-Hop / Street Styles"),
    (r"commercial|\bpop\b(?![- ]?up)|tiktok|cheer|feminine|hot girl|performance|stage", "Jazz Funk / Commercial"),
    (r"choreo|artist class|masterclass|pop-?up|workshop|signature|class with", "Jazz Funk / Commercial"),
    (r"singing|acting", "Not dance"),
]
KIDS = re.compile(r"\bkids?\b|teens?\b|children|baby|reception|\(\d+-\d+yrs?\)", re.I)


def norm_name(school, class_name):
    if school in ("XY Studio", "Studio 808", "K-pop in London", "DGC Dance", "Lumix (LUM3X)"): return ""
    n = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", class_name)
    n = re.sub(r"\b(absolute\s+)?(beginners?|improvers?|intermediate|advanced|professional|pro|elementary|general|open|all levels?)\b", "", n, flags=re.I)
    n = re.sub(r"\bfor\s*$|\s*[-–:]\s*$", "", n.strip())
    return re.sub(r"\s+", " ", n).strip(" -–:/")

def _first_hit(text):
    for pat, grp in RULES:
        if re.search(pat, text.lower()): return grp
    return ""

GENERIC = {"Jazz Funk / Commercial"}   # what the catch-all choreography/pop-up rule lands on
def style_by_rules(category, name):
    name_hit, cat_hit = _first_hit(name), _first_hit(category)
    # a name like "POP-UP" or "Workshop" carries no style, so the school's own category wins
    if name_hit in GENERIC and cat_hit and cat_hit != name_hit and not re.search(r"commercial|jazz ?funk|choreo", name, re.I):
        return cat_hit
    return name_hit or cat_hit or "Other"

def audience(category, name):
    return "Kids/Teens" if KIDS.search(name) or KIDS.search(category) else ""

def _load():
    lv, st = {}, {}
    p = os.path.join(DATA_DIR, "level_groups.csv")
    if os.path.exists(p):
        for r in csv.DictReader(open(p)): lv[(r["school"], r["level_as_school_writes_it"].strip().lower())] = r["your_group"]
    p = os.path.join(DATA_DIR, "style_groups.csv")
    if os.path.exists(p):
        for r in csv.DictReader(open(p)): st[(r["school"], r["category_raw"].strip().lower(), r["class_name_normalised"].strip().lower())] = r["style_group"]
    return lv, st

LEVEL_FALLBACK = [(r"absolute|beginner|\bbeg\b|rookie|foundation|intro", "Beginner"), (r"beg.{0,3}/.{0,3}int|elem/int|improver", "Beg/Int"),
                  (r"int.{0,3}/.{0,3}adv", "Int/Adv"), (r"adv.{0,3}/.{0,3}pro", "Adv/Pro"), (r"\bpro\b|professional", "Pro"),
                  (r"adv", "Advanced"), (r"\bint\b|intermediate", "Intermediate"), (r"all|open|general|gen\b|mixed", "All Level")]

def apply(rows):
    lv, st = _load()
    for r in rows:
        key = (r.school, (r.level_raw or "").strip().lower())
        if key in lv: r.extra["level_group"] = lv[key]; r.extra["level_review"] = ""
        else:
            g = next((grp for pat, grp in LEVEL_FALLBACK if re.search(pat, r.level_raw.lower())), "All Level") if r.level_raw else "All Level"
            r.extra["level_group"] = g; r.extra["level_review"] = "new level label" if r.level_raw else ""
        nn = norm_name(r.school, r.class_name)
        skey = (r.school, (r.style_raw or "").strip().lower(), nn.lower())
        if skey in st: r.extra["style_group"] = st[skey]; r.extra["style_review"] = ""
        else:
            r.extra["style_group"] = style_by_rules(r.style_raw, nn or r.style_raw); r.extra["style_review"] = "new style label"
        # ARC files its children's classes under a series, not in the title,
        # so a scraper that already knows the answer keeps it.
        r.extra["audience"] = r.extra.get("audience") or audience(r.style_raw, r.class_name)
        # K-Pop: schools rarely grade these classes, and an ungraded one is open to
        # everybody. But the school's own word comes first, always: this only fills
        # a silence. K-pop in London and ARC do grade their classes, and saying
        # "All Level" over an explicit Int/Adv sends people to the wrong room.
        if r.extra["style_group"] == "K-Pop" and not (r.level_raw or "").strip():
            r.extra["level_group"] = "All Level"
    return rows
