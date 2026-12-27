#!/usr/bin/env python3
"""Add article-specific discovery navigation without changing article metadata or PDFs."""
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from lxml import html, etree
import json, os

ROOT=Path("site")
BASE="https://abcresearchalert.com/"
DATA=ROOT/"data/discovery-status.json"
def load():
    articles=json.loads((ROOT/"data/articles.json").read_text())
    routes=json.loads((ROOT/"data/article-routes.json").read_text())
    assert len({str(a["id"]) for a in articles})==len(articles)==len(routes)
    return articles,routes

def main():
    articles,routes=load()
    status=json.loads(DATA.read_text()).get("articles",{}) if DATA.exists() else {}
    counts={"canonical_scholar_links":0,"legacy_scholar_links":0,"confirmed_external_links":0}
    hosts={"OpenAlex":"openalex.org","Semantic Scholar":"www.semanticscholar.org","OpenAIRE":"explore.openaire.eu","Internet Archive":"archive.org","Wayback Machine":"web.archive.org"}
    for a in articles:
        aid=str(a["id"]); route=routes[aid]
        scholar="https://scholar.google.com/scholar?"+urlencode({"q":'"'+a["title"]+'"'})
        for kind,p in (("canonical",ROOT/route/"index.html"),("legacy",ROOT/f"article/view/{aid}/index.html")):
            raw=p.read_text(); d=html.fromstring(raw)
            assert d.xpath('//link[@rel="canonical"]/@href')==[BASE+route],str(p)
            assert d.xpath('//meta[@name="citation_title"]/@content')==[a["title"]],str(p)
            for old in d.xpath('//*[@data-research-discovery]'):old.drop_tree()
            aside=d.xpath('//div[contains(concat(" ",normalize-space(@class)," ")," article-layout ")]/aside')
            assert len(aside)==1,str(p)
            box=etree.SubElement(aside[0],"div",attrib={"class":"panel","data-research-discovery":"true"})
            etree.SubElement(box,"h3").text="Research Discovery"
            etree.SubElement(box,"a",href=scholar,target="_blank",rel="noopener noreferrer",attrib={"class":"button","aria-label":"Search for this article on Google Scholar (opens in a new tab)"}).text="Search on Google Scholar"
            etree.SubElement(box,"p",attrib={"class":"meta"}).text="Article-specific search; indexing is not implied."
            row=status.get(aid,{})
            if row.get("doi")==a.get("doi") and row.get("title")==a["title"]:
                for label,host in hosts.items():
                    r=row.get("services",{}).get(label,{})
                    url=r.get("url","")
                    if r.get("status")=="verified" and urlsplit(url).scheme=="https" and urlsplit(url).hostname==host:
                        para=etree.SubElement(box,"p")
                        etree.SubElement(para,"a",href=url,target="_blank",rel="noopener noreferrer").text="View on "+label
                        if kind=="canonical":counts["confirmed_external_links"]+=1
            assert len(d.xpath('//a[normalize-space(.)="Search on Google Scholar"]'))==1
            counts[kind+"_scholar_links"]+=1
            updated='<!doctype html>\n'+html.tostring(d,encoding="unicode",method="html")
            if raw!=updated:p.write_text(updated)
    (ROOT/"data/discovery-link-audit.json").write_text(json.dumps(counts,indent=2)+"\n")
    print(json.dumps(counts))
if __name__=="__main__":main()
