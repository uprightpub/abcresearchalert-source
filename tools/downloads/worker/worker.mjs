const allowed=new Set(["677","669","676","673","668","667","664","658","657","656","652","647","646","653","644","643","640","639","638","631","629","626","618","613","612","611","610","608","604","600","588","584","581","573","567","563","561","557","544","525","513","504","661","497","496","489","488","485","482","477","469","455","451","449","448","447","660","654","602","546","270","269","268","266","265","264","262","261","260","259","258","257","256","255","254","250","249","247","246","237","236","672","662","336","335","334","333","332","331","330","329","328","327","326","325","324","323","322","321","320","319","318","659","655","650","590","317","316","315","314","313","312","311","310","309","651","308","307","306","305","304","303","302","301","300","299","298","297","296","295","294","293","292","291","290","289","288","287","286","285","284","283","282","281","280","279","278","277","276","245","244","243"]);
const origins=new Set(['https://abcresearchalert.com','https://www.abcresearchalert.com','https://uprightpub.github.io']);
const enc=new TextEncoder();
export default {async fetch(request,env){
 const url=new URL(request.url),origin=request.headers.get('Origin')||'';
 const cors=origins.has(origin)?{'Access-Control-Allow-Origin':origin,'Vary':'Origin'}:{};
 const out=(data,status=200)=>new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json','Cache-Control':'no-store',...cors}});
 if(request.method==='OPTIONS')return new Response(null,{status:204,headers:{...cors,'Access-Control-Allow-Methods':'GET,POST,OPTIONS','Access-Control-Allow-Headers':'Content-Type','Access-Control-Max-Age':'86400'}});
 const m=url.pathname.match(/^\/stats\/(\d+)$/);
 if(request.method==='GET'&&m&&allowed.has(m[1])){
  const {results}=await env.DB.prepare('SELECT month, COUNT(*) AS n FROM events WHERE article_id=? GROUP BY month ORDER BY month').bind(m[1]).all();
  return out({article_id:m[1],months:Object.fromEntries(results.map(r=>[r.month,r.n]))});
 }
 if(request.method!=='POST'||url.pathname!=='/event')return out({error:'not found'},404);
 if(!origins.has(origin))return out({error:'origin denied'},403);
 if(!env.DEDUP_SECRET)return out({error:'tracking not configured'},503);
 if(Number(request.headers.get('content-length')||0)>512)return out({error:'invalid request'},400);
 let body;try{const data=await request.text();if(data.length>512)throw Error();body=JSON.parse(data)}catch{return out({error:'invalid request'},400)}
 if(typeof body.id!=='string'||!allowed.has(body.id))return out({error:'unknown article'},400);
 const ua=request.headers.get('User-Agent')||'';
 if(!ua||/bot|crawler|spider|curl|wget|headless/i.test(ua))return out({accepted:false});
 const ip=request.headers.get('CF-Connecting-IP');if(!ip)return out({accepted:false});
 const now=new Date(),month=now.toISOString().slice(0,7),bucket=Math.floor(now.getTime()/1800000);
 // HMAC prevents raw IP/user-agent from being stored; duplicate requests in a 30-minute UTC bucket count once.
 const key=await crypto.subtle.importKey('raw',enc.encode(env.DEDUP_SECRET),{name:'HMAC',hash:'SHA-256'},false,['sign']);
 const digest=await crypto.subtle.sign('HMAC',key,enc.encode([body.id,ip,ua,bucket].join('|')));
 const hex=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');
 await env.DB.prepare('INSERT OR IGNORE INTO events(event_key,article_id,month) VALUES(?,?,?)').bind(hex,body.id,month).run();
 return out({accepted:true});
}};