"""First-pass style grouping: keyword rules over class name first, then the school's category tag."""
import csv, re

# (regex, group) — checked in order; first match on the class name wins, others become the 'alternative'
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
    (r"bolly|bhangra|semi.?classical|south asian", "Bollywood & World"),
    (r"vogu|waack|popping|poppin|locking|breaking|krump|waving|shuffl|house\b|frame up|old ?way|new way|street|battle|80s/90s", "Hip-Hop / Street Styles"),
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

def suggest(category, name):
    text = f"{name} || {category}".lower()
    hits = []
    for pat, grp in RULES:
        if re.search(pat, name.lower()) and grp not in hits: hits.append(grp)
    if not hits:                                  # fall back to the school's category tag
        for pat, grp in RULES:
            if re.search(pat, category.lower()) and grp not in hits: hits.append(grp)
    cat_hint = next((g for p, g in RULES if re.search(p, category.lower())), "")
    if not hits: hits = [cat_hint] if cat_hint else ["?? please decide"]
    main, alt = hits[0], (hits[1] if len(hits) > 1 else "")
    audience = "Kids/Teens" if KIDS.search(name) or KIDS.search(category) else ""
    return main, alt, audience

rows = list(csv.DictReader(open("styles_raw_to_group.csv")))
out = []
for r in rows:
    main, alt, aud = suggest(r["style_or_category_as_school_writes_it"], r["class_name_as_school_writes_it"] or r["style_or_category_as_school_writes_it"])
    out.append({**r, "suggested_group": main, "alternative_group": alt, "audience_flag": aud, "your_decision": ""})
with open("styles_suggested_groups.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=[k for k in out[0].keys() if k != "your_style_group"]); w.writeheader()
    for o in out: o.pop("your_style_group", None); w.writerow(o)
import collections
print(collections.Counter(o["suggested_group"] for o in out).most_common())
print("\nwith alternative:", sum(1 for o in out if o["alternative_group"]))
print("\n-- rows needing a decision or with an alternative --")
for o in out:
    if o["suggested_group"].startswith("??") or o["alternative_group"]:
        print(f"{o['school'][:10]:10s}| {o['style_or_category_as_school_writes_it'][:24]:24s}| {o['class_name_as_school_writes_it'][:40]:40s}| {o['suggested_group']:26s}| alt: {o['alternative_group']}")
