"""Read research/fill_log.csv and say how full classes actually got.

The last reading recorded for a class is taken as its final booking count,
because a class leaves the booking feeds once it has started. A class whose
last reading is hours before it began is still filling, so it is only counted
as final when the last reading was within FINAL_WINDOW hours of the start.
"""
import csv, collections, datetime, statistics, sys

LOG = "research/fill_log.csv"
FINAL_WINDOW = 2.0          # hours: a reading closer than this to the start counts as final


def parse_start(s):
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %I:%M %p", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.datetime.strptime(s.strip(), fmt)
        except ValueError:
            pass
    return None


def main():
    try:
        rows = list(csv.DictReader(open(LOG, encoding="utf-8")))
    except FileNotFoundError:
        sys.exit(f"no {LOG} yet — run measure_fill.py first")

    last = {}                                    # class -> its latest reading
    for r in rows:
        key = (r["school"], r["class_id"], r["start_local"])
        seen = datetime.datetime.fromisoformat(r["observed_at"]).replace(tzinfo=None)
        if key not in last or seen > last[key][0]:
            last[key] = (seen, r)

    runs = sorted({r["observed_at"] for r in rows})
    print(f"{len(rows):,} readings over {len(runs)} runs, {runs[0][:16]} to {runs[-1][:16]} UTC")
    print(f"{len(last):,} distinct classes seen\n")

    final = collections.defaultdict(list)
    for (school, _, start_s), (seen, r) in last.items():
        start = parse_start(start_s)
        if not start:
            continue
        gap = (start - seen).total_seconds() / 3600
        if -1 <= gap <= FINAL_WINDOW:            # last look was just before it began
            cap, bk = int(r["capacity"]), int(r["booked"])
            if cap:
                final[school].append((bk, cap))

    if not final:
        print("No class has been observed close enough to its start time yet.")
        print("Keep the hourly job running for a day and run this again.")
        return

    print(f"{'school':26}{'classes':>9}{'avg cap':>9}{'avg booked':>12}{'fill':>8}{'sold out':>10}")
    allp = []
    for school in sorted(final):
        v = final[school]
        cap = statistics.mean(c for _, c in v)
        bk = statistics.mean(b for b, _ in v)
        soldout = sum(1 for b, c in v if b >= c) / len(v)
        allp += v
        print(f"{school:26}{len(v):9}{cap:9.1f}{bk:12.1f}{bk/cap:8.1%}{soldout:10.0%}")
    cap = sum(c for _, c in allp)
    bk = sum(b for b, _ in allp)
    print(f"\nacross all three: {bk:,} booked of {cap:,} places = {bk/cap:.1%} full")
    print("(booking counts only — walk-ins at the door are on top of this)")


if __name__ == "__main__":
    main()
