/* Static, same-origin search. No analytics or external service. */
(function(){
  function normalize(value) {
    return String(Array.isArray(value) ? value.join(" ") : value ?? "").normalize("NFKD").replace(/\p{M}/gu,"").toLowerCase().replace(/[^\p{L}\p{N}]+/gu," ").trim();
  }
  function search(rows, query="", year="", sort="relevance"){
    const phrase=normalize(query);
    const tokens=[...new Set(phrase.split(/\s+/).filter(Boolean))];
    return rows.map((row,index)=>{
      const fields=[row.title,row.authors,row.keywords,row.doi,row.abstract].map(normalize);
      if(year && String(row.year)!==String(year))return null;
      if(tokens.some(token=>!fields.some(field=>field.includes(token))))return null;
      const weights=[8,5,4,10,1];
      let score=0;
      for(const token of tokens) fields.forEach((field,i)=>{if(field.includes(token))score+=weights[i]});
      if(phrase)fields.forEach((field,i)=>{if(field.includes(phrase))score+=weights[i]*2; if(i===3&&field===phrase)score+=80});
      return {row,score,index};
    }).filter(Boolean).sort((a,b)=>{
      const chronological=(Number(b.row.year)-Number(a.row.year))||String(b.row.date||"").localeCompare(String(a.row.date||""))||a.index-b.index;
      return sort==="oldest" ? -chronological : sort==="newest" ? chronological : b.score-a.score||chronological;
    }).map(x=>x.row);
  }
  if(typeof module!=="undefined"&&module.exports)module.exports={normalize,search};
  if(typeof document==="undefined")return;
  document.addEventListener("DOMContentLoaded",async()=>{
    const form=document.querySelector(".search-controls");
    if(!form)return;
    const query=document.getElementById("search-query"),year=document.getElementById("search-year"),sort=document.getElementById("search-sort");
    const status=document.getElementById("search-status"),results=document.getElementById("search-results"),more=document.getElementById("search-more");
    const params=new URLSearchParams(location.search);
    query.value=params.get("q")||"";
    sort.value=["relevance","newest","oldest"].includes(params.get("sort"))?params.get("sort"):"relevance";
    const node=(tag,cls,value)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(value!==undefined)e.textContent=value;return e};
    const makeLink=(text,href,cls)=>{const a=node("a",cls,text);a.href=href;return a};
    const card=a=>{
      const article=node("article","result");
      article.append(node("div","result-kicker",["Vol. "+a.volume,"No. "+a.issue,a.year].join(" · ")));
      const heading=node("h3");
      if(/^\d{4}\/[1-9]\d*\/$/.test(a.path))heading.append(makeLink(a.title,"../"+a.path));
      else heading.textContent=a.title;
      article.append(heading,node("p","byline",Array.isArray(a.authors)?a.authors.join(", "):a.authors||""));
      if(a.retracted)article.append(node("p","search-notice","Retraction notice / retracted content"));
      if(a.abstract){
        const snippet=String(a.abstract).replace(/\s+/g," ").trim();
        article.append(node("p","search-abstract",snippet.length>240?snippet.slice(0,240).replace(/\s+\S*$/,"")+"…":snippet));
      }
      if(/^10\.\d{4,9}\/.+/.test(a.doi)){
        const foot=node("div","result-foot");
        const doi=makeLink("DOI: "+a.doi,"https://doi.org/"+a.doi,"search-doi");
        doi.target="_blank";doi.rel="noopener noreferrer";foot.append(doi);article.append(foot);
      }
      return article;
    };
    try{
      const response=await fetch("../data/search-index.json");
      if(!response.ok)throw new Error("Index unavailable");
      const rows=await response.json();
      for(const value of [...new Set(rows.map(a=>a.year))].sort((a,b)=>b-a))year.append(new Option(String(value),String(value)));
      const selectedYear=params.get("year")||"";
      if([...year.options].some(o=>o.value===selectedYear))year.value=selectedYear;
      let hits=[],shown=0;
      function append(){
        const end=Math.min(shown+20,hits.length);
        for(let i=shown;i<end;i++)results.append(card(hits[i]));
        shown=end;
        status.textContent=hits.length===0?"No matching articles. Try another term or clear the filters.": hits.length+" "+(hits.length===1?"article":"articles")+" found"+(shown<hits.length?" · Showing "+shown:"");
        more.hidden=shown>=hits.length;
      }
      function render(){
        results.replaceChildren();shown=0;hits=search(rows,query.value,year.value,sort.value);append();
      }
      function update(e){
        if(e)e.preventDefault();
        const next=new URLSearchParams();
        if(query.value.trim())next.set("q",query.value.trim());
        if(year.value)next.set("year",year.value);
        if(sort.value!=="relevance")next.set("sort",sort.value);
        history.replaceState(null,"",location.pathname+(next.size?"?"+next:""));
        render();
      }
      form.addEventListener("submit",update);
      year.addEventListener("change",update);sort.addEventListener("change",update);
      more.addEventListener("click",append);
      render();
    }catch(error){
      status.textContent="Search is temporarily unavailable.";
      status.append(" ",makeLink("Browse the archive","../archives/"));
    }
  });
})();
