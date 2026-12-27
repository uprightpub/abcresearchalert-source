#!/usr/bin/env python3
"""Build an offline article-search index and integrate it into the static site."""
from copy import deepcopy
from pathlib import Path
import json, re, shutil
from lxml import html, etree

ROOT = Path("site")
SOURCE = Path("tools/search")
BASE = "https://abcresearchalert.com/"
DATA = ROOT / "data"
assets = ROOT / "assets"
assets.mkdir(exist_ok=True)
for name in ("article-search.css", "article-search.js"):
    shutil.copyfile(SOURCE / name, assets / name)

def plain(value):
    if isinstance(value, list):
        return " ".join(plain(v) for v in value)
    return str(value or "").strip()

articles = json.loads((DATA / "articles.json").read_text(encoding="utf-8"))
routes = json.loads((DATA / "article-routes.json").read_text(encoding="utf-8"))
rows = []
seen = set()
for a in articles:
    aid = str(a["id"])
    path = routes.get(aid, "")
    if aid in seen or not re.fullmatch(r"[0-9]{4}/[1-9][0-9]*/", path) or not (ROOT / path / "index.html").is_file():
        raise ValueError(f"Invalid or missing article route: {aid} {path}")
    if int(path.split("/")[0]) != int(a["year"]):
        raise ValueError(f"Route year mismatch: {aid}")
    seen.add(aid)
    rows.append(dict(id=aid, path=path, title=plain(a["title"]), authors=a.get("authors", []),
                     keywords=a.get("keywords", []), abstract=plain(a.get("abstract")),
                     doi=plain(a.get("doi")), year=int(a["year"]), date=plain(a.get("date")),
                     volume=plain(a.get("volume")), issue=plain(a.get("issue")),
                     retracted=bool(a.get("retracted"))))
if not rows or set(routes) != seen or len({r["path"] for r in rows}) != len(rows):
    raise ValueError("Article index and route manifest differ")
(DATA / "search-index.json").write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

def parse(p):
    return html.parse(str(p)).getroot()

def write(p, doc):
    p.write_text("<!doctype html>\n" + html.tostring(doc, encoding="unicode", method="html"), encoding="utf-8")

def styles(doc, prefix):
    head = doc.find("head")
    if not head.xpath('./link[@data-article-search-style]'):
        etree.SubElement(head, "link", rel="stylesheet", href=prefix+"assets/article-search.css", attrib={"data-article-search-style": "true"})

def box(prefix):
    return html.fragment_fromstring(f'''<section class="article-search-box" data-article-search-box="true" aria-labelledby="article-search-heading">
      <h2 id="article-search-heading">Search articles</h2>
      <form role="search" action="{prefix}search/" method="get" class="article-search-form">
        <label class="search-sr-only" for="article-search-query">Search by title, author, keyword, abstract or DOI</label>
        <input id="article-search-query" type="search" name="q" placeholder="Title, author, keyword or DOI" autocomplete="off">
        <button class="button" type="submit">Search</button>
      </form>
      <p class="search-hint">Search the complete journal archive, including abstracts.</p>
    </section>''')

home = ROOT/"index.html"
d = parse(home)
for n in d.xpath('//*[@data-article-search-box]'):
    n.drop_tree()
intro = d.xpath('//section[contains(concat(" ",normalize-space(@class)," ")," intro ")]')
if len(intro) != 1:
    raise ValueError("Expected one homepage introduction")
intro[0].addnext(box("./"))
styles(d, "./")
write(home, d)

archive = ROOT/"archives/index.html"
d = parse(archive)
for n in d.xpath('//*[@data-article-search-box]'):
    n.drop_tree()
for n in d.xpath('//input[@id="search"]'):
    n.getparent().drop_tree()
for n in d.xpath('//script[contains(@src,"assets/search.js")]'):
    n.drop_tree()
grid=d.xpath('//main//div[contains(concat(" ",normalize-space(@class)," ")," yeargrid ")]')
if len(grid)!=1:
    raise ValueError("Expected one archive year grid")
grid[0].addprevious(box("../"))
styles(d, "../")
write(archive, d)

# Reuse the actual journal header, footer, stylesheet and preview state.
d = deepcopy(d)
head = d.find("head")
head.find("title").text = "Search articles | ABC Research Alert"
for n in head.xpath('./link[@rel="canonical"]'):
    n.set("href", BASE+"search/")
robots = head.xpath('./meta[@name="robots"]')
if not robots:
    robots = [etree.SubElement(head, "meta", name="robots")]
for n in robots:
    n.set("content", "noindex,follow")
sc = etree.SubElement(head, "script", src="../assets/article-search.js", defer="defer")
sc.text = " "
m=d.xpath("//main")[0]
m.text=None
for child in list(m):
    m.remove(child)
m.append(html.fragment_fromstring('''<section class="search-page" aria-labelledby="search-page-heading">
<h1 id="search-page-heading">Search articles</h1>
<form class="search-controls" role="search" action="./" method="get">
  <div class="search-field"><label for="search-query">Search the journal archive</label><div class="article-search-form"><input type="search" id="search-query" name="q" placeholder="Title, author, keyword, abstract or DOI"><button class="button" type="submit">Search</button></div></div>
  <div class="search-filters"><div class="search-field"><label for="search-year">Publication year</label><select id="search-year" name="year"><option value="">All years</option></select></div>
  <div class="search-field"><label for="search-sort">Sort by</label><select id="search-sort" name="sort"><option value="relevance">Relevance</option><option value="newest">Newest first</option><option value="oldest">Oldest first</option></select></div>
  <a href="./" class="search-reset">Clear filters</a></div>
</form>
<p id="search-status" class="search-status" role="status" aria-live="polite">Loading article index…</p>
<div id="search-results" aria-label="Search results"></div>
<button type="button" id="search-more" class="button secondary" hidden>Show more results</button>
<noscript><p>JavaScript is required for article search. You can still <a href="../archives/">browse by publication year</a>.</p></noscript>
</section>'''))
search_page = ROOT/"search/index.html"
search_page.parent.mkdir(exist_ok=True)
write(search_page, d)

# Add one accessible search link to the existing navigation without reserializing article pages.
nav_pattern = re.compile(r'(<nav\b[^>]*aria-label="Main navigation"[^>]*>)(.*?)(</nav>)', re.S)
count=0
for p in ROOT.rglob("*.html"):
    before=p.read_text(encoding="utf-8")
    prefix="../"*len(p.relative_to(ROOT).parent.parts) or "./"
    link=f'<a class="article-search-nav" href="{prefix}search/" aria-label="Search articles">Search</a>'
    def add_nav(m):
        middle=re.sub(r'<a\b[^>]*class="article-search-nav"[^>]*>.*?</a>', '', m[2], flags=re.S)
        return m[1]+middle+link+m[3]
    after,n=nav_pattern.subn(add_nav,before)
    if n:
        count+=1
        if after!=before:
            p.write_text(after,encoding="utf-8")
if count<3:
    raise ValueError("Navigation missing")
assert len(parse(home).xpath('//*[@data-article-search-box]')) == 1
assert len(parse(archive).xpath('//*[@data-article-search-box]')) == 1
assert len(parse(search_page).xpath('//a[@class="article-search-nav"]')) == 1
print(f"Indexed {len(rows)} articles; search navigation on {count} pages.")
