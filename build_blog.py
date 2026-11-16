"""Build the blog from blog/*.html into site/blog/.

Each source file is a fragment: a metadata block, then the article's HTML using
the classes the template styles (h2, p, blockquote, figure/pre, .figs, .step,
.part, .ba). The template adds the site's own chrome, so a post looks like the
rest of dancetimetable.com rather than a page from somewhere else.

    python3 build_blog.py

Writes site/blog/index.html, one page per post, and site/blog/posts.json, which
build_seo.py reads so the posts reach sitemap.xml.
"""
import datetime, html, json, pathlib, re

SITE = "https://dancetimetable.com"
SRC = pathlib.Path("blog")
OUT = pathlib.Path("site/blog")

META = re.compile(r"<!--\s*meta\s*(.*?)-->", re.S)


def _e(s):
    return html.escape(str(s or ""), quote=True)


# ---------------------------------------------------------------- the chrome
def tabs(current):
    """The site's navigation, with one tab marked as the page you are on."""
    items = [("/timetable", "All classes timetable", "Classes", ""),
             ("/groups", "Find your dance group", "Groups", ""),
             ("/studios", "Studios for rent", "Studios", ""),
             ("/blog/", "Build diary", "Diary", "blog"),
             ("/about", "About", "About", "about")]
    out = []
    for href, full, short, key in items:
        cur = ' aria-current="page"' if key and key == current else ""
        out.append(f'<a href="{href}"{cur}><span class="full">{full}</span>'
                   f'<span class="short">{short}</span></a>')
    return "\n    ".join(out)


HEAD = """<!doctype html>
<html lang="en-GB">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{title_tag}</title>
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<meta name="theme-color" content="#14140F">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="London Dance Timetable">
<meta property="og:url" content="{url}">
<meta property="og:title" content="{og_title}">
<meta property="og:description" content="{summary}">
<meta property="og:image" content="{site}/img/og-cover.jpg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<link rel="canonical" href="{url}">
<meta name="description" content="{summary}">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Anton&family=Barlow+Condensed:wght@500;600;700&family=Archivo:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;600&display=swap">
<style>
{css}
</style>
"""

CSS = """/* The timetable's palette, set for reading rather than scanning. */
:root{color-scheme:light;
  --bg:#F2EFE4; --surface:#FBF9F2; --ink:#14140F; --muted:#6C6A5E; --line:#DED9C7; --line-strong:#C3BDA8;
  --bar:#141410; --bar-ink:#F6F4EA;
  --lime:#C8F24E; --lime-ink:#14140F; --accent:#D8215C;
  --code-bg:#17170F; --code-ink:#E8E6D8; --code-dim:#8E8C7C;
  --display:"Anton","Arial Narrow",Impact,sans-serif;
  --cond:"Barlow Condensed","Arial Narrow",Arial,sans-serif;
  --body:"Archivo","Helvetica Neue",Arial,sans-serif;
  --mono:"IBM Plex Mono",ui-monospace,SFMono-Regular,Menlo,monospace;
}
*{box-sizing:border-box}
html,body{overflow-x:clip;max-width:100%}
body{background:var(--bg);color:var(--ink);font-family:var(--body);font-size:17px;line-height:1.62;margin:0;-webkit-font-smoothing:antialiased}
a{color:inherit}
.wrap{max-width:1260px;margin:0 auto;padding-inline:20px}
@media (max-width:560px){.wrap{padding-inline:16px}body{font-size:16px}}

/* top bar, identical to every other tab */
.topbar{position:sticky;top:0;z-index:30;background:var(--bar);color:var(--bar-ink);padding-top:env(safe-area-inset-top,0px)}
.topbar .wrap{display:flex;align-items:center;justify-content:space-between;gap:16px;min-height:62px;flex-wrap:wrap}
.wordmark{font-family:var(--display);font-size:23px;letter-spacing:.015em;text-transform:uppercase;text-decoration:none;line-height:1;display:inline-flex;align-items:center;gap:7px;padding-block:12px}
.wordmark i{width:9px;height:9px;border-radius:50%;background:var(--lime);display:inline-block;font-style:normal}
.tabs{display:flex;gap:22px;align-items:center;padding-bottom:2px}
.tabs a{font-size:13.5px;font-weight:500;text-decoration:none;color:#A8A79C;white-space:nowrap;padding-block:12px;border-bottom:2.5px solid transparent;transition:color .15s}
.tabs a:hover{color:var(--bar-ink)}
.tabs a[aria-current]{color:var(--bar-ink);border-bottom-color:var(--lime)}
.tabs .short{display:none}
@media (max-width:700px){.tabs .full{display:none}.tabs .short{display:inline}}
@media (max-width:560px){
  .topbar .wrap{min-height:0;padding-block:4px}
  .wordmark{font-size:19px;padding-block:9px}
  .tabs{gap:18px;width:100%;border-top:1px solid #2A2A22;overflow-x:auto;scrollbar-width:none;
    margin-inline:-16px;padding-inline:16px}
  .tabs::-webkit-scrollbar{display:none}
  .tabs a{font-size:12.5px;padding-block:9px;flex:0 0 auto}
}

/* masthead */
.mast{background:var(--bar);color:var(--bar-ink);padding-block:clamp(20px,3.4vw,44px)}
.kicker{font-family:var(--mono);font-size:11.5px;letter-spacing:.14em;text-transform:uppercase;color:#A8A79C;display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center}
.kicker b{color:var(--bar-ink);font-weight:600}
.kicker .dot{width:6px;height:6px;border-radius:50%;background:var(--lime);display:inline-block}
.mast h1.long{font-size:clamp(28px,4.6vw,46px);max-width:26ch}
.mast h1{font-family:var(--display);font-size:clamp(32px,6.4vw,62px);line-height:.95;letter-spacing:.005em;text-transform:uppercase;margin:14px 0 0;max-width:22ch;text-wrap:balance}
.mast .standfirst{font-size:clamp(16px,2.1vw,19px);color:#D7D5C8;margin:14px 0 0;max-width:52ch;line-height:1.5}
.mast .backlink{font-size:13px;color:#A8A79C;text-decoration:none;display:inline-block;margin-top:18px}
.mast .backlink:hover{color:var(--lime)}

/* the article itself, on a narrow measure */
.article{max-width:730px;padding-block:34px 10px}
.article > p{margin:0 0 20px;max-width:64ch}
.article h2{font-family:var(--display);font-size:clamp(22px,3.3vw,30px);text-transform:uppercase;letter-spacing:.01em;line-height:1.08;margin:44px 0 8px;text-wrap:balance}
.article h3{font-family:var(--body);font-weight:600;font-size:17px;margin:26px 0 6px}
.article ul,.article ol{margin:0 0 20px;padding:0;list-style:none;display:flex;flex-direction:column;gap:10px;max-width:64ch}
.article li{position:relative;padding-left:20px;line-height:1.55}
.article li::before{content:"";position:absolute;left:0;top:10px;width:7px;height:7px;border-radius:50%;background:var(--lime)}
strong{font-weight:600}
em{font-style:normal;background:linear-gradient(transparent 62%,var(--lime) 62%);padding-inline:2px}
.article a{color:var(--ink);text-underline-offset:3px}
.article a:hover{color:var(--accent)}
hr{border:0;border-top:1px solid var(--line);margin:40px 0}

.part{border-top:2px solid var(--ink);margin:56px 0 28px;padding-top:16px}
.part b{display:block;font-family:var(--mono);font-size:11.5px;letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}
.part span{display:block;font-family:var(--display);font-size:clamp(26px,4.4vw,38px);text-transform:uppercase;letter-spacing:.01em;line-height:1.02;margin-top:6px}
.part i{font-style:normal;color:var(--muted)}
.step{font-family:var(--mono);font-size:11.5px;letter-spacing:.13em;text-transform:uppercase;color:var(--muted);display:inline-block;border-bottom:2px solid var(--lime);padding-bottom:3px;margin-top:6px}

blockquote{margin:30px 0;padding:2px 0 2px 18px;border-left:3px solid var(--lime);font-size:clamp(18px,2.5vw,21px);line-height:1.45}
blockquote p{margin:0;max-width:52ch}

.figs{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:2px;background:var(--line);border:1px solid var(--line);margin:28px 0 34px}
.figs > div{background:var(--surface);padding:14px 14px 12px}
.figs b{display:block;font-family:var(--display);font-size:clamp(24px,3.4vw,30px);line-height:1;font-variant-numeric:tabular-nums}
.figs span{display:block;font-size:12.5px;color:var(--muted);margin-top:5px;line-height:1.35}

figure{margin:24px 0}
figure img{display:block;width:100%;height:auto;border:1px solid var(--line);border-radius:10px}
figure figcaption{font-family:var(--mono);font-size:11.5px;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);margin-bottom:7px}
figure img+figcaption,figure:has(img) figcaption{margin:9px 0 0}
pre{background:var(--code-bg);color:var(--code-ink);border-radius:9px;padding:15px 16px;overflow-x:auto;margin:0;
  font-family:var(--mono);font-size:13px;line-height:1.62;-webkit-overflow-scrolling:touch}
code{font-family:var(--mono);font-size:.9em}
p code,li code{background:var(--surface);border:1px solid var(--line);border-radius:4px;padding:1px 5px;font-size:.86em}
pre .c{color:var(--code-dim)}
pre .k{color:var(--lime)}
pre .s{color:#F6C177}

.panel{background:var(--surface);border:1px solid var(--line);border-left:3px solid var(--lime);border-radius:0 10px 10px 0;padding:16px 18px;margin:26px 0;max-width:64ch}
.panel p:last-child{margin:0}
.cta{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 14px;margin:26px 0;padding:16px 18px;
  background:var(--surface);border:1px solid var(--line);border-left:3px solid var(--lime);border-radius:0 10px 10px 0;max-width:64ch}
.cta a{font-family:var(--display);font-size:clamp(22px,3.2vw,28px);text-transform:uppercase;letter-spacing:.01em;text-decoration:none;border-bottom:2px solid var(--lime)}
.cta span{font-size:13.5px;color:var(--muted)}

/* before / after, rebuilt from the two stylesheets */
.ba{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin:26px 0 8px}
@media (max-width:640px){.ba{grid-template-columns:1fr}}
.ba .col h3{font-family:var(--mono);font-size:11.5px;letter-spacing:.11em;text-transform:uppercase;color:var(--muted);margin:0 0 8px;font-weight:600}
.demo{border:1px solid var(--line-strong);border-radius:10px;overflow:hidden}
.v1{background:#F6F6F3;color:#161616;font-size:12px;padding:11px 12px 13px}
.v1 .mark{font-family:var(--display);font-size:15px;text-transform:uppercase}
.v1 .mark i{font-style:normal;color:#D8215C}
.v1 .days{display:flex;gap:7px;margin:10px 0 11px}
.v1 .d{width:29px;height:29px;border-radius:50%;border:1.5px solid #C9C9C2;display:grid;place-items:center;font-family:var(--cond);font-size:14px}
.v1 .d.on{background:#161616;color:#fff;border-color:#161616}
.v1 .row{border-top:1px solid #E2E2DC;padding-top:9px;display:flex;gap:10px}
.v1 .t{font-family:var(--display);font-size:15px;line-height:1}
.v1 .nm{font-weight:700;font-size:12.5px}
.v1 .sub{color:#6E6E68;font-size:11px;margin-top:2px}
.v1 .book{margin-left:auto;background:#161616;color:#fff;border-radius:5px;padding:5px 9px;font-size:10.5px;font-weight:700;align-self:flex-start}
.v2{background:#F2EFE4;color:#14140F;font-size:12px}
.v2 .bar{background:#141410;color:#F6F4EA;padding:9px 12px;font-family:var(--display);font-size:15px;text-transform:uppercase;display:flex;align-items:center;gap:6px}
.v2 .bar i{width:6px;height:6px;border-radius:50%;background:#C8F24E;display:inline-block}
.v2 .in{padding:11px 12px 13px}
.v2 .days{display:flex;gap:6px;margin-bottom:11px}
.v2 .d{background:#FBF9F2;border:1px solid #DED9C7;border-radius:7px;padding:5px 8px;min-width:44px}
.v2 .d u{display:block;text-decoration:none;font-size:9px;letter-spacing:.08em;color:#6C6A5E}
.v2 .d b{display:block;font-family:var(--display);font-size:16px;line-height:1}
.v2 .d.on{background:#14140F;border-color:#14140F}
.v2 .d.on u,.v2 .d.on b{color:#C8F24E}
.v2 .row{border-top:1.5px solid #14140F;padding-top:9px;display:flex;align-items:center;gap:10px}
.v2 .t{font-family:var(--cond);font-weight:600;font-size:13px}
.v2 .nm{font-weight:700;font-size:12.5px}
.v2 .sub{color:#6C6A5E;font-size:11px}
.v2 .price{margin-left:auto;font-family:var(--cond);font-weight:600;font-size:13px}
.v2 .book{background:#14140F;color:#C8F24E;border-radius:6px;padding:5px 10px;font-size:10.5px;font-weight:700}
.cap{font-size:13px;color:var(--muted);margin:10px 0 0;max-width:64ch}

/* the index: a dated archive, newest first */
.months{margin-block:26px 10px;max-width:880px}
.month{font-family:var(--mono);font-size:12px;letter-spacing:.15em;text-transform:uppercase;color:var(--muted);
  border-bottom:2px solid var(--ink);padding-bottom:7px;margin:34px 0 0}
.month:first-child{margin-top:0}
.post{display:grid;grid-template-columns:104px minmax(0,1fr);gap:0 24px;padding:22px 0;
  border-bottom:1px solid var(--line);text-decoration:none;align-items:start}
.post:hover .ttl{color:var(--accent)}
.post .date{font-family:var(--display);font-size:30px;line-height:.95;text-transform:uppercase;padding-top:2px}
.post .date u{display:block;text-decoration:none;font-family:var(--mono);font-size:11.5px;letter-spacing:.1em;
  color:var(--muted);margin-top:5px}
.tag{display:inline-flex;align-items:center;gap:6px;font-family:var(--mono);font-size:11px;letter-spacing:.13em;
  text-transform:uppercase;color:var(--muted);border:1px solid var(--line-strong);border-radius:999px;padding:3px 10px}
.tag i{width:6px;height:6px;border-radius:50%;background:var(--line-strong);display:inline-block;font-style:normal}
.tag.diary i{background:var(--accent)}
.tag.update i{background:var(--lime)}
.post .ttl{display:block;font-family:var(--display);font-size:clamp(21px,2.8vw,27px);text-transform:uppercase;
  letter-spacing:.01em;line-height:1.08;margin:9px 0 0;transition:color .15s}
.post p{margin:8px 0 0;color:var(--muted);font-size:15px;line-height:1.5;max-width:62ch}
.post .more{display:inline-block;margin-top:10px;font-size:13px;font-weight:600;border-bottom:2px solid var(--lime)}
@media (max-width:640px){
  .post{grid-template-columns:1fr;gap:0}
  .post .date{font-size:22px;display:flex;align-items:baseline;gap:9px;margin-bottom:9px}
  .post .date u{margin:0}
}
.soon{background:var(--surface);border:1px solid var(--line);border-left:3px solid var(--lime);
  border-radius:0 10px 10px 0;padding:20px 22px;margin-top:34px;max-width:880px;color:var(--muted)}
.soon b{color:var(--ink);font-family:var(--mono);font-size:11.5px;letter-spacing:.13em;text-transform:uppercase}
.soon ol{margin:12px 0 0;padding-left:0;list-style:none;counter-reset:s;display:flex;flex-direction:column;gap:9px}
.soon li{counter-increment:s;display:flex;gap:11px;font-size:15px;line-height:1.5}
.soon li::before{content:counter(s);font-family:var(--mono);font-size:11px;font-weight:600;color:var(--muted);
  border:1px solid var(--line-strong);border-radius:50%;width:21px;height:21px;display:grid;place-items:center;flex:0 0 auto;margin-top:3px}

/* foot */
.foot{padding-block:24px 60px;font-size:13px;color:var(--muted);line-height:1.6;max-width:70ch;border-top:1px solid var(--line);margin-top:40px}
.foot a{color:var(--ink);text-underline-offset:3px}
.foot a:hover{color:var(--accent)}
.foot .nextup{font-size:15px;color:var(--ink);margin:0 0 14px}

/* ---- wide screens: a reading column and a margin -------------------------
   Below this width the page is one column in source order, which is what a
   phone wants. Above it the prose keeps its measure and anything marked
   .side moves into the margin beside it, so the right half carries the
   diagrams, the numbers and the pull quotes instead of nothing. */
@media (min-width:1160px){
  .mast .wrap{display:grid;grid-template-columns:minmax(0,1fr) minmax(300px,430px);column-gap:56px;align-items:end}
  .mast .kicker{grid-column:1/-1}
  .mast h1{grid-column:1;margin-bottom:0;max-width:none}
  .mast .standfirst{grid-column:2;margin:0 0 6px;max-width:none}
  .mast .backlink{grid-column:1/-1;margin-top:20px}

  .article{max-width:1150px;display:flow-root}
  .article > p,.article > h2,.article > h3,.article > ul,.article > ol,.article > .step{max-width:635px}
  .article > .part,.article > hr,.article > figure,.article > .ba,.article > .cap{clear:both}
  .article > .side{float:right;clear:right;width:455px;margin:5px 0 30px 60px;max-width:455px}
  .article > .figs.side{grid-template-columns:repeat(2,minmax(0,1fr));margin-top:8px}
  .article > blockquote.side{margin-top:8px}
  .article > figure.side pre{font-size:12.5px}
}

/* a schematic in the margin, drawn rather than screenshotted */
.diagram svg{display:block;width:100%;height:auto;background:var(--surface);border:1px solid var(--line);border-radius:10px}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
"""

TOPBAR = """<header class="topbar"><div class="wrap">
  <a class="wordmark" href="/">London Dance Timetable<i></i></a>
  <nav class="tabs">
    {tabs}
  </nav>
</div></header>
"""

FOOT = """<div class="foot">
  {nextup}
  <p>Part of <a href="/">London Dance Timetable</a> &mdash; every drop-in dance class in London on one page,
  free, no account. Written by Lucy Nikolskaya. <a href="/contact">Get in touch</a>.</p>
</div>
"""


# --------------------------------------------------------------- the sources
def read_sources():
    posts = []
    for f in sorted(SRC.glob("*.html")):
        text = f.read_text(encoding="utf-8")
        m = META.search(text)
        if not m:
            raise SystemExit(f"{f} has no <!--meta --> block")
        meta = {}
        for line in m.group(1).strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        meta.setdefault("kind", "Build diary")
        for need in ("slug", "title", "date", "summary"):
            if not meta.get(need):
                raise SystemExit(f"{f} is missing {need}")
        meta["body"] = text[m.end():].strip()
        meta["file"] = f.name
        posts.append(meta)
    posts.sort(key=lambda p: p["date"])
    return posts


def when(date):
    d = datetime.date.fromisoformat(date)
    return d.strftime("%d %B %Y").lstrip("0")


def tag(p):
    """Build diary chapters and the weekly updates read differently."""
    weekly = p["kind"].lower().startswith("weekly")
    label = p["kind"] + (" &middot; " + p["chapter"] if p.get("chapter") else "")
    return f'<span class="tag {"update" if weekly else "diary"}"><i></i>{label}</span>' 


def ld_post(p, url):
    return ('<script type="application/ld+json">' + json.dumps({
        "@context": "https://schema.org", "@type": "BlogPosting",
        "headline": p["title"], "description": p["summary"],
        "datePublished": p["date"], "dateModified": p["date"],
        "author": {"@type": "Person", "name": "Lucy Nikolskaya"},
        "publisher": {"@type": "Organization", "name": "London Dance Timetable",
                      "url": SITE},
        "mainEntityOfPage": url, "url": url,
        "isPartOf": {"@type": "Blog", "name": "London Dance Timetable build diary",
                     "url": f"{SITE}/blog/"},
    }, ensure_ascii=False, separators=(",", ":")) + "</script>")


# ----------------------------------------------------------------- the pages
def post_page(p, nxt, coming):
    url = f"{SITE}/blog/{p['slug']}"
    kick = [f'<span class="dot"></span> {_e(p.get("kicker", "Build diary"))}']
    if p.get("chapter"):
        kick.append(f'<b>{_e(p["chapter"])}</b>')
    kick.append(f'<span>{_e(when(p["date"]))}</span>')

    h1class = "long" if len(p["title"]) > 45 else ""

    if nxt:
        nextup = (f'<p class="nextup">Next in the diary: '
                  f'<a href="/blog/{_e(nxt["slug"])}">{_e(nxt["title"])}</a></p>')
    elif coming:
        nextup = f'<p class="nextup">Coming next: {_e(coming)}</p>'
    else:
        nextup = ""

    return (HEAD.format(title_tag=_e(p["title"]) + " &mdash; Build diary",
                        og_type="article", og_title=_e(p["title"]),
                        summary=_e(p["summary"]), url=url, site=SITE, css=CSS)
            + ld_post(p, url) + "\n"
            + TOPBAR.format(tabs=tabs("blog"))
            + f"""
<section class="mast"><div class="wrap">
  <div class="kicker">{" ".join(kick)}</div>
  <h1 class="{h1class}">{_e(p["title"])}</h1>
  {f'<p class="standfirst">{p["standfirst"]}</p>' if p.get("standfirst") else ""}
  <a class="backlink" href="/blog/">&larr; All posts</a>
</div></section>

<main class="wrap">
  <article class="article">
{p["body"]}
  </article>
"""
            + FOOT.format(nextup=nextup) + "</main>\n")


def index_page(posts, coming):
    url = f"{SITE}/blog/"
    rows, month = [], None
    for p in reversed(posts):                      # newest first
        d = datetime.date.fromisoformat(p["date"])
        if d.strftime("%B %Y") != month:
            month = d.strftime("%B %Y")
            rows.append(f'<div class="month">{month}</div>')
        rows.append(
            f'<a class="post" href="/blog/{_e(p["slug"])}">'
            f'<span class="date">{d.day}<u>{d.strftime("%b %Y")}</u></span>'
            f'<span><span class="tag-row">{tag(p)}</span>'
            f'<span class="ttl">{_e(p["title"])}</span>'
            f'<p>{_e(p["summary"])}</p>'
            f'<span class="more">Read it</span></span></a>')
    if coming:
        li = "".join(f"<li>{_e(c)}</li>" for c in coming)
        rows.append(f'<div class="soon"><b>Still to come</b><ol>{li}</ol></div>')

    summary = ("How London Dance Timetable was built and what happens to it next: "
               "the chapters in full, and a short note every Sunday on what changed that week.")
    return (HEAD.format(title_tag="Build diary", og_type="website",
                        og_title="Build diary", summary=_e(summary),
                        url=url, site=SITE, css=CSS)
            + TOPBAR.format(tabs=tabs("blog"))
            + f"""
<section class="mast"><div class="wrap">
  <div class="kicker"><span class="dot"></span> Build diary <span>Written by Lucy Nikolskaya</span></div>
  <h1>How this thing<br>gets built</h1>
  <p class="standfirst">{_e(summary)}</p>
</div></section>

<main class="wrap">
  <div class="months">
{chr(10).join(rows)}
  </div>
"""
            + FOOT.format(nextup="") + "</main>\n")


# Named here rather than in a post, so every page agrees about what is next.
COMING = [
    "What came back from the community, how the audience started reshaping the product, "
    "and the marketing plan built on a budget of roughly nothing",
    "Setting it up with AI: letting the chat press the buttons, picking a model, and what it costs to run",
    "How full is a London dance class, actually? What the booking data says, and what I got wrong",
]


def main():
    posts = read_sources()
    OUT.mkdir(parents=True, exist_ok=True)

    for i, p in enumerate(posts):
        nxt = posts[i + 1] if i + 1 < len(posts) else None
        page = post_page(p, nxt, COMING[0] if not nxt and COMING else "")
        (OUT / f"{p['slug']}.html").write_text(page, encoding="utf-8")

    (OUT / "index.html").write_text(index_page(posts, COMING), encoding="utf-8")

    # build_seo.py reads this to put the posts in sitemap.xml.
    (OUT / "posts.json").write_text(json.dumps(
        [{"url": f"/blog/{p['slug']}", "title": p["title"], "date": p["date"]}
         for p in posts], indent=2) + "\n", encoding="utf-8")

    # A post that has been renamed leaves its old page behind.
    keep = {"index.html", "posts.json"} | {f"{p['slug']}.html" for p in posts}
    for f in OUT.glob("*.html"):
        if f.name not in keep:
            f.unlink()
            print(f"removed stale {f.name}")

    print(f"blog: {len(posts)} post(s) -> site/blog/")
    for p in posts:
        print(f"  /blog/{p['slug']}  {p['title']}")


if __name__ == "__main__":
    main()
