#!/usr/bin/env python3
from pathlib import Path
from lxml import html, etree
from urllib.parse import urlparse, unquote
from hashlib import sha256
import json, re
root=Path('site').resolve()
base='https://abcresearchalert.com/'
articles=json.loads((root/'data/articles.json').read_text())
issues=json.loads((root/'data/issues.json').read_text())
metrics=json.loads((root/'data/engagement.json').read_text())
errors=[]; counts={}; warnings=[]
def check(ok,msg):
 if not ok: errors.append(msg)
def count(key):counts[key]=counts.get(key,0)+1
def doc(p):return html.parse(str(p))
def meta(d,n):return d.xpath('//meta[@name=$name]/@content',name=n)
def file_for_url(u):
 p=root/unquote(urlparse(u).path).lstrip('/')
 return p/'index.html' if p.is_dir() else p
def local(f,u):
 p=(f.parent/unquote(urlparse(u).path)).resolve()
 return p/'index.html' if p.is_dir() else p
check(len(articles)==154,'Article count')
check(len(issues)==37,'Issue count')
check(len({a['id'] for a in articles})==154,'Duplicate articles')
check(len({a['doi'].lower() for a in articles if a['doi']})==153,'Duplicate/missing DOI')
for a in articles:
 i=a['id'];legacy=root/f'article/view/{i}/index.html';f=root/a['short_path']/'index.html'
 check(f.exists(),f'{i} missing article')
 if not f.exists():continue
 d=doc(f);count('article_pages')
 for key,value in [('citation_title',a['title']),('citation_journal_title','ABC Research Alert'),('citation_issn','2413-5224')]:
  check(meta(d,key)==[value],f'{i} {key} mismatch')
 check(meta(d,'citation_author')==a['authors'],f'{i} authors mismatch')
 if a['doi']:
  check(meta(d,'citation_doi')==[a['doi']],f'{i} DOI mismatch')
  check(a['doi'].lower() in metrics['citations'],f'{i} DOI absent in Crossref snapshot')
  count('doi_metadata')
 check(d.xpath('//link[@rel="canonical"]/@href')==[base+a['short_path']],f'{i} canonical')
 check(meta(d,'citation_abstract_html_url')==[base+a['short_path']],f'{i} citation landing URL')
 check(not d.xpath('//meta[@http-equiv="refresh"]'),f'{i} canonical landing redirects')
 check(legacy.exists(),f'{i} legacy URL missing')
 if legacy.exists():
  ld=doc(legacy);refresh=ld.xpath('//meta[@http-equiv="refresh"]/@content')
  check(ld.xpath('//link[@rel="canonical"]/@href')==[base+a['short_path']],f'{i} legacy canonical')
  check(len(refresh)==1 and local(legacy,refresh[0].split('url=',1)[-1])==f.resolve(),f'{i} legacy redirect')
  count('legacy_article_redirects')
 count('canonical_short_article_urls')
 if a['references']:
  check(meta(d,'citation_reference')==[ref for ref in a['references'] if ref.strip()],f'{i} reference metadata mismatch')
  count('reference_metadata')
 if not a['pdfs']:warnings.append({'article':i,'missing_source_pdf':True,'retracted':bool(a.get('retracted'))})
 for p in a['pdfs']:
  fpdf=root/p['path'];check(fpdf.is_file(),p['path']+' absent')
  if fpdf.is_file():
   b=fpdf.read_bytes()
   check(b.startswith(b'%PDF-') and b'%%EOF' in b[-2048:],p['path']+' invalid PDF signature')
   check(len(b)==p['size'] and sha256(b).hexdigest()==p['sha256'],p['path']+' checksum mismatch')
   count('pdf_checksums')
  check(base+p['path'] in meta(d,'citation_pdf_url'),f'{i} citation PDF mismatch')
  for legacy in [p['source'],base+f'article/view/{i}/{p["galley"]}']:
   fp=file_for_url(legacy);check(fp.exists(),legacy+' legacy route absent')
   if fp.exists():
    dl=doc(fp)
    check(any(local(fp,u)==fpdf.resolve() for u in dl.xpath('//a/@href') if not urlparse(u).scheme and urlparse(u).path),legacy+' does not link to PDF')
    count('legacy_pdf_routes')
for issue in issues:
 f=root/f'issue/view/{issue["id"]}/index.html';check(f.exists(),str(f)+' absent')
 if f.exists():count('issue_pages')
 check(all(any(a['id']==i and a['issue_id']==issue['id'] for a in articles) for i in issue['articles']),f'Issue {issue["id"]} article mapping')
for f in root.rglob('*.html'):
 d=doc(f);count('html_pages')
 for u in d.xpath('//a/@href|//img/@src|//script[@src]/@src|//link[@rel="stylesheet"]/@href|//link[@rel="icon"]/@href'):
  p=urlparse(u)
  if p.scheme or p.netloc or not p.path:continue
  count('internal_links_checked')
  check(local(f,u).is_file(),f'{f.relative_to(root)} broken link: {u}')
 for u in d.xpath('//meta[translate(@http-equiv,"ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz")="refresh"]/@content'):
  m=re.search(r'url=(.*)',u,re.I)
  if m:check(local(f,m.group(1).strip()) .exists(),f'{f.relative_to(root)} redirect broken')
# Canonical main pages only; no aliases in sitemap. Production indexing is explicit.
cfg=json.loads(Path('tools/downloads/config.json').read_text())
production=bool(cfg.get('production_cutover'))
if production:
 for f in root.rglob('*.html'):
  d=doc(f).getroot(); changed=False
  for node in d.xpath('//*[contains(concat(" ",normalize-space(@class)," ")," preview ")]'):
   if 'Archive migration preview' in node.text_content():node.drop_tree();changed=True
  rel=f.parent.relative_to(root).as_posix()
  expected=base+('' if rel=='.' else rel+'/')
  canonical=(f.name=='index.html' and rel!='search' and d.xpath('//link[@rel="canonical"]/@href')==[expected] and not d.xpath('//meta[@http-equiv="refresh"]') and not re.fullmatch(r'article/(view|download)/\d+/\d+',rel))
  if canonical:
   for node in d.xpath('//meta[@name="robots"]'):
    if 'noindex' in node.get('content','').lower():node.set('content','index,follow');changed=True
   check(not any('noindex' in x.lower() for x in d.xpath('//meta[@name="robots"]/@content')),str(f)+' noindex')
  if changed:f.write_text('<!doctype html>\n'+html.tostring(d,encoding='unicode',method='html'),encoding='utf-8')
check(not production or bool(cfg.get('live_endpoint')),'Production tracking configuration')

urls=[]
for f in root.rglob('index.html'):
 d=doc(f); canon=d.xpath('//link[@rel="canonical"]/@href')
 rel=f.parent.relative_to(root).as_posix()
 expected=base+('' if rel=='.' else rel+'/')
 if rel!='search' and canon==[expected] and not d.xpath('//meta[@http-equiv="refresh"]') and not re.fullmatch(r'article/(view|download)/\d+/\d+',rel):
  urls.append(expected)
sitemap=etree.Element('{http://www.sitemaps.org/schemas/sitemap/0.9}urlset',nsmap={None:'http://www.sitemaps.org/schemas/sitemap/0.9'})
for url in sorted(set(urls)):
 item=etree.SubElement(sitemap,'{http://www.sitemaps.org/schemas/sitemap/0.9}url')
 etree.SubElement(item,'{http://www.sitemaps.org/schemas/sitemap/0.9}loc').text=url
(root/'sitemap.xml').write_bytes(etree.tostring(sitemap,xml_declaration=True,encoding='UTF-8',pretty_print=True))
(root/'robots.txt').write_text('User-agent: *\nAllow: /\n'+('Sitemap: '+base+'sitemap.xml\n' if production else ''),encoding='utf-8')
counts['sitemap_urls']=len(urls)
check(len(urls)>=154+37,'Incomplete sitemap')
check(all(base+x['short_path'] in urls for x in articles),'Short article URLs missing from sitemap')
check(not any(re.search(r'/article/view/\d+/$',u) for u in urls),'Legacy articles present in sitemap')
edit=doc(root/'editors/index.html')
check('Managing Editor' in edit.xpath('//h2/text()'),'Managing Editor heading missing')
check(not re.search(r'Journal Admin(?:istration)?\b',' '.join(edit.xpath('//main//text()'))),'Old editorial role still present')
home=doc(root/'index.html')
check([len(x.xpath('.//article')) for x in home.xpath('//*[@role="tabpanel"]')]==[8,8,8],'Homepage article lists')
report={'status':'pass' if not errors else 'fail','checks':counts,'exceptions':warnings,'errors':errors,'preview_indexing':'production canonical pages indexable; legacy aliases retain noindex' if production else 'noindex until custom domain and HTTPS are verified','doi_source':'Crossref snapshot matched to archived DOI, not a fresh per-DOI resolution test','pdf_source':'SHA256 comparison against original import manifest'}
(root/'data/final-audit.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report,indent=2),flush=True)
if errors:raise SystemExit(1)
