"""Match Instagram 'following' search results to teacher names. Accept only when the display name or handle
clearly resembles the teacher's name; everything else goes to a review list."""
import json, re, sys, csv, unicodedata
def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s).split()
def score(query, handle, name):
    q = norm(query); h = re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", handle).encode("ascii","ignore").decode().lower()); n = norm(name)
    if not q: return 0
    # all query words appear in display name
    if all(any(w == t or (len(w) > 3 and w in t) for t in n) for w in q): return 3
    # surname (last word) + first initial in handle, or both first & last in handle
    first, last = q[0], q[-1]
    if len(q) > 1 and first in h and last in h: return 3
    if len(q) > 1 and last in h and len(last) > 4 and first[0] in h: return 2
    if len(q) == 1 and (first in h or first in " ".join(n)): return 2
    if len(q) > 1 and (last in " ".join(n) or (len(first) > 3 and first in h)): return 1
    return 0
results = json.load(open(sys.argv[1])); school = sys.argv[2]
accepted, review = [], []
for q, res in results.items():
    best = max(((score(q, r["h"], r["n"]), r) for r in res), key=lambda x: x[0], default=(0, None))
    if best[1] and best[0] >= 2: accepted.append((q, best[1]["h"], best[1]["n"]))
    elif best[1] and best[0] == 1: review.append((q, best[1]["h"], best[1]["n"]))
print(f"{school}: accepted {len(accepted)}, review {len(review)}, none {len(results)-len(accepted)-len(review)}")
with open("data/teacher_instagram.csv", "a", newline="") as f:
    w = csv.writer(f)
    for q, h, n in accepted: w.writerow([q, school, f"https://www.instagram.com/{h}/"])
with open("data/ig_review.csv", "a", newline="") as f:
    w = csv.writer(f)
    for q, h, n in review: w.writerow([school, q, h, n])
for q, h, n in review: print("  REVIEW:", q, "->", h, "|", n)
