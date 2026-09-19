"""Build 'London dance timetable.xlsx' from data/classes.json"""
import json, datetime, collections
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

d = json.load(open("data/classes.json")); rows = d["classes"]
COLS = [("date","Date",11),("weekday","Day",5),("start_time","Start",7),("end_time","End",7),("duration_min","Min",6),
        ("school","School",22),("class_name","Class name (as the school writes it)",42),
        ("style_group","Style group",22),("style_raw","Style (school's wording)",24),
        ("level_group","Level group",13),("level_raw","Level (school's wording)",18),("audience","Kids/Teens",10),
        ("teacher","Teacher",24),("teacher_instagram","Teacher Instagram",30),("venue","Venue / room",30),
        ("address","Address",40),("postcode","Postcode",10),("nearest_tube","Nearest stations (lines)",48),("price","Price",22),
        ("price_note","Price note",34),("drop_in_or_course","Drop-in / course",16),("cancelled","Cancelled",9),("style_review","Needs review",14),
        ("booking_url","Booking link",40),("source_url","Source page",36),("description","Description",60)]
F = "Arial"
wb = Workbook(); ws = wb.active; ws.title = "All classes"
hdr_fill = PatternFill("solid", fgColor="1F1F1F"); hdr_font = Font(name=F, bold=True, color="FFFFFF", size=10)
ws.append([c[1] for c in COLS])
for i, c in enumerate(COLS, 1):
    cell = ws.cell(row=1, column=i); cell.fill = hdr_fill; cell.font = hdr_font; cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.column_dimensions[get_column_letter(i)].width = c[2]
ws.row_dimensions[1].height = 30
for r in rows:
    r = dict(r); r["weekday"] = datetime.date.fromisoformat(r["date"]).strftime("%a"); r["cancelled"] = "yes" if r["cancelled"] else ""
    ws.append([r.get(k, "") for k, _, _ in COLS])
for row in ws.iter_rows(min_row=2):
    for c in row: c.font = Font(name=F, size=10); c.alignment = Alignment(vertical="top")
link_cols = [i+1 for i,c in enumerate(COLS) if c[0] in ("booking_url","source_url")]
for row in ws.iter_rows(min_row=2, min_col=min(link_cols), max_col=max(link_cols)):
    for c in row:
        if c.value: c.hyperlink = c.value; c.font = Font(name=F, size=10, color="0563C1", underline="single")
ws.freeze_panes = "F2"
for i, c in enumerate(COLS, 1):
    if c[0] in ("style_group", "level_group"):
        for cell in ws.iter_rows(min_row=2, min_col=i, max_col=i):
            cell[0].fill = PatternFill("solid", fgColor="EAF3FF")
tab = Table(displayName="Classes", ref=f"A1:{get_column_letter(len(COLS))}{len(rows)+1}")
tab.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=True); ws.add_table(tab)

# ---- Schools sheet (counts by formula) ----
s2 = wb.create_sheet("Schools")
meta = collections.OrderedDict()
for r in rows:
    m = meta.setdefault(r["school"], {"venues": set(), "src": r["source_url"], "first": r["date"], "last": r["date"], "styles": set()})
    m["venues"].add(r["venue"].split(" – ")[0]); m["last"] = max(m["last"], r["date"]); m["first"] = min(m["first"], r["date"]); m["styles"].add(r["style_raw"])
platform = {"Pineapple Dance Studios":"Mindbody widget","Danceworks":"Mindbody widget","The Manor LDN":"Lemonbar API","MVMT (The Manor LDN)":"Lemonbar API",
            "Base Dance Studios":"bsport API","XY Studio":"Bookwhen","Studio 808":"Bookwhen","K-pop in London":"Bookwhen","DGC Dance":"Bookwhen","Lumix (LUM3X)":"Bookwhen"}
s2.append(["School","Booking platform (data source)","Venues seen","Classes in table","First date","Last date","Distinct style labels","Source page"])
for i in range(1, 9):
    c = s2.cell(row=1, column=i); c.fill = hdr_fill; c.font = hdr_font
for i, (sch, m) in enumerate(meta.items(), start=2):
    s2.append([sch, platform.get(sch, ""), ", ".join(sorted(m["venues"])), f"=COUNTIF('All classes'!A:A,A{i})", m["first"], m["last"], len(m["styles"]), m["src"]])
s2.append(["TOTAL", "", "", f"=SUM(D2:D{len(meta)+1})", "", "", "", ""])
for row in s2.iter_rows(min_row=2):
    for c in row: c.font = Font(name=F, size=10)
for col, w in zip("ABCDEFGH", [26, 26, 46, 16, 11, 11, 18, 50]): s2.column_dimensions[col].width = w

# ---- Notes sheet ----
s3 = wb.create_sheet("Notes")
notes = [
 f"Generated {d['generated_at']} from live school data. Window: today + 14 days (Pineapple and Danceworks only publish 7 days ahead).",
 "Style group and Level group (blue columns) are Lucy's groupings, locked in data/level_groups.csv and data/style_groups.csv. The school's own wording sits next to each.",
 "Style groups: Jazz Funk / Commercial, Hip-Hop / Street Styles, Ballet, Heels, Contemporary, K-Pop, Jazz, Latin & Ballroom, Musical Theatre, Afro Dancehall & Twerk, Fitness & Conditioning, Tap, Bollywood & World. Kids/Teens is a separate flag, not a style.",
 "Needs review = the school used a label not yet in the locked mappings; a keyword rule guessed the group and Lucy should confirm it.",
 "Where a school gives no level for a class, Level is set to 'All Level' (Lucy's rule). Base levels come from the 'Level:' line in each class description.",
 "Teacher is always in its own column. Pineapple/Danceworks: from the widget's staff field (full name). Base: from the bsport coach record (with Instagram). Bookwhen schools: parsed from the class title.",
 "MVMT classes are sold in credits: 1 credit = £15 single, cheaper in packs (10 for £137.50, 20 for £265). Price column shows the credits plus the single-credit price.",
 "Base sells classes as credits through its app; 1 credit costs £12–15 depending on the pack (figure supplied by Lucy, Sep 2026).",
 "Bookwhen schools (XY Studio, Studio 808, K-pop in London, DGC, Lumix): some classes are pass-only; then Price shows the cheapest per-class pass price.",
 "Nearest stations come from TfL's StopPoint API around the venue postcode: the two nearest, plus any others within 600 m (max 4), with their lines in brackets. On the website each line gets its official colour.",
 "Teacher Instagram is filled only where the source provides it (Base coach records, XY Studio titles). Nothing is guessed.",
 "Cancelled = 'yes' when the school marks a class cancelled at scrape time (currently none).",
 "Sort order: date, then start time, then a fixed school order (Pineapple, Danceworks, The Manor, MVMT, Base, XY Studio, Studio 808, K-pop in London, DGC, Lumix).",
]
s3.column_dimensions["A"].width = 140
for n in notes:
    s3.append([n]); s3.cell(row=s3.max_row, column=1).font = Font(name=F, size=10); s3.cell(row=s3.max_row, column=1).alignment = Alignment(wrap_text=True)
out = "London dance timetable.xlsx"; wb.save(out); print("saved", out, len(rows), "rows")
