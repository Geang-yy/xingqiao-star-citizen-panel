/* 星桥仪表。只读的外框，所有输入依旧由原仪表、配对和操控模块处理。 */
(() => {
 'use strict';
 const el=id=>document.getElementById(id), shell=el('console');
 if(!shell||!el('bxTitle'))return;
 const write=(id,value)=>{const slot=el(id);if(slot&&slot.textContent!==value)slot.textContent=value};
 const pages={
  status:['舰船状态','STATUS'],foot:['人员状态','PERSONAL'],flight:['飞行仪表','FLIGHT'],
  task:['任务简报','MISSION'],deck:['操控台','CONTROLS'],squad:['小队协同','SQUAD'],log:['告警中心','ALERTS']
 };
 // Silhouettes have distinct outer contours, including in dim mode.
 const signs={
  status:'M12 2 21 6v6c0 5-6 9-9 10-3-1-9-5-9-10V6ZM6 12h3l2-4 2 8 2-4h3',
  speed:'M2 9h4l3 3h6l3-3h4M12 5v4m0 6v4M4 15h3m10 0h3M7 5a9 9 0 0 1 10 0M7 19a9 9 0 0 0 10 0',
  route:'M8.5 9 14 4l6 2-4 5-4 1-2 5-4-5zM4 6a10 10 0 0 0 14 14M21 14l-1 3m-15 2-3 3',
  deck:'M3 4h7v7H3zM14 4h7v7h-7zM3 15h7v5H3zM14 15h7v5h-7z',
  mark:'M3 8V4h4m10 0h4v4M7 20H3v-4m18 0v4h-4M12 5v3m0 8v3M5 12h3m8 0h3M12 8l4 4-4 4-4-4z',
  squad:'M12 3l4 9-4-2-4 2zm-7 9 3 8-3-2-3 2zm14 0 3 8-3-2-3 2zM12 14v4',
  journal:'M7 6H4v15h16V6h-3M8 3h8v5H8ZM8 12l2 2 4-4m-6 7h8',
  archive:'M3 6h7l2 2h9v12H3ZM6 3h6l2 2h5M8 12h8M8 16h5',
  replay:'M3 6v5h5M3 10a9 9 0 1 1 1 7M11 8l5 4-5 4z',
  bell:'M12 3 2 20h20zM12 9v4m0 3v.3'
 };
 const painted=new WeakMap();
 function sign(btn){
  const key=btn.dataset.symbol;
  if(painted.get(btn)===key)return;
  const d=signs[key];
  if(!d){painted.delete(btn);btn.style.removeProperty('--symbol');return}
  painted.set(btn,key);
  const svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="'+d+'" stroke="white" stroke-width="1.7" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  btn.style.setProperty('--symbol','url("data:image/svg+xml,'+encodeURIComponent(svg)+'")')
 }
 let keyCount=-1;
 function buttons(){
  const nav=el('views'),visible=[...nav.children].filter(n=>!n.hidden);
  if(keyCount!==visible.length){
   keyCount=visible.length;
   nav.style.setProperty('--bx-count',Math.max(keyCount,1));
   nav.style.setProperty('--bx-half',Math.max(Math.ceil(keyCount/2),1));
   nav.classList.toggle('short-set',keyCount<=5)
  }
  for(const btn of visible)sign(btn);
 }
 buttons();
 const watched=new MutationObserver(changes=>{
  // Ignore changing alert counts and other live text inside a tab.
  if(changes.some(c=>c.target===el('views')||c.type==='attributes'&&c.target.parentElement===el('views')))buttons()
 });
 watched.observe(el('views'),{childList:true,attributes:true,subtree:true,attributeFilter:['hidden','data-symbol']});
 // Pure SVG line work remains legible on small tablets without a second canvas or animation loop.
 const ticks=el('ticks');
 if(ticks){
  let plot='<circle r="215" stroke="#5ba5b3" stroke-opacity=".35" stroke-dasharray="1 5"/>';
  for(let a=0;a<360;a+=90){
   plot+='<g transform="rotate('+a+')"><path stroke="#77dae5" opacity=".64" stroke-width="2" d="M-155 -125v-30h30M-128 -143h-15v15"/><path stroke="#70c5db" stroke-width="3" d="M-105 -265A285 285 0 0 1 -25 -284"/><path stroke="#427783" stroke-width="3" d="M25 -284A285 285 0 0 1 105 -265"/><path fill="#c6fbff" d="M-6 -287L0 -279 6 -287z"/></g>'
  }
  ticks.insertAdjacentHTML('beforeend','<g fill="none" pointer-events="none" aria-hidden="true">'+plot+'</g>');
 }
 let prev='',lastSource,region='',name='',mode='',withHull=false,foot=false;
 function sync(d){
  if(d)lastSource=d;
  if(!lastSource)return;
  const data=lastSource;
  foot=onFoot(data);withHull=!!data.ship&&!foot;
  const pane=shell.classList.contains('inDeck')&&!el('cockpit').hidden?(el('banks').hidden?'flight':'deck'):shell.dataset.focusView||'status';
  const key=pane==='status'&&foot?'foot':pane;
  const [title,sub]=pages[key]||pages.status;
  name=withHull&&pane!=='status'?el('title').textContent:'';
  mode=withHull&&pane!=='status'&&pane!=='flight'?el('mode').firstElementChild.textContent:'';
  if(mode==='—')mode='';
  region=typeof data.place==='string'&&data.place!=='—'?data.place:'';
  const sig=[key,title,sub,mode,name,region].join('\n');
  if(sig===prev)return;
  prev=sig;
  shell.dataset.bxView=key;
  write('bxTitle',title);write('bxSub',sub);write('bxName',name);write('bxMode',mode);write('bxRegion',region);
  el('bxMode').hidden=!mode;el('bxRegion').hidden=!region;
  el('bxName').hidden=!name;
 }
 // A deck change can occur while live data is paused or when demonstrating a static scene.
 const paneWatch=new MutationObserver(()=>sync());
 paneWatch.observe(shell,{attributes:true,attributeFilter:['data-focus-view','class']});
 paneWatch.observe(el('cockpit'),{attributes:true,attributeFilter:['hidden']});
 paneWatch.observe(el('banks'),{attributes:true,attributeFilter:['hidden']});
 globalThis.XQCockpitSkin={update:sync};
 if(typeof frameView!=='undefined')sync(frameView)
})();

// Chart switchboard. Existing controllers still own follow mode, canvas lifetimes and back navigation.
(() => {
 'use strict';
 const by=id=>document.getElementById(id), way=by('way');
 if(!way||!by('waySpace')||!by('wayPlanet')||!by('rail')||!by('wayFind'))return;
 const maps=[
  ['way','区域','M2 6 8 3l8 3 6-3v15l-6 3-8-3-6 3zM8 3v15M16 6v15'],
  ['waySpace','星图','M10 3l2 5 5 2-5 2-2 5-2-5-5-2 5-2zM18 14v8m-4-4h8M19 3v3m-1.5-1.5h3'],
  ['wayPlanet','星球','M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0zM5 12C-7 23 21 13 22 7q0-1.5-4 0'],
  ['rail','交通','M5 13V6q0-3 3-3h8q3 0 3 3v7q0 4-3 4H8q-3 0-3-4zM5 10h14M9 17l-4 5m10-5 4 5M8 13.5h.5m7 0h.5'],
  ['wayAtlas','搜图','M16.5 10a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0zm-1.8 4.7 6 6']
 ];
 const forward={waySpace:'waySpaceOpen',wayPlanet:'wayPlanetOpen',rail:'railOpen',wayAtlas:'wayFind'};
 function jump(id){
  // Use the normal "return to orbit" action to keep the selected system and target.
  if(by('rail').open)by('railBack').click();
  if(id==='waySpace'&&by('wayPlanet').open){by('pgSky').click();return}
  if(by('waySpace').open)by('spBack').click();
  if(by('wayPlanet').open)by('wayPlanet').close();
  if(id==='way')by('wayArea').focus({preventScroll:true});
  else by(forward[id]||'wayClose').click()
 }
 for(const [id] of maps.slice(0,4)){
  const base=id==='way',head=base?way.querySelector('.wayBar'):by(id).querySelector('header');
  const nav=base?head.querySelector('nav'):document.createElement('nav');
  nav.classList.add('bxMaps');nav.setAttribute('aria-label','地图范围');
  if(!base){
   head.prepend(nav);
   const exit=document.createElement('button');
   exit.className='bxReturn';exit.type='button';exit.textContent='返回仪表';
   exit.onclick=()=>jump('console');head.append(exit)
  }
  head.classList.add('bxChart');
  for(const [dest,title,d] of maps){
   const native=base&&forward[dest],btn=native?by(native):document.createElement('button');
   btn.type='button';btn.dataset.chart=dest;
   btn.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+d+'"/></svg>'+title;
   if(dest===id){btn.setAttribute('aria-current','page');btn.disabled=true}
   else if(!native)btn.onclick=()=>jump(dest);
   if(dest==='wayAtlas')btn.setAttribute('aria-label','搜索全部地图');
   nav.append(btn)
  }
 }
})();
