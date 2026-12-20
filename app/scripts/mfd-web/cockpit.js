'use strict';
const cockpitUI=(()=>{
 const ui=$('cockpit'),grid=$('keys'),banks=$('banks');
 const openBtn=smallBtn('takeDeck','操控台',()=>ui.hidden?open():close());
 $('views').append(openBtn);
 const uid=()=>Array.from(crypto.getRandomValues(new Uint8Array(12)),x=>x.toString(16).padStart(2,'0')).join('');
 let screen=uid(),version=0,timer,refreshing=false,busy=false,seen=0,active='常用',page=0,arm=null,press=null;
 const stamps=new Map();
 let catalog=null,state=null,previousDemo=false,layout=[],choices=[],layoutKey='xingqiao.controls.v1',receiptUntil=0;
 const emotes='👍 😠 😣 🫡 🗣️ 😐 🙇 💨 🙌 🐔 👏 🫴 😭 🕺 👎 😩 💪 😉 😮 😏 👋 😂 🚀 👉 🤬 🫡 🪑 😴 👃 😜 ✊ ✋ 🖐️ 😙'.split(' ');
 const glyph={
  gear:'gear',ifcs_coupled:'link',v_atc_request:'tower','master-mode':'swap','operator-mode':'switch',
  pwr_all:'ignition',pwr_engines:'thr',pwr_weapons:'gun',pwr_shields:'shield','quantum-drive':'qt',
  lights:'lamp',doors_lock:'lock',doors_open:'door',v_invoke_ping:'radar',v_starmap:'map',
  v_eject:'eject',v_self_destruct:'blast',v_emergency_exit:'exit',v_jettison_volatile_cargo:'cargo',
  v_flightready:'hull',vtol:'vtol',transformation:'swap',ifcs_cruise:'speed',ifcs_speed_limiter:'speed',
  v_inc_scan_focus_level:'plus',v_dec_scan_focus_level:'minus',v_ifcs_speed_limiter_up:'plus',v_ifcs_speed_limiter_down:'minus',
  v_atc_loading_area_request:'cargo',toggle_flashlight:'lamp',mobiglas:'watch',pc_pit_inventory:'cargo',
  v_toggle_docking_request:'link',v_toggle_all_portlocks:'lock',v_set_refuel_mode:'fuel',v_target_hail:'tower',
  light_amp:'lamp',toggleEquipHelmet:'helmet',visor_wipe:'helmet',v_scanning_trigger_scan:'hit'
 };
 Object.assign(iconPaths,{
  ignition:'M12 2v10M7 5a9 9 0 1 0 10 0',
  unlocked:'M4 10h16v11H4ZM7 10V7a5 5 0 0 1 10 0M12 14v3',
  doorOpen:'M3 3h18v18H3ZM7 4v16m10-16v16M10 10v4m4-4v4',
  gearUp:'M3 4h18M5 4l4 6h6l4-6M6 10h12M9 20l3-4 3 4',
  lampOff:'M10 5q12-3 12 7t-12 7ZM3 10l4 4m0-4-4 4',
  unlinked:'M9 7l3-3a5 5 0 0 1 7 7l-2 2M7 11l-2 2a5 5 0 0 0 7 7l3-3M4 4l16 16',
  tower:'M9 21l3-12 3 12M10 17h4M8 4a5 5 0 0 0 0 8m8-8a5 5 0 0 1 0 8M5 2a9 9 0 0 0 0 12m14-12a9 9 0 0 1 0 12M12 7v1',
  swap:'M3 8h17l-5-5m6 13H4l5 5',switch:'M3 12a9 9 0 1 0 3-7L3 8m0-6v6h6M12 8v8m-4-4h8',
  lamp:'M10 5q12-3 12 7t-12 7ZM2 8l5-2m-5 6l5-2m-5 6l5-2m-5 6l5-2',
  lock:'M4 10h16v11H4ZM7 10V7a5 5 0 0 1 10 0v3M12 14v3',
  door:'M3 3h18v18H3ZM12 3v18M9 10v4m6-4v4',
  map:'M2 6l7-3 6 3 7-3v15l-7 3-6-3-7 3ZM9 3v15m6-12v15',
  eject:'M12 14V2L6 8m6-6 6 6M3 13l4 8h10l4-8M7 13l2 4h6l2-4',
  blast:'M12 1l2.7 6.7L22 5l-4.4 6L23 16l-7.6.2L15 23l-4.5-5.1L4 21l2-7-5-3 7-1Z',
  exit:'M11 3H4v18h7m-1-9h12l-5-5m5 5-5 5',
  cargo:'M3 7l9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5M12 12v10M7 5l10 5',
  plus:'M4 12h16M12 4v16',minus:'M4 12h16',
  watch:'M7 6l2-5h6l2 5m0 12-2 5H9l-2-5M5 6h14v12H5Zm4 4h6m-6 4h3',
  helmet:'M3 12a9 9 0 0 1 18 0v6l-5 3H8l-5-3ZM5 11h14l-3 5H8Z',
  grid:'M3 3h7v7H3ZM14 3h7v7h-7ZM3 14h7v7H3ZM14 14h7v7h-7Z',
  tool:'M15 3l-3 5 4 4 5-3q1 7-7 6l-6 6a3 3 0 0 1-5-4l7-6Q8 3 15 3Z',
  hand:'M7 12V5q2-4 4 0v5-7q2-3 4 0v8-6q2-2 3 0v7-4q2-2 3 0v8l-4 6H9L2 12q1-3 5 0Z'
 });
 const groupIcon={'常用':'grid','飞行':'hull','能源':'power','战术':'hit','通讯':'tower','人物':'helmet','作业':'tool','社交':'hand','应急':'alert'};
 function icon(k,flag=''){
  const i=catalog.groups['社交'].indexOf(k);
  if(i>=0)return '<span class="mood" aria-hidden="true">'+emotes[i]+'</span>';
  const other=Object.keys(catalog.groups).find(n=>catalog.groups[n].includes(k));
  const alt=flag==='off'?{gear:'gearUp',lights:'lampOff',doors_lock:'unlocked',ifcs_coupled:'unlinked'}[k]:flag==='on'&&k==='doors_open'?'doorOpen':null;
  const svg=ico(alt||glyph[k]||(k.startsWith('wpn_')?'gun':groupIcon[other]||'grid'));
  return flag==='off'&&!alt&&k!=='doors_open'?svg.replace('</svg>','<path d="M3 3l18 18" stroke-width="2.1"/></svg>'):svg
 }
 function say(t,ms=2000){
  receiptUntil=Date.now()+ms;put('receipt',t)
 }
 function stopArm(){
  arm=null;press=null;receiptUntil=0
 }
 function resetView(){
  const prior=screen;screen=uid();version++;busy=false;refreshing=false;clearTimeout(timer);stopArm();seen=0;
  if(state)request('cancel',{},prior).catch(()=>{});
  state=null
 }
 async function request(op,extra={},which=screen){
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),op==='tap'?4200:2000);
  try{
   const res=await fetch('/deck/'+op,{method:'POST',cache:'no-store',signal:controller.signal,
     headers:{'X-Bridge':key,'X-Screen':which,...extra}});
   if(!res.ok)throw Error();
   return await res.json()
  }finally{clearTimeout(timeout)}
 }
 function menu(){
  for(const name of Object.keys(catalog.groups)){
   const b=smallBtn('','',()=>go(name,0));b.removeAttribute('id');b.dataset.bank=name;
   b.innerHTML=ico(groupIcon[name])+'<span></span>';b.lastChild.textContent=name;banks.append(b)
  }
 }
 function open(){
  if(pane==='task')choose(taskReturn);
  previousDemo=demo;ui.hidden=false;$('console').classList.add('inDeck');openBtn.setAttribute('aria-pressed','true');
  resetView();draw();update()
 }
 function close(){
  if(ui.hidden)return;
  if(editor.open)editor.close();
  ui.hidden=true;$('console').classList.remove('inDeck');openBtn.setAttribute('aria-pressed','false');
  resetView();grid.replaceChildren()
 }
 function go(group,p){
  active=group;page=p;resetView();draw();update()
 }
 for(const b of document.querySelectorAll('[data-pane]'))b.addEventListener('click',close);
 $('bankPrev').onclick=()=>go(active,(page+choices.length-1)%choices.length);
 $('bankNext').onclick=()=>go(active,(page+1)%choices.length);
 const portrait=matchMedia('(max-aspect-ratio:11/10)');
 portrait.addEventListener('change',()=>{if(!ui.hidden)go(active,0)});
 function draw(){
  grid.replaceChildren();
  if(!catalog){put('deckMode','读取面板…');return}
  for(const b of banks.children)b.setAttribute('aria-pressed',String(b.dataset.bank===active));
  const slots=active==='常用'?layout:catalog.groups[active].map(k=>[k,1]);
  const columns=portrait.matches?3:5;
  choices=[[]];let count=0;
  for(const [k,span] of slots){
   if(count%columns+span>columns)count+=columns-count%columns;
   if(count+span>15){choices.push([]);count=0}
   choices[choices.length-1].push([k,span]);count+=span
  }
  if(page>=choices.length)page=0;
  put('bankTitle',active==='应急'?'应急操作':active+'面板');
  put('deckPage',(page+1)+' / '+choices.length);
  for(const id of ['bankPrev','bankNext','deckPage'])$(id).hidden=choices.length===1;
  $('deckEdit').hidden=active!=='常用';
  grid.classList.toggle('critical',active==='应急');grid.scrollTop=0;
  for(const [i,[k,wide]] of choices[page].entries()){
   const b=document.createElement('button');
   b.type='button';b.dataset.key=k;b.className='pad'+(isDanger(k)?' danger':'')+(wide===2?' wide':'');
   b.innerHTML='<small>'+String(page*15+i+1).padStart(2,'0')+'</small>'+icon(k)+'<strong></strong><span class="readout"></span>';
   b.querySelector('strong').textContent=catalog.labels[k];
   b.addEventListener('pointerdown',e=>{
    if(e.isPrimary&&e.button===0)press={b,when:performance.now(),x:e.clientX,y:e.clientY,id:e.pointerId,nonce:state?.nonce,demo}
   });
   b.onpointercancel=()=>{press=null};
   b.onpointerup=e=>{
    const a=press;press=null;
    if(!a||a.id!==e.pointerId||a.b!==b||a.demo!==demo||a.nonce!==state?.nonce||Math.hypot(a.x-e.clientX,a.y-e.clientY)>20||document.elementFromPoint(e.clientX,e.clientY)?.closest('button')!==b)return;
    tap(k,Math.round(performance.now()-a.when))
   };
   b.onclick=e=>{if(e.isTrusted&&e.detail===0&&!e.pointerType)tap(k,0)};
   grid.append(b)
  }
  paint()
 }
 const isDanger=k=>catalog.danger.includes(k);
 const demoValues={gear:'已收起',lights:'已开',doors_open:'已关',doors_lock:'已锁',ifcs_coupled:'已耦合','master-mode':'战斗','operator-mode':'飞行','quantum-drive':'待机',pwr_all:'已开',pwr_engines:'已开',pwr_shields:'已开',pwr_weapons:'已开'};
 const pairs=[['已关','已开'],['未锁','已锁'],['已收起','已放下'],['已解耦','已耦合']];
 function indicator(b,k,val){
  const pair=pairs.find(a=>a.includes(val));
  const flag=pair?(val===pair[1]?'on':'off'):['放下中','收起中'].includes(val)?'moving':'';
  if((b.dataset.signal||'')===flag)return;
  if(flag)b.dataset.signal=flag;else delete b.dataset.signal;
  if(pair)b.setAttribute('aria-pressed',String(flag==='on'));else b.removeAttribute('aria-pressed');
  const svg=b.querySelector('.ico');
  if(svg)svg.outerHTML=icon(k,flag)
 }
 function paint(){
  if(ui.hidden||!catalog)return;
  if(arm&&arm.end<=Date.now())stopArm();
  const fresh=state&&performance.now()-seen<1900;
  const available=fresh&&state.access&&state.status==='可操作';
  const mode=demo?'演示 · 不发送':state&&!fresh?'遥测过期':state?.status||'正在同步';
  put('deckMode',mode);$('deckMode').className=demo?'warn':available?'enabled':'';
  if(Date.now()>=receiptUntil)put('receipt',arm?'再次点选「'+catalog.labels[arm.key]+'」确认':demo?'演示中，触摸不会操作游戏':!state?'正在同步…':!state.access?'只读 · 请在电脑的「手机 / 平板」允许操作':state.status==='游戏未开放动作'?'请在游戏设置开启 Game Telemetry Actions':!available?'等待游戏遥测':active==='应急'?'同一键再次确认，4 秒后取消':'点按操作 · 长按键在松开后发送');
  const data=demo?sample:last;
  const info=$('deckInfo'),prefix=data?.ship?shipCaption(data.ship,data.maker)+'　'+fix(data.speed,0,' m/s')+'　护盾 ':'';
  if(!prefix){if(info.firstChild)info.replaceChildren()}
  else{
   if(!info.lastElementChild)info.replaceChildren(document.createTextNode(''),document.createElement('span'));
   if(info.firstChild.nodeValue!==prefix)info.firstChild.nodeValue=prefix;
   const reading=info.lastElementChild;
   if(reading.textContent!==pct(data.shield))reading.textContent=pct(data.shield);
   reading.style.color=vitalColor(data.shield)
  }
  for(const b of grid.children){
   const k=b.dataset.key,[can,v,hold]=state?.keys?.[k]||[];
   const isArmed=k===arm?.key;
   const val=demo?demoValues[k]:fresh?v:null;
   b.classList.toggle('armed',isArmed);
   indicator(b,k,val);
   b.setAttribute('aria-disabled',String(!demo&&(!available||!can)));
   let text=isArmed?'再按确认 · '+Math.ceil((arm.end-Date.now())/1000)+'s':(val||(!demo&&!state?.access?'只读':isDanger(k)?'二次确认':demo?'演示':!available?'—':hold?'可长按':'点按'));
   if(b.querySelector('.readout').textContent!==text)b.querySelector('.readout').textContent=text
  }
 }
 async function update(){
  if(ui.hidden||document.hidden||refreshing||busy||editor.open)return;
  clearTimeout(timer);
  const v=version;refreshing=true;
  try{
   const data=await request('state',{'X-Catalog':catalog?'0':'1'});
   if(v!==version||busy)return;
   if(!data.keys)throw Error();
   if(!catalog){
    catalog={groups:data.groups,labels:data.labels,danger:data.danger};
    layout=catalog.groups['常用'].map(k=>[k,1]);
    try{const arr=JSON.parse(localStorage.getItem(layoutKey));if(Array.isArray(arr)&&arr.length&&arr.length<=45&&arr.every(x=>Array.isArray(x)&&Object.hasOwn(catalog.labels,x[0])&&[1,2].includes(x[1]))&&new Set(arr.map(x=>x[0])).size===arr.length)layout=arr}catch(_){}
    if(!lanMode&&data.layout)layout=data.layout;
    menu();draw()
   }
   if(state?.access&&!data.access){stopArm();say('电脑已撤销操作权限')}
   if(!demo&&state&&arm&&data.nonce!==state.nonce&&arm.bound)stopArm();
   if(arm)arm.bound=true;
   if(!demo&&data.status!=='可操作')arm=null;
   state=data;seen=performance.now()
  }catch(_){if(v===version){stopArm();state=null;say('连接中断，操作已暂停')}}
  finally{if(v===version){refreshing=false;paint();timer=setTimeout(update,450)}}
 }
 async function tap(k,ms){
  if(busy||document.hidden||editor.open||ui.hidden||performance.now()-(stamps.get(k)??-500)<350)return;
  stamps.set(k,performance.now());
  if(arm&&arm.end<=Date.now())stopArm();
  const previous=arm;arm=null;
  const label=catalog.labels[k];
  if(demo){
   if(isDanger(k)&&previous?.key!==k){arm={key:k,end:Date.now()+4000};receiptUntil=0}
   else{const pair=pairs.find(a=>a.includes(demoValues[k]));if(pair)demoValues[k]=pair[1-pair.indexOf(demoValues[k])];say('演示 · '+label+'，未发送')}
   paint();return
  }
  if(!state?.access||!state?.keys?.[k]?.[0]||performance.now()-seen>1900){
    say(!state?'连接中断':!state.access?'请在电脑上允许此设备操作':performance.now()-seen>1900?'遥测过期，已取消':pairs.some(a=>a.includes(state.keys[k]?.[1]))?'当前不可操作':state.keys[k]?.[1]||'当前不可用');paint();return
  }
  const v=version;busy=true;clearTimeout(timer);
  const h={'X-Button':k,'X-Nonce':state.nonce,'X-Hold':String(Math.min(ms,10000))};
  if(previous?.key===k&&previous.proof)h['X-Confirm']=previous.proof;
  say(label+' · 等待回执…');paint();
  try{
   const ans=await request('tap',h);if(v!==version)return;
   if(ans.confirm){arm={key:k,end:Date.now()+4000,proof:ans.confirm};receiptUntil=0}
   else say(label+' · '+(ans.feedback||'未确认'))
  }catch(_){if(v===version)say('未收到回执，请先核对游戏状态')}
  finally{if(v===version){busy=false;paint();update()}}
 }
 function suspend(){
  if(!ui.hidden){resetView();paint();if(!document.hidden&&!editor.open)update()}
 }
 document.addEventListener('visibilitychange',suspend);
 window.addEventListener('blur',()=>{press=null;arm=null});
 for(const id of ['demo','scene','share'])if($(id))$(id).addEventListener('click',suspend);
 setInterval(()=>{if(!ui.hidden){if(previousDemo!==demo){previousDemo=demo;suspend()}paint()}},200);
 const editor=document.createElement('dialog');editor.id='layoutEditor';document.body.append(editor);
 editor.innerHTML='<div class="pairTitle"><strong>编辑常用面板</strong><button id="editClose">取消</button></div><p>点选按键后调整顺序或宽度。下方可添加最多 45 个按键，编辑时不会操作游戏。</p><div id="slots"></div><div class="edActions"><button id="leftSlot">前移</button><button id="rightSlot">后移</button><button id="resizeSlot">加宽</button><button id="removeSlot">移除</button></div><select id="sourceGroup" aria-label="选择来源分组"></select><div id="sourceKeys"></div><div class="edActions"><button id="defaults">恢复初始布局</button><span class="spacer"></span><button id="saveLayout">保存布局</button></div>';
 let draft=[],selected=0;
 function edit(){
  $('slots').replaceChildren(...draft.map(([k,n],i)=>{
   const b=smallBtn('',catalog.labels[k]+(n===2?' ×2':''),()=>{selected=i;edit()});b.setAttribute('aria-pressed',String(i===selected));return b
  }));
  $('leftSlot').disabled=!selected;$('rightSlot').disabled=selected>=draft.length-1;
  $('resizeSlot').disabled=$('removeSlot').disabled=!draft.length;
  $('saveLayout').disabled=!draft.length;put('resizeSlot',draft[selected]?.[1]===2?'标准宽':'加宽');
  $('sourceKeys').replaceChildren(...catalog.groups[$('sourceGroup').value].map(k=>{
   const b=smallBtn('','＋ '+catalog.labels[k],()=>{draft.push([k,1]);selected=draft.length-1;edit()});
   b.disabled=draft.some(a=>a[0]===k)||draft.length>=45;return b
  }))
 }
 $('deckEdit').onclick=()=>{
  if(!catalog)return;
  editor.showModal();suspend();draft=layout.map(a=>a.slice());selected=0;
  $('sourceGroup').replaceChildren(...Object.keys(catalog.groups).map(n=>new Option(n,n)));edit()
 };
 $('sourceGroup').onchange=edit;$('editClose').onclick=()=>editor.close();
 editor.onclose=()=>{if(!ui.hidden)suspend()};
 $('defaults').onclick=()=>{draft=catalog.groups['常用'].map(k=>[k,1]);selected=0;edit()};
 for(const [id,d] of [['leftSlot',-1],['rightSlot',1]])$(id).onclick=()=>{const [slot]=draft.splice(selected,1);selected+=d;draft.splice(selected,0,slot);edit()};
 $('removeSlot').onclick=()=>{draft.splice(selected,1);selected=Math.max(0,selected-1);edit()};
 $('resizeSlot').onclick=()=>{draft[selected][1]=3-draft[selected][1];edit()};
 $('saveLayout').onclick=()=>{
  layout=draft;page=0;draw();editor.close();
  const serial=JSON.stringify(layout);
  try{localStorage.setItem(layoutKey,serial)}catch(_){if(lanMode)say('当前页面已应用，浏览器未允许保存')}
  if(!lanMode)request('layout',{'X-Layout':serial}).then(r=>say(r.saved?'本机布局已保存':'仅当前窗口已应用')).catch(()=>say('本机布局未能保存'))
 };
 return {close}
})();
