"""The Manor LDN / MVMT — Lemonbar booking API."""
import json, datetime, urllib.parse
from .common import ClassRow, http_json, nearest_stations

API = "https://api.lemonbar.uk/api"
H = {"Origin": "https://www.themanorldn.com", "Referer": "https://www.themanorldn.com/timetable", "Accept": "application/json"}
ADDRESS = "1st Floor, Unit 5, Clifton House, Clifton Terrace, Finsbury Park, London"
POSTCODE = "N4 3JP"
BUSINESS = {3: "The Manor", 4: "MVMT"}

def _credit_price():
    try:
        prods = http_json(f"{API}/client/products?location_id=1", H)
        items = prods if isinstance(prods, list) else next(v for v in prods.values() if isinstance(v, list))
        single = next((p for p in items if p.get("name") == "1 MVMT Class"), None)
        packs = [p for p in items if "MVMT Classes" in (p.get("name") or "")]
        low = min((float(p["price"]) / int(p["name"].split()[0]) for p in packs), default=None)
        s = f"£{float(single['price']):.0f}" if single else "£15"
        return s, (f"1 MVMT credit = {s} single, from £{low:.2f} in packs" if low else f"1 MVMT credit = {s}")
    except Exception:
        return "£15", "1 MVMT credit = £15 single (price list unavailable at scrape time)"

def scrape(days=14):
    today = datetime.date.today()
    dates = [(today + datetime.timedelta(d)).isoformat() for d in range(days)]
    q = urllib.parse.urlencode({"dates": json.dumps(dates), "location_id": 1})
    data = http_json(f"{API}/admin/booking_sessions?{q}", H)
    tax = http_json(f"{API}/taxonomy", H)
    levels = {x["id"]: x["name"] for x in tax["skill_levels"]}
    styles = {x["id"]: x["name"] for x in tax["styles"]}
    credit_single, credit_note = _credit_price()
    tube = nearest_stations(POSTCODE)
    rows = []
    for date, sessions in data.items():
        for s in sessions:
            if s.get("is_hide_from_customer"): continue
            # Studio 808 rents a Manor slot for its own K-pop classes; those already appear under Studio 808 (Bookwhen), so skip the duplicate
            if (s.get("instructor_name") or "").strip().lower() == "studio 808" or "studio 808" in s["class_name"].lower(): continue
            brand = BUSINESS.get((s.get("business_type_id") or [None])[0], "The Manor")
            st = datetime.datetime.fromisoformat(s["start_date"].replace("Z", "+00:00")).astimezone()
            et = datetime.datetime.fromisoformat(s["end_date"].replace("Z", "+00:00")).astimezone()
            price = float(s.get("retail_price") or 0)
            credits = s.get("mvmt_credit_values") or s.get("business_credit_cost") or 0
            if price > 0:
                price_s, note = f"£{price:g}", ""
            elif credits:
                price_s, note = f"{credit_single} ({credits} MVMT credit{'s' if credits > 1 else ''})", credit_note
            else:
                price_s, note = "", ""
            kind = "Drop-in"
            if s.get("slot_type") == "event" or "pop-up" in s["class_name"].lower() or "intensive" in s["class_name"].lower():
                kind = "Event / pop-up"
            teacher = s.get("instructor_name") or ""
            if teacher.lower().startswith("cover - "):
                teacher = teacher[8:].strip()
                note = (note + " (cover teacher)").strip()
            rows.append(ClassRow(
                school=f"{brand} (The Manor LDN)" if brand == "MVMT" else "The Manor LDN",
                class_name=s["class_name"].strip(), style_raw=styles.get(s.get("second_class_id"), ""),
                level_raw=levels.get(s.get("skill_level_id"), ""), date=st.date().isoformat(),
                start_time=st.strftime("%H:%M"), end_time=et.strftime("%H:%M"),
                duration_min=int((et - st).total_seconds() // 60), teacher=teacher, teacher_instagram="",
                venue=f"The Manor LDN – {s.get('studio_name') or ''}".strip(" –"), address=ADDRESS, postcode=POSTCODE,
                nearest_tube=tube, price=price_s, price_note=note, drop_in_or_course=kind,
                booking_url="https://www.themanorldn.com/timetable", source_url="https://www.themanorldn.com/timetable",
                description=(s.get("class_description") or "")[:600],
                extra={"spots_available": s.get("spots_available"), "restriction": s.get("restriction")}))
    return rows
