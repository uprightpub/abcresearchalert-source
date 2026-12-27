"""Stable annual article URLs, canonical landing pages and legacy compatibility redirects."""
from pathlib import Path
from collections import defaultdict
from urllib.parse import urljoin, urlsplit, urlunsplit
from lxml import html, etree
import re, json, posixpath

BASE='https://abcresearchalert.com/'
HOSTS={'abcresearchalert.com','www.abcresearchalert.com'}
def prepare(root, articles, issues):
 root=Path(root); manifest=root/'data/article-routes.json'
 known=json.loads(manifest.read_text()) if manifest.exists() else {}
 byid={str(a['id']):a for a in articles}
 if set(known)-set(byid):raise RuntimeError('Existing URL mapping cannot be removed')
 used=defaultdict(set)
 for aid,path in known.items():
  match=re.fullmatch(r'(\d{4})/([1-9]\d*)/',path)
  if not match or int(match[1])!=int(byid[aid]['year']) or int(match[2]) in used[int(match[1])]:
   raise RuntimeError('Invalid or duplicate stable article URL '+str(path))
  used[int(match[1])].add(int(match[2]))
 # Initial allocation and later append-only allocation follow the archived issue TOC.
 ordered=[str(aid) for issue in sorted(issues,key=lambda i:(int(i['year']),int(i['number']),int(i['id']))) for aid in issue['articles']]
 if len(ordered)!=len(byid) or set(ordered)!=set(byid):raise RuntimeError('Incomplete issue/article ordering')
 for aid in ordered:
  a=byid[aid];year=int(a['year'])
  if aid not in known:
   serial=max(used[year],default=0)+1;used[year].add(serial);known[aid]=f'{year}/{serial}/'
  a['short_path']=known[aid]
  a['article_url']=BASE+known[aid]
  a['article_serial']=int(known[aid].split('/')[1])
  if year>=2026 and a.get('doi') and not a.get('legacy_registered_doi'):
   expected=f"10.18034/ra.v{year-2012}.{a['article_serial']}"
   if a['doi'].lower()!=expected:raise RuntimeError('Future DOI and URL serial mismatch: '+aid)
 manifest.write_text(json.dumps(known,indent=2),encoding='utf-8')
 return known

def old_id(root, f, href, routes):
 u=urlsplit(urljoin(BASE+f.relative_to(root).as_posix(),href))
 if u.netloc.lower() not in HOSTS:return None
 path=u.path.strip('/')
 match=re.fullmatch(r'article/view/(\d+)(?:/index\.html)?',path)
 if match and match[1] in routes:return match[1]
 if path.endswith('/index.html'):path=path[:-11]
 return next((aid for aid,p in routes.items() if p.rstrip('/')==path.rstrip('/')),None)

def relative(root, f, target):
 u=urlsplit(target)
 path=posixpath.relpath(u.path.lstrip('/') or '.',f.parent.relative_to(root).as_posix())
 if u.path.endswith('/') and not path.endswith('/'):path+='/'
 return urlunsplit(('', '',path,u.query,u.fragment))

def write(f,d):
 f.write_text('<!doctype html>\n'+html.tostring(d,encoding='unicode',method='html'),encoding='utf-8')

def build(root,articles,routes):
 root=Path(root)
 # Rewrite article landing links everywhere; leave PDF, DOI and external URLs untouched.
 link_count=0
 for f in root.rglob('*.html'):
  if f.parent.relative_to(root).as_posix()+'/' in routes.values():continue
  d=html.parse(str(f)).getroot();changed=False
  for link in d.xpath('//a[@href]'):
   raw=link.get('href');u=urlsplit(urljoin(BASE+f.relative_to(root).as_posix(),raw))
   if u.netloc.lower() not in HOSTS:continue
   match=re.fullmatch(r'/article/view/(\d+)(?:/index\.html)?/?',u.path)
   if match and match[1] in routes:
    dest=BASE+routes[match[1]]
    if u.query:dest+='?'+u.query
    if u.fragment:dest+='#'+u.fragment
    link.set('href',relative(root,f,dest));changed=True;link_count+=1
  if changed:write(f,d)
 # The old article HTML remains the editing source and redirects instantly. The
 # new canonical page is a full independent HTML document, not an iframe or redirect.
 for a in articles:
  aid=str(a['id']);old=root/f'article/view/{aid}/index.html'
  new=root/routes[aid]/'index.html';new.parent.mkdir(parents=True,exist_ok=True)
  d=html.parse(str(old)).getroot();head=d.find('head')
  for node in head.xpath('./meta[translate(@http-equiv,"ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz")="refresh"]'):node.drop_tree()
  for node in d.xpath('//a[@data-legacy-redirect]'):node.drop_tree()
  canon=head.xpath('./link[@rel="canonical"]')
  if len(canon)!=1:raise RuntimeError('Canonical metadata absent '+aid)
  canon[0].set('href',a['article_url'])
  tags=head.xpath('./meta[@name="citation_abstract_html_url"]')
  if not tags:tags=[etree.SubElement(head,'meta',name='citation_abstract_html_url')]
  for node in tags:node.set('content',a['article_url'])
  for node in head.xpath('./meta[@property="og:url" or @name="twitter:url"]'):node.set('content',a['article_url'])
  # Save a new full page with all relative resource/link URLs rebased for its depth.
  new_doc=html.fromstring(html.tostring(d,encoding='unicode'))
  for node in new_doc.xpath('//*[@href or @src or @action or @poster]'):
   for attr in ('href','src','action','poster'):
    raw=node.get(attr)
    if not raw or raw.startswith('#'):continue
    u=urlsplit(raw)
    if u.scheme or u.netloc:continue
    target=urljoin(BASE+old.relative_to(root).as_posix(),raw)
    node.set(attr,relative(root,new,target))
  write(new,new_doc)
  # Static GitHub Pages supports client-side refresh (not a server-side 301).
  # Preserve the old full content and metadata as a reliable editing source/fallback.
  redirect=relative(root,old,a['article_url'])
  etree.SubElement(head,'meta',attrib={'http-equiv':'refresh','content':'0; url='+redirect})
  robots=head.xpath('./meta[@name="robots"]')
  if not robots:robots=[etree.SubElement(head,'meta',name='robots')]
  for n in robots:n.set('content','noindex,follow')
  main=d.xpath('//main')[0]
  fallback=etree.Element('a',href=redirect,attrib={'data-legacy-redirect':'true','class':'button secondary'})
  fallback.text='Continue to article';main.insert(0,fallback)
  write(old,d)
 return link_count
