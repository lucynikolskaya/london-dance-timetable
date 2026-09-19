"""Precompute public-transport minutes from every London postcode district (outcode) to every venue.
Output: site/travel.json  {outcode: {VENUEPOSTCODE: minutes|null}}  — lets the website filter by travel time
without calling any API from the browser."""
import json, os, re, sys, time, urllib.request, urllib.parse, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scrapers.common import http_json, VENUE_CACHE

OUTCODES = ([f"E{i}" for i in range(1, 21)] + ["E1W","E20"] + [f"EC{i}" for i in range(1, 5)] + ["EC1A","EC1M","EC1N","EC1R","EC1V","EC1Y","EC2A","EC2M","EC2N","EC2R","EC2V","EC2Y","EC3A","EC3M","EC3N","EC3R","EC3V","EC4A","EC4M","EC4N","EC4R","EC4V","EC4Y"]
            + [f"N{i}" for i in range(1, 23)] + ["N1C","N1P"] + [f"NW{i}" for i in range(1, 12)] + [f"SE{i}" for i in range(1, 29)] + ["SE1P"]
            + [f"SW{i}" for i in range(1, 21)] + ["SW1A","SW1E","SW1H","SW1P","SW1V","SW1W","SW1X","SW1Y"] + [f"W{i}" for i in range(1, 15)]
            + ["W1A","W1B","W1C","W1D","W1F","W1G","W1H","W1J","W1K","W1S","W1T","W1U","W1W"] + ["WC1","WC2","WC1A","WC1B","WC1E","WC1H","WC1N","WC1R","WC1V","WC1X","WC2A","WC2B","WC2E","WC2H","WC2N","WC2R"]
            + [f"BR{i}" for i in range(1, 8)] + [f"CR{i}" for i in range(0, 9)] + [f"DA{i}" for i in range(1, 19)] + [f"EN{i}" for i in range(1, 6)] + [f"HA{i}" for i in range(0, 10)]
            + [f"IG{i}" for i in range(1, 12)] + [f"KT{i}" for i in range(1, 10)] + [f"RM{i}" for i in range(1, 15)] + [f"SM{i}" for i in range(1, 8)] + [f"TW{i}" for i in range(1, 15)] + [f"UB{i}" for i in range(1, 11)] + [f"WD{i}" for i in range(3, 8)])
OUTCODES = list(dict.fromkeys(OUTCODES))

def outcode_centre(oc):
    try:
        r = http_json(f"https://api.postcodes.io/outcodes/{oc}")["result"]
        return (r["latitude"], r["longitude"])
    except Exception:
        return None

def journey(a, b):
    url = f"https://api.tfl.gov.uk/Journey/JourneyResults/{a[0]},{a[1]}/to/{b[0]},{b[1]}?" + urllib.parse.urlencode(
        {"mode": "tube,overground,dlr,elizabeth-line,national-rail,bus,walking", "journeyPreference": "leasttime", "timeIs": "Departing", "time": "1830"})
    for attempt in range(4):
        try:
            j = http_json(url)
            durs = [x["duration"] for x in j.get("journeys", []) if isinstance(x.get("duration"), (int, float))]
            return min(durs) if durs else None
        except Exception as e:
            if "429" in str(e): time.sleep(8 * (attempt + 1)); continue
            return None
    return None

def main():
    venues = {k: (v["lat"], v["lon"]) for k, v in json.load(open(VENUE_CACHE)).items() if v.get("lat")}
    out_path = "site/travel.json"
    result = json.load(open(out_path)) if os.path.exists(out_path) else {}
    todo = [oc for oc in OUTCODES if oc not in result or any(pc not in result[oc] for pc in venues)]
    print(f"{len(venues)} venues, {len(todo)} outcodes to do", flush=True)
    def work(oc):
        c = outcode_centre(oc)
        if not c: return oc, None
        row = result.get(oc, {})
        for pc, ll in venues.items():
            if pc not in row: row[pc] = journey(c, ll)
        return oc, row
    with cf.ThreadPoolExecutor(3) as ex:
        for i, (oc, row) in enumerate(ex.map(work, todo), 1):
            if row is not None: result[oc] = row
            if i % 5 == 0 or i == len(todo):
                json.dump(result, open(out_path, "w"), separators=(",", ":")); print(f"{i}/{len(todo)} {oc}", flush=True)
    json.dump(result, open(out_path, "w"), separators=(",", ":"))
    print("done", len(result), "outcodes")

if __name__ == "__main__":
    main()
