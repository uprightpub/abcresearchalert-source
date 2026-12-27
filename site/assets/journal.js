document.addEventListener('DOMContentLoaded',()=>{
  const tabs=[...document.querySelectorAll('[role=tab]')];
  const show=tab=>{
    tabs.forEach(t=>{
      const active=t===tab;
      t.setAttribute('aria-selected',String(active));
      t.tabIndex=active?0:-1;
      const p=document.getElementById(t.getAttribute('aria-controls'));
      if(p)p.hidden=!active;
    });
  };
  tabs.forEach((t,i)=>{
    t.addEventListener('click',()=>show(t));
    t.addEventListener('keydown',e=>{
      let next=e.key==='ArrowRight'?(i+1)%tabs.length:e.key==='ArrowLeft'?(i+tabs.length-1)%tabs.length:e.key==='Home'?0:e.key==='End'?tabs.length-1:null;
      if(next!==null){e.preventDefault();show(tabs[next]);tabs[next].focus();}
    });
  });
  if(tabs.length)show(tabs[0]);
  for(const b of document.querySelectorAll('.drop-toggle')){
    b.addEventListener('click',e=>{
      const d=b.closest('.nav-drop');
      const open=d.classList.toggle('open');
      b.setAttribute('aria-expanded',String(open));
    });
  }
  document.addEventListener('click',e=>{
    for(const d of document.querySelectorAll('.nav-drop.open')){
      if(!d.contains(e.target)){d.classList.remove('open');d.querySelector('.drop-toggle').setAttribute('aria-expanded','false')}
    }
  });
});
