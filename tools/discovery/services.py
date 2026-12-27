#!/usr/bin/env python3
"""Rate-limited, free discovery integrations. Positive matches require exact DOI or archive evidence."""
import hashlib, json, os, time, re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlencode
import requests

ROOT=Path("site")
BASE="https://abcresearchalert.com/"
STATE=ROOT/"data/discovery-status.json"
articles=json.loads((ROOT/"data/articles.json").read_text())
inventory=json.loads(Path("tools/preservation/zenodo-inventory.json").read_text())
verified={str(r["article_id"]):r for r in inventory["records"] if r.get("deposit_status")==r.get("publication_status")=="published_verified"}
state=json.loads(STATE.read_text()) if STATE.exists() else {"articles":{},"indexnow":{}}
session=requests.Session()
session.headers["User-Agent"]="ABC Research Alert discovery audit (contact: https://abcresearchalert.com/contact/)"
now=datetime.now(timezone.utc).isoformat()
def get(url,**kw):
    return session.get(url,timeout=20,**kw)
def post(url,**kw):
    return session.post(url,timeout=25,**kw)
def record(a,name,status,url="",reason=""):
    row=state["articles"].setdefault(str(a["id"]),{})
    if row.get("doi")!=a["doi"] or row.get("title")!=a["title"]:
        row.clear();row.update(doi=a["doi"],title=a["title"],services={})
    existing=row["services"].get(name,{})
    if existing.get("status")=="verified" and status in ("unavailable","pending","not_checked"):
        return
    row["services"][name]={"status":status,"url":url,"reason":reason,"checked":now}
def doi(s):
    return str(s or "").lower().removeprefix("https://doi.org/").removeprefix("doi:")
def save():
    STATE.write_text(json.dumps(state,indent=2,ensure_ascii=False)+"\n")
def attempt(a,name,fn):
    try:fn()
    except Exception as e:record(a,name,"unavailable",reason=type(e).__name__)
def is_due(a,name):
    r=state["articles"].get(str(a["id"]),{}).get("services",{}).get(name,{})
    return not r or (now[:10]!=r.get("checked","")[:10] and r.get("status")!="verified")
def indexnow():
    key=Path("tools/discovery/indexnow-key.txt").read_text().strip()
    keyurl=BASE+key+".txt"
    r=get(keyurl)
    r.raise_for_status()
    if r.text.strip()!=key:raise ValueError("IndexNow key verification failed")
    from xml.etree import ElementTree as ET
    urls=[e.text for e in ET.parse(ROOT/"sitemap.xml").getroot().iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
    latest={}
    for u in urls:
        if not u.startswith(BASE):continue
        src=ROOT/u[len(BASE):]/"index.html"
        if src.is_file():latest[u]=hashlib.sha256(src.read_bytes()).hexdigest()
    changed=[u for u,h in latest.items() if state["indexnow"].get("hashes",{}).get(u)!=h]
    if not changed:return
    r=post("https://api.indexnow.org/indexnow",json={"host":"abcresearchalert.com","key":key,"keyLocation":keyurl,"urlList":changed})
    state["indexnow"]["last_attempt"]={"date":now,"submitted":len(changed),"http":r.status_code}
    if r.status_code in (200,202):state["indexnow"]["hashes"]=latest
def openalex():
    rows=[a for a in articles if a["doi"] and is_due(a,"OpenAlex")]
    for i in range(0,len(rows),40):
        chunk=rows[i:i+40]
        try:
            params={"filter":"doi:"+"|".join(doi(a["doi"]) for a in chunk),"per_page":len(chunk),"select":"id,doi,display_name"}
            if os.getenv("OPENALEX_API_KEY"):params["api_key"]=os.environ["OPENALEX_API_KEY"]
            r=get("https://api.openalex.org/works",params=params)
            if r.status_code!=200:
                for a in chunk:record(a,"OpenAlex","unavailable",reason="HTTP "+str(r.status_code))
                if r.status_code in (429,403):break
                continue
            results={doi(x.get("doi")):x for x in r.json().get("results",[])}
            for a in chunk:
                x=results.get(doi(a["doi"]))
                if x and re.fullmatch(r"https://openalex.org/W\d+",x.get("id","")):record(a,"OpenAlex","verified",x["id"])
                else:record(a,"OpenAlex","not_found",reason="No exact DOI in API response")
        except Exception as e:
            for a in chunk:record(a,"OpenAlex","unavailable",reason=type(e).__name__)
        time.sleep(2)
def semantic():
    rows=[a for a in articles if a["doi"] and is_due(a,"Semantic Scholar")]
    for i in range(0,len(rows),50):
        chunk=rows[i:i+50]
        try:
            headers={}
            if os.getenv("SEMANTIC_SCHOLAR_API_KEY"):headers["x-api-key"]=os.environ["SEMANTIC_SCHOLAR_API_KEY"]
            r=post("https://api.semanticscholar.org/graph/v1/paper/batch",params={"fields":"paperId,externalIds,title,url"},json={"ids":["DOI:"+a["doi"] for a in chunk]},headers=headers)
            if r.status_code!=200:
                for a in chunk:record(a,"Semantic Scholar","unavailable",reason="HTTP "+str(r.status_code))
                if r.status_code in (429,403):break
                continue
            results=r.json()
            for a,x in zip(chunk,results):
                if x and doi((x.get("externalIds") or {}).get("DOI"))==doi(a["doi"]) and re.fullmatch(r"[0-9a-f]{40}",x.get("paperId","")):
                    record(a,"Semantic Scholar","verified","https://www.semanticscholar.org/paper/"+x["paperId"])
                else:record(a,"Semantic Scholar","not_found",reason="No exact DOI in API response")
        except Exception as e:
            for a in chunk:record(a,"Semantic Scholar","unavailable",reason=type(e).__name__)
        time.sleep(2)
def openaire(a):
    r=get("https://api.openaire.eu/search/publications",params={"doi":a["doi"],"format":"json","size":10})
    if r.status_code!=200:record(a,"OpenAIRE","unavailable",reason="HTTP "+str(r.status_code));return
    # Match a DOI in a single result, not an unrelated reference.
    data=r.json()
    results=data.get("response",{}).get("results",{}) or {}
    hits=results.get("result",[]) if isinstance(results,dict) else []
    if isinstance(hits,dict):hits=[hits]
    for hit in hits:
        obj=hit.get("metadata",{}).get("oaf:entity",{}).get("oaf:result",{})
        pids=obj.get("pid",[])
        if isinstance(pids,dict):pids=[pids]
        if any(doi(p.get("$"))==doi(a["doi"]) and p.get("@classid","doi").lower()=="doi" for p in pids if isinstance(p,dict)):
            ident=hit.get("header",{}).get("dri:objIdentifier",{})
            if isinstance(ident,dict):ident=ident.get("$","")
            if isinstance(ident,str) and ident:
                record(a,"OpenAIRE","verified","https://explore.openaire.eu/search/result?id="+quote(ident,safe=""));return
    record(a,"OpenAIRE","not_found",reason="No exact DOI in parsed API results")
def wayback(a):
    url=BASE+a["short_path"]
    r=get("https://archive.org/wayback/available",params={"url":url})
    if r.status_code!=200:record(a,"Wayback Machine","unavailable",reason="HTTP "+str(r.status_code));return
    snap=r.json().get("archived_snapshots",{}).get("closest",{})
    snapurl=snap.get("url","").replace("http://web.archive.org/","https://web.archive.org/",1)
    if snap.get("available") and snap.get("status")=="200" and snapurl.startswith("https://web.archive.org/web/"):
        record(a,"Wayback Machine","verified",snapurl)
    elif os.getenv("IA_ACCESS_KEY") and os.getenv("IA_SECRET_KEY"):
        r=post("https://web.archive.org/save",data={"url":url},headers={"Authorization":"LOW "+os.environ["IA_ACCESS_KEY"]+":"+os.environ["IA_SECRET_KEY"],"Accept":"application/json"})
        record(a,"Wayback Machine","pending",reason="Save request HTTP "+str(r.status_code)+"; awaiting public snapshot")
    else:record(a,"Wayback Machine","pending",reason="No verified snapshot; authenticated Save Page Now requires IA credentials")
def archive_pdf(a):
    aid=str(a["id"]); inv=verified.get(aid)
    if not inv or inv.get("doi")!=a["doi"] or a.get("retracted") or len(a["pdfs"])!=1:
        record(a,"Internet Archive","held",reason="No matched verified redistribution-rights evidence");return
    p=a["pdfs"][0]; f=ROOT/p["path"]
    if inv["pdfs"][0]["sha256"]!=p["sha256"] or hashlib.sha256(f.read_bytes()).hexdigest()!=p["sha256"]:
        record(a,"Internet Archive","held",reason="Checksum mismatch");return
    identifier="abc-research-alert-article-"+aid
    url="https://archive.org/details/"+identifier
    def check():
        r=get("https://archive.org/metadata/"+identifier)
        r.raise_for_status(); j=r.json()
        md=j.get("metadata",{})
        if not md:return False
        actual=hashlib.sha1(f.read_bytes()).hexdigest()
        if md.get("identifier")==identifier and doi(md.get("doi"))==doi(a["doi"]) and any(x.get("sha1")==actual and x.get("name")==f.name for x in j.get("files",[])):
            record(a,"Internet Archive","verified",url);return True
        record(a,"Internet Archive","held",reason="Existing identifier not matched; no overwrite");return True
    if check():return
    if not os.getenv("IA_ACCESS_KEY") or not os.getenv("IA_SECRET_KEY"):
        record(a,"Internet Archive","pending",reason="Internet Archive account keys required");return
    import internetarchive as ia
    result=ia.upload(identifier,str(f),metadata={"mediatype":"texts","title":a["title"],"creator":a["authors"],"date":a["date"].replace("/","-"),"publisher":"Asian Business Consortium","doi":a["doi"],"source":BASE+a["short_path"],"licenseurl":"https://creativecommons.org/licenses/by-nc/4.0/","description":"ABC Research Alert archive copy. Original publication: "+BASE+a["short_path"]},access_key=os.environ["IA_ACCESS_KEY"],secret_key=os.environ["IA_SECRET_KEY"],retries=1)
    if all(x.status_code in (200,201,202) for x in result):
        record(a,"Internet Archive","pending",reason="Upload accepted; public checksum verification pending")
        time.sleep(3);check()
    else:record(a,"Internet Archive","unavailable",reason="Upload not accepted")
def pdf_wayback(a):
    inv=verified.get(str(a["id"]))
    if not inv or inv.get("doi")!=a["doi"] or a.get("retracted") or len(a["pdfs"])!=1:return
    url=BASE+a["pdfs"][0]["path"]
    if inv["pdfs"][0]["sha256"]!=a["pdfs"][0]["sha256"]:return
    r=get("https://archive.org/wayback/available",params={"url":url})
    if r.status_code!=200:record(a,"Wayback PDF","unavailable",reason="HTTP "+str(r.status_code));return
    snap=r.json().get("archived_snapshots",{}).get("closest",{})
    if snap.get("available") and snap.get("status")=="200":
        record(a,"Wayback PDF","verified",snap.get("url","").replace("http://web.archive.org/","https://web.archive.org/",1))
    elif os.getenv("IA_ACCESS_KEY") and os.getenv("IA_SECRET_KEY"):
        r=post("https://web.archive.org/save",data={"url":url},headers={"Authorization":"LOW "+os.environ["IA_ACCESS_KEY"]+":"+os.environ["IA_SECRET_KEY"],"Accept":"application/json"})
        record(a,"Wayback PDF","pending",reason="Save request HTTP "+str(r.status_code))
    else:record(a,"Wayback PDF","pending",reason="IA credentials required")
def batch(name, fn, limit, condition=lambda a:True):
    rows=[a for a in articles if condition(a) and is_due(a,name)]
    rows.sort(key=lambda a:state["articles"].get(str(a["id"]),{}).get("services",{}).get(name,{}).get("checked",""))
    for a in rows[:limit]:
        attempt(a,name,lambda:fn(a));save();time.sleep(2)
for name,fn in (("IndexNow",indexnow),("OpenAlex",openalex),("Semantic Scholar",semantic)):
    try:fn()
    except Exception as e:state[name+"_error"]=type(e).__name__
    save()
batch("OpenAIRE",openaire,20,lambda a:bool(a["doi"]))
batch("Wayback Machine",wayback,12)
batch("Wayback PDF",pdf_wayback,8,lambda a:str(a["id"]) in verified)
batch("Internet Archive",archive_pdf,8)
state["limitations"]={"BASE":"Provider/harvesting verification requires supported access; not confirmed.","CORE":"Provider or API credential required; not confirmed.","Software Heritage":"Archive only a separately prepared source-code repository; this repository contains third-party PDFs pending rights review.","Google Scholar":"Title search URLs only; no supported verification API.","LOCKSS":"Application pending; acceptance not confirmed."}
state["last_run"]=now
save()
from collections import Counter
counts={}
for row in state["articles"].values():
    for name,r in row.get("services",{}).items():counts.setdefault(name,Counter())[r["status"]]+=1
print(json.dumps({"counts":counts,"indexnow":state["indexnow"].get("last_attempt"),"limitations":state["limitations"]},indent=2))
