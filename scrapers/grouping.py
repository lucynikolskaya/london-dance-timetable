"""Maps each school's raw level/style wording to Lucy's groups.
Locked decisions live in data/level_groups.csv and data/style_groups.csv; keyword rules cover labels never seen before
(those rows are flagged needs_review so Lucy can confirm them)."""
import csv, os, re
from .common import DATA_DIR

# Waacking is its own thing, out of the LA funk clubs rather than hip-hop, and it
# gets spelled four ways in the wild: waacking, whacking, wacking, waaking. There
# is a fifth, "waking", which is also an ordinary English word, so it only counts
# when nobody is waking up: a "Waking Up Flow" is a yoga class.
#
# The same pattern appears in two rules on purpose. Waacking earns its own filter
# entry, and it still belongs under street styles, so a class lands in both.
WAACK = r"waack|waak|whackin|\bwhack\b|wackin|\bwack\b|\bwaking\b(?!\s*up)"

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
    (WAACK, "Waacking"),
    (WAACK + r"|vogu|popping|poppin|locking|breaking|krump|waving|shuffl|house\b|frame up|old ?way|new way|street|battle|80s/90s|foundation", "Hip-Hop / Street Styles"),
    (r"michael jackson|\bmj\b", "Jazz Funk / Commercial"),
    (r"afro|amapiano|dancehall|azonto|twerk|kuduro|baile funk|brazilian funk|waistline|whin(?:e|ing)", "Afro, Dancehall & Twerk"),
    (r"salsa|bachata|regg?aeton|raggaeton|latin|ballroom|tango|samba|strictly|line danc|kizomba|zouk", "Latin & Ballroom"),
    (r"stepper|stepping", "Fitness & Conditioning"),
    (r"flamenco|andalusian", "Latin & Ballroom"),
    (r"belly ?dance", "Bollywood & World"),
    (r"hula|folk|line danc", "World & Other"),
    (r"zumba|yoga|stretch|barre|pilates|hiit|cardio|aerobic|tumbling|conditioning|posture|warm up|lengthen|sculpt|fitness|workout|acro|circuit|step.?bands|glute", "Fitness & Conditioning"),
    (r"hip.?hop|smooth|rnb|r&b|urban|soul", "Hip-Hop / Street Styles"),
    (r"commercial|(?<!k[- ])\bpop\b(?![- ]?up)|tiktok|cheer|feminine|hot girl|performance|stage", "Jazz Funk / Commercial"),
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

def _all_hits(text):
    """Every group the wording points at, in rule order. A class really can be two
    things at once: "Street & Afro" is both, and so is "Commercial Hip Hop"."""
    out = []
    for pat, grp in RULES:
        if re.search(pat, text.lower()) and grp not in out: out.append(grp)
    return out

_CHOREO_ONLY = re.compile(r"choreo", re.I)

def style_groups(category, name):
    """All the groups a class belongs in, the primary one first."""
    primary = style_by_rules(category, name)
    hits = _all_hits(name) or _all_hits(category)
    groups = [primary] + [g for g in hits if g != primary]
    # A class called only "Choreography" could as easily be commercial or street,
    # and Lucy would rather it turned up under both than be filed under a guess.
    if set(groups) == {"Jazz Funk / Commercial"} and _CHOREO_ONLY.search(f"{name} {category}"):
        groups.append("Hip-Hop / Street Styles")
    return [g for g in groups if g and g != "Other"] or ["Other"]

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

# Order matters: a label naming two levels has to be read as the pair it is.
# "BEG/INT" matched the plain beginner rule first and was filed as Beginner,
# which only stayed hidden because every school using it was already locked.
LEVEL_FALLBACK = [(r"beg.{0,3}/.{0,3}int|elem/int|improver", "Beg/Int"),
                  (r"int.{0,3}/.{0,3}adv", "Int/Adv"), (r"adv.{0,3}/.{0,3}pro", "Adv/Pro"),
                  (r"absolute|beginner|\bbeg\b|rookie|foundation|intro", "Beginner"),
                  (r"\bpro\b|professional", "Pro"), (r"adv", "Advanced"),
                  (r"\bint\b|intermediate", "Intermediate"),
                  (r"all|open|general|gen\b|mixed", "All Level")]

# ---------- absolute beginners ----------
# Schools rarely grade a class "absolute beginner"; they say it in the blurb,
# "open to beginners and absolute beginners". That welcome is what a first-timer
# is actually looking for, so it earns its own group.
#
# The wording cuts both ways, though: "not suitable for absolute beginners" and
# "ABSOLUTE BEGINNERS, please try my beginners class on Thursday" use the same
# words to say the opposite, and filing those as beginner-friendly would send a
# nervous first-timer into an intermediate ballet class. So a mention only
# counts when nothing just before it takes it back.
ABSOLUTE = "Absolute Beginner"
_WELCOME = re.compile(r"absolute\s*beginner|complete\s*beginner|total\s*beginner|"
                      r"never\s*danced|no\s*(?:prior\s*)?experience|brand\s*new to", re.I)
_DENIED = re.compile(r"\b(?:not|isn'?t|aren'?t)\b[^.!?]{0,40}$|"
                     r"\b(?:un)?suitable\s+for\s+the\s+levels|challenging\s+for[^.!?]{0,20}$|"
                     r"please\s+try[^.!?]{0,40}$|not\s+recommended[^.!?]{0,40}$", re.I)


def welcomes_absolute_beginners(row):
    for text in (row.level_raw, row.class_name, row.description):
        t = text or ""
        for m in _WELCOME.finditer(t):
            if not _DENIED.search(t[max(0, m.start() - 90):m.start()]):
                return True
    return False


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
        # A locked decision says where a class primarily belongs; it does not say it
        # belongs nowhere else. "Street & Afro" is locked to street styles and is
        # still an afro class, so the wording gets to add groups on top.
        primary = r.extra["style_group"]
        # "Other" is what the rules say when they recognise nothing; it is never a
        # second home for a class that already has a real one.
        extra = [g for g in style_groups(r.style_raw, nn or r.style_raw)
                 if g != primary and g != "Other"]
        r.extra["style_groups"] = [primary] + extra if primary else extra
        # ARC files its children's classes under a series, not in the title,
        # so a scraper that already knows the answer keeps it.
        r.extra["audience"] = r.extra.get("audience") or audience(r.style_raw, r.class_name)
        # K-Pop: schools rarely grade these classes, and an ungraded one is open to
        # everybody. But the school's own word comes first, always: this only fills
        # a silence. K-pop in London and ARC do grade their classes, and saying
        # "All Level" over an explicit Int/Adv sends people to the wrong room.
        if r.extra["style_group"] == "K-Pop" and not (r.level_raw or "").strip():
            r.extra["level_group"] = "All Level"
        # A class can be two levels at once the way it can be two styles: one that
        # says "open to beginners and absolute beginners" belongs under both.
        groups = [r.extra["level_group"]]
        if welcomes_absolute_beginners(r) and ABSOLUTE not in groups:
            groups.insert(0, ABSOLUTE)
        r.extra["level_groups"] = [g for g in groups if g]
    return rows
