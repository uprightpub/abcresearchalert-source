#!/usr/bin/env python3
"""Generate evidence-based article statistics; missing months remain unknown."""
import csv, json, os, re
from pathlib import Path
from datetime import date
from lxml import html, etree
root=Path("site")
base=Path("tools/downloads")
articles=json.loads((root/"data/articles.json").read_text())
routes=json.loads((root/"data/article-routes.json").read_text())
aggregate=json.loads(Path("tools/abc-engagement.json").read_text())
config=json.loads((base/"config.json").read_text())
ids={str(a["id"]):a for a in articles}
assert len(ids)==len(articles) and set(ids)==set(routes)
assert set(aggregate["downloads"])<=set(ids)
stats={}
for aid,a in ids.items():
    total=aggregate["downloads"].get(aid)
    assert total is None or (isinstance(total,int) and total>=0)
    stats[aid]={"doi":a["doi"],"historical_total":total,"months":{},"pdf_available":bool(a["pdfs"]) and not a.get("retracted")}
with (base/"historical-months.csv").open(newline="",encoding="utf-8-sig") as f:
    reader=csv.DictReader(f)
    assert reader.fieldnames==["article_id","doi","month","downloads"]
    for row in reader:
        aid=row["article_id"].strip()
        assert aid in ids and row["doi"].strip().lower()==ids[aid]["doi"].lower(), ("article mapping mismatch",aid)
        m=row["month"]
        assert re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])",m) and m<=aggregate["as_of"][:7]
        assert re.fullmatch(r"\d+",row["downloads"])
        assert m not in stats[aid]["months"], ("duplicate month",aid,m)
        stats[aid]["months"][m]=int(row["downloads"])
assert all(s["historical_total"] is None or sum(s["months"].values())<=s["historical_total"] for s in stats.values()), "Imported monthly totals exceed saved snapshot; reconcile against source before publishing."
endpoint=config["live_endpoint"]
if endpoint:
    assert re.fullmatch(r"https://[a-z0-9.-]+(?:/[a-z0-9/_-]+)?",endpoint)
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}",config["live_start"])
data={"historical_as_of":aggregate["as_of"],"historical_source":"Legacy OJS database: monthly PDF galley metrics","live_endpoint":endpoint,"live_start":config["live_start"],"articles":stats}
(root/"data/download-statistics.json").write_text(json.dumps(data,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
# Add the graph panel after the abstract/keywords, before references and citation.
def rel(p,target):
    return os.path.relpath(root/target,p.parent).replace(os.sep,"/")
def patch(p,aid):
    doc=html.parse(str(p)).getroot()
    head=doc.find("head")
    assert head.xpath('./link[@rel="canonical"]/@href')==["https://abcresearchalert.com/"+routes[aid]]
    for e in doc.xpath('//*[@data-download-statistics]'):e.drop_tree()
    article=doc.xpath('//div[contains(concat(" ",normalize-space(@class)," ")," article-layout ")]/article')
    assert len(article)==1, str(p)
    art=article[0]
    h=art.xpath('./h2[normalize-space(.)="Abstract"]')
    assert len(h)==1, str(p)
    cursor=h[0]
    while cursor.getnext() is not None and cursor.getnext().tag not in ("div","section","h2","h3"):
        cursor=cursor.getnext()
    box=etree.Element("section",attrib={"class":"panel download-statistics","data-download-statistics":"panel","data-article-id":aid,"data-source":rel(p,"data/download-statistics.json")+("?v=20261227-history2" if endpoint else "")})
    etree.SubElement(box,"h2").text="Article Downloads"
    total=stats[aid]["historical_total"]
    etree.SubElement(box,"p",attrib={"class":"stats-total"}).text=(f"{total:,} historical downloads" if total is not None else "Historical download total unavailable")
    etree.SubElement(box,"p",attrib={"class":"stats-source"}).text=f"Source: legacy OJS database (PDF galley metrics), through {aggregate['as_of']}."
    etree.SubElement(box,"div",attrib={"class":"stats-chart","aria-live":"polite"}).text=("Monthly download data will appear when the verified OJS report is imported." if not stats[aid]["months"] else "Loading verified monthly statistics…")
    cursor.addnext(box)
    etree.SubElement(head,"link",rel="stylesheet",href=rel(p,"assets/download-statistics.css"),attrib={"data-download-statistics":"css"})
    script=etree.SubElement(head,"script",src=rel(p,"assets/download-statistics.js")+("?v=20261227-history2" if endpoint else ""),defer="defer",attrib={"data-download-statistics":"js"});script.text=" "
    result='<!doctype html>\n'+html.tostring(doc,encoding="unicode",method="html")
    if p.read_text(encoding="utf-8")!=result:p.write_text(result,encoding="utf-8")
    assert len(doc.xpath('//*[@data-download-statistics="panel"]'))==1
for aid in ids:
    for p in [root/routes[aid]/"index.html",root/f"article/view/{aid}/index.html"]:patch(p,aid)
# A separate tracker can cover article, issue and homepage PDF links without changing URLs.
for p in root.rglob("*.html"):
    raw=p.read_text(encoding="utf-8")
    if "/article/view/" not in raw and 'article/view/' not in raw and 'data-pdf-tracker' not in raw:continue
    doc=html.parse(str(p)).getroot()
    links=doc.xpath('//a[contains(@href,"article/view/") and contains(@href,".pdf")]')
    existing=doc.xpath('//*[@data-pdf-tracker]')
    if not links and not existing:continue
    for old in existing:old.drop_tree()
    if links:
        s=etree.SubElement(doc.find("head"),"script",src=rel(p,"assets/download-tracking.js")+("?v=20261227-history2" if endpoint else ""),defer="defer",attrib={"data-pdf-tracker":"true","data-source":rel(p,"data/download-statistics.json")+("?v=20261227-history2" if endpoint else "")});s.text=" "
    result='<!doctype html>\n'+html.tostring(doc,encoding="unicode",method="html")
    if raw!=result:p.write_text(result,encoding="utf-8")
# Publish the notice before enabling client tracking.
if endpoint:
    p=root/"privacy/index.html"; doc=html.parse(str(p)).getroot()
    for old in doc.xpath('//*[@data-download-privacy]'):old.drop_tree()
    target=doc.xpath('//div[contains(concat(" ",normalize-space(@class)," ")," info-content ")]/div[contains(concat(" ",normalize-space(@class)," ")," panel ")]')
    assert len(target)==1
    section=etree.SubElement(target[0],"section",attrib={"data-download-privacy":"true"})
    etree.SubElement(section,"h2").text="Article download statistics"
    etree.SubElement(section,"p").text="To understand use of the journal, PDF link requests on this website are counted using a Cloudflare Worker. Request IP address and browser user-agent are processed transiently to create a keyed pseudonymous event identifier and deduplicate requests in 30-minute UTC intervals. The statistics database stores only that identifier, article ID and UTC month; raw IP addresses and user-agent strings are not stored there. No tracking cookies are set by this service."
    etree.SubElement(section,"p").text="Public statistics are monthly aggregate counts of PDF link requests, not completed downloads or COUNTER-compliant metrics. Direct PDF access, blocked JavaScript and filtered automated requests may not be counted. Historical OJS statistics remain separate. Cloudflare processes requests as infrastructure provider."
    p.write_text('<!doctype html>\n'+html.tostring(doc,encoding="unicode",method="html"),encoding="utf-8")

report={"articles":len(ids),"historical_totals":sum(s["historical_total"] is not None for s in stats.values()),"articles_with_monthly_data":sum(bool(s["months"]) for s in stats.values()),"verified_month_rows":sum(len(s["months"]) for s in stats.values()),"live_tracking_configured":bool(endpoint)}
(root/"data/download-statistics-audit.json").write_text(json.dumps(report,indent=2)+"\n")
print("DOWNLOAD_STATS_AUDIT",json.dumps(report))
