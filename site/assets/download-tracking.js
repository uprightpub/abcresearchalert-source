(()=>{"use strict";
const script=document.currentScript;if(!script)return;
let endpoint="",articles={};
fetch(script.dataset.source).then(r=>{if(!r.ok)throw Error();return r.json()}).then(data=>{endpoint=(data.live_endpoint||"").replace(/\/$/,"");articles=data.articles||{}}).catch(()=>{});
function record(e){
 if(!endpoint||!e.isTrusted||e.button>1)return;
 const a=e.target.closest?.('a');if(!a)return;
 const u=new URL(a.href,location.href);if(u.origin!==location.origin)return;
 const m=u.pathname.match(/\/article\/view\/(\d+)\/\d+\.pdf$/);if(!m||!articles[m[1]]?.pdf_available)return;
 const body=JSON.stringify({id:m[1]});
 fetch(endpoint+'/event',{method:'POST',headers:{'Content-Type':'text/plain'},body,keepalive:true,credentials:'omit'}).catch(()=>{});
}
document.addEventListener('click',record,true);document.addEventListener('auxclick',record,true);
})();