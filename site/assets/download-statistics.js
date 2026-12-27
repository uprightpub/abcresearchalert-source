(()=>{"use strict";
const panel=document.querySelector('[data-download-statistics="panel"]');
if(!panel)return;
const id=panel.dataset.articleId, mount=panel.querySelector('.stats-chart');
const labels=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const make=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n};
const svg=(tag,attrs)=>{const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs||{}))n.setAttribute(k,v);return n};
function render(root, caption, series, values){
 const yMax=Math.max(4, Math.ceil(Math.max(0,...values.filter(Number.isFinite))/4)*4);
 const chart=svg('svg',{viewBox:'0 0 660 260',role:'img','aria-label':caption+'; missing months are not plotted'});
 chart.append(svg('rect',{x:0,y:0,width:660,height:260,fill:'white'}));
 const x=i=>48+i*53.5,y=v=>218-v/yMax*194;
 for(let i=0;i<=4;i++){const v=yMax*i/4;chart.append(svg('line',{x1:48,y1:y(v),x2:646,y2:y(v),stroke:'#e8e3e1'}));let t=svg('text',{x:40,y:y(v)+4,'text-anchor':'end',fill:'#64585c','font-size':11});t.textContent=String(v);chart.append(t)}
 labels.forEach((m,i)=>{let t=svg('text',{x:x(i),y:239,'text-anchor':'middle',fill:'#64585c','font-size':11});t.textContent=m;chart.append(t)});
 let prev=null;values.forEach((v,i)=>{if(!Number.isFinite(v)){prev=null;return}if(prev!==null)chart.append(svg('line',{x1:x(prev),y1:y(values[prev]),x2:x(i),y2:y(v),stroke:'#4084b9','stroke-width':2.5}));let c=svg('circle',{cx:x(i),cy:y(v),r:3.5,fill:'#4084b9'}),t=svg('title');t.textContent=labels[i]+': '+v; c.append(t);chart.append(c);prev=i});
 root.append(chart);const detail=make('details');detail.append(make('summary','Monthly data table'));const table=make('table');let h=make('tr');h.append(make('th','Month'),make('th',series));table.append(h);values.forEach((v,i)=>{let r=make('tr');r.append(make('td',labels[i]),make('td',Number.isFinite(v)?String(v):'Not available'));table.append(r)});detail.append(table);root.append(detail);
}
async function init(){
 const response=await fetch(panel.dataset.source);if(!response.ok)throw Error('statistics unavailable');
 const data=await response.json(),a=data.articles[id];if(!a)throw Error('article not mapped');
 let live=null;
 if(data.live_endpoint&&a.pdf_available){
  const ep=data.live_endpoint.replace(/\/$/,'');
  try{const r=await fetch(ep+'/stats/'+id,{credentials:'omit'});if(r.ok)live=await r.json()}catch{}
 }
 mount.replaceChildren();
 const series=[{key:'ojs',label:'Historical OJS downloads',months:a.months}];
 if(live&&live.article_id===id&&live.months){
  const months={...live.months}, current=new Date().toISOString().slice(0,7), start=data.live_start.slice(0,7);
  if(current>=start&&months[current]===undefined)months[current]=0;
  series.push({key:'live',label:'New site PDF link requests',months});
  mount.append(make('p','Live tracking since '+data.live_start+' (UTC). Counts are PDF link requests, not completed downloads. The first month may be partial.','stats-note'));
 }else if(data.live_endpoint&&a.pdf_available){mount.append(make('p','Live statistics temporarily unavailable. Historical counts are unaffected.','stats-note'))}
 const usable=series.filter(s=>Object.keys(s.months).length);
 if(!usable.length){mount.append(make('p','Monthly download data is not yet available. The historical total above is retained without estimating missing months.','stats-note'));return}
 const controls=make('div',undefined,'stats-controls'), source=make('select'), year=make('select'), graph=make('div');
 source.setAttribute('aria-label','Statistics source');year.setAttribute('aria-label','Statistics year');
 for(const s of usable){const o=make('option',s.label);o.value=s.key;source.append(o)}
 function draw(){const s=usable.find(s=>s.key===source.value);graph.replaceChildren();const vals=labels.map((_,i)=>s.months[year.value+'-'+String(i+1).padStart(2,'0')]??null);render(graph,s.label+' '+year.value,s.label,vals);graph.append(make('p','Unreported months are left blank; historical and new-site statistics are not combined.','stats-note'))}
 function years(){const s=usable.find(s=>s.key===source.value);year.replaceChildren();for(const y of [...new Set(Object.keys(s.months).map(k=>k.slice(0,4)))].sort().reverse()){let o=make('option',y);o.value=y;year.append(o)}draw()}
 controls.append(source,year);mount.append(controls,graph);source.addEventListener('change',years);year.addEventListener('change',draw);years();
}
init().catch(()=>{mount.textContent='Monthly statistics could not be loaded. The historical OJS total remains available.'});
})();