'use strict';
const kit=(()=>{
 const modes=['中文','EN','双语'],slots={helmet:'头盔',core:'胸甲',arms:'臂甲',legs:'腿甲',suit:'基底服',pack:'背包',w1:'武器 1',w2:'武器 2',w3:'武器 3',side:'副手',tool:'工具 1',tool2:'工具 2',held:'手持'};
 const bodyParts={head:'头部',torso:'躯干',leftArm:'左臂',rightArm:'右臂',leftLeg:'左腿',rightLeg:'右腿'};
 // Vector regions in the 480 x 600 equipment-art projection. Front is the
 // default; back view mirrors arm/leg regions only. Colouring is additionally
 // alpha-masked to the visible worn layers, so no blank/background is painted.
 const regionPoints={
  head:[[240,8],[224,14],[212,24],[204,38],[201,52],[202,68],[203,78],[207,88],[216,98],[228,105],[240,110],[252,105],[264,98],[273,88],[277,78],[278,68],[279,52],[276,38],[268,24],[256,14]],
  torso:[[190,70],[202,70],[204,78],[208,88],[218,98],[230,106],[240,110],[250,106],[262,98],[272,88],[276,78],[278,70],[290,70],[299,100],[299,120],[299,140],[299,160],[315,180],[330,200],[330,240],[311,260],[305,276],[305,280],[178,280],[178,276],[169,260],[150,240],[150,200],[165,180],[181,160],[181,140],[181,120],[181,100]],
  leftArm:[[480,0],[290,0],[290,70],[299,100],[299,120],[299,140],[299,160],[315,180],[330,200],[330,240],[330,270],[480,270]],
  rightArm:[[0,0],[190,0],[190,70],[181,100],[181,120],[181,140],[181,160],[165,180],[150,200],[150,240],[150,270],[0,270]],
  leftLeg:[[240,280],[480,280],[480,600],[240,600]],
  rightLeg:[[0,280],[240,280],[240,600],[0,600]]
 };
 let lang=0,back=false,gear={},weapons=[],held=null,supplyRows=[];
 const blobs=new Map(),loading=new Map();
 try{lang=[0,1,2].includes(+localStorage.getItem('kitLanguage'))?+localStorage.getItem('kitLanguage'):0}catch(_){}
 function title(o,fallback='—'){
  if(!o?.zh)return fallback;
  return lang===0?o.zh:lang===1?o.en||o.zh:[...new Set([o.zh,o.en].filter(Boolean))].join(' / ')
 }
 function language(){return '<button type="button" class="kitLang" title="切换装备名称语言" aria-label="切换装备名称语言，当前'+modes[lang]+'" data-kit="lang">'+modes[lang]+'</button>'}
 function redraw(){
  const d=demo?sample:last;
  if(d)show(d)
 }
 function clear(){
  gear={};held=null;weapons=[];back=false;supplyRows=[];align.disconnect();
  resetList();hardpoints.clear();
  const modal=$('kitDialog');
  if(modal.open)modal.close();
  modal.replaceChildren();
  for(const url of blobs.values())URL.revokeObjectURL(url);
  blobs.clear();loading.clear()
 }
 async function picture(img){
  const url=img.dataset.piece,session=key;
  if(!url||!session)return;
  if(!blobs.has(url)){
   if(!loading.has(url)){
    const req=fetch('/gear/'+url,{headers:{'X-Bridge':session},signal:AbortSignal.timeout(6000)})
     .then(r=>{if(!r.ok)throw Error();return r.blob()})
     .then(b=>{
      if(key!==session||loading.get(url)!==req)return;
      if(blobs.size>=60){const oldest=blobs.keys().next().value;URL.revokeObjectURL(blobs.get(oldest));blobs.delete(oldest)}
      blobs.set(url,URL.createObjectURL(b))
     }).catch(()=>{}).finally(()=>{if(loading.get(url)===req)loading.delete(url)});
    loading.set(url,req)
   }
   await loading.get(url)
  }
  if(!img.isConnected||session!==key)return;
  if(blobs.has(url)){
   const body=img.closest('.kitBody');
   if(!img._tintLoad){img._tintLoad=true;img.addEventListener('load',()=>syncTint(body))}
   img.src=blobs.get(url);syncTint(body)
  }
  else img.closest('.kitShape')?.classList.add('failed')
 }
 // Anchor callouts to the 480 x 600 projection even in wide or portrait cards.
 const align=new ResizeObserver(entries=>{
  for(const {target:box,contentRect:{width:w,height:h}} of entries){
   if(!w||!h)continue;
   const scale=Math.min(w/480,h/600);
   box.querySelectorAll('svg path[data-point]').forEach(path=>{
    const [u,t,r,v]=path.dataset.point.split(',').map(Number);
    const x=50+(u-240)*scale*100/w,y=50+(t-300)*scale*100/h;
    path.setAttribute('d','M'+x+' '+y+' L'+(r?77:23)+' '+v+' H'+(r?83:17));
    path.nextElementSibling.setAttribute('cx',x);
    path.nextElementSibling.setAttribute('cy',y)
   })
  }
 });
 function mount(el){
  align.disconnect();
  const box=el.querySelector('.kitShape');
  if(box)align.observe(box);
  el.querySelectorAll('img[data-piece]').forEach(picture);
  syncTint(el)
 }
 function injuryTone(severity){
  const s=String(severity||'');
  if(/重|严/.test(s))return 'severe';
  if(/中/.test(s))return 'moderate';
  if(/轻|微/.test(s))return 'mild';
  return ''
 }
 function injuryTints(f){
  const parts=f?.injury?.parts||{},out=[];
  for(const part of Object.keys(bodyParts)){
   const v=parts[part];if(!v||v.status!=='injured')continue;
   const tone=injuryTone(v.severity);if(!tone)continue;
   const mirror=back&&['leftArm','rightArm','leftLeg','rightLeg'].includes(part);
   const pts=regionPoints[part].map(p=>mirror?[480-p[0],p[1]]:p);
   out.push('<div class="kitTintLayer" data-tint="'+part+'" data-part="'+part+'" data-tone="'+tone+'" aria-hidden="true"><svg viewBox="0 0 480 600" preserveAspectRatio="xMidYMid meet"><polygon points="'+pts.map(p=>p.join(',')).join(' ')+'"/></svg></div>')
  }
  return out.join('')
 }
  function syncTint(el){
  if(!el)return;
  const imgs=[...el.querySelectorAll('.kitFrame img[data-piece]')].filter(i=>i.complete&&i.naturalWidth>0&&/^blob:/.test(i.src));
  for(const layer of el.querySelectorAll('.kitTintLayer')){
   const chosen=imgs.filter(i=>layer.dataset.part==='torso'||!i.hasAttribute('data-pack'));
   if(!chosen.length){layer.style.visibility='hidden';layer.style.maskImage='';layer.style.webkitMaskImage='';continue}
   const mask=chosen.map(i=>'url("'+i.src+'")').join(',');
   layer.style.maskImage=mask;layer.style.webkitMaskImage=mask;layer.style.visibility='visible'
  }
  }
 const alphaCache=new WeakMap();
 function alphaAt(img,u,v){
  if(!img||!img.complete||!img.naturalWidth)return 0;
  let data=alphaCache.get(img);
  if(!data){
   try{
    const c=document.createElement('canvas');c.width=480;c.height=600;
    const g=c.getContext('2d',{willReadFrequently:true});g.clearRect(0,0,480,600);g.drawImage(img,0,0,480,600);
    data=g.getImageData(0,0,480,600).data;alphaCache.set(img,data)
   }catch(_){return 0}
  }
  return data[(v*480+u)*4+3]||0
 }
 function hitSlot(fig,x,y){
  const r=fig.getBoundingClientRect();if(!r.width||!r.height)return '';
  const s=Math.min(r.width/480,r.height/600);
  const u=Math.floor((x-(r.left+(r.width-480*s)/2))/s),v=Math.floor((y-(r.top+(r.height-600*s)/2))/s);
  if(u<0||u>=480||v<0||v>=600)return '';
  const imgs=[...fig.querySelectorAll('.kitFrame img[data-piece][data-slot]')];
  for(let i=imgs.length-1;i>=0;i--){
   const img=imgs[i],slot=img.dataset.slot;
   if(!slot||!gear[slot])continue;
   if(alphaAt(img,u,v)>24)return slot
  }
  return ''
 }
 function injuryNote(f){
  const parts=f?.injury?.parts||{},active=[];
  for(const part of Object.keys(bodyParts)){
   const v=parts[part];if(!v||!['injured','treated'].includes(v.status))continue;
   const treated=v.status==='treated';
   const tone=treated?'':injuryTone(v.severity);
   const cls='kitInjuryChip '+(treated?'treated':'hurt')+(tone?' tone-'+tone:'');
   active.push('<span class="'+cls+'"'+(tone?' data-tone="'+tone+'"':'')+'><b>'+bodyParts[part]+'</b> · '+esc(treated?'已治疗':((v.severity||'伤势')+'，需 '+(v.treatment??'?')+' 级治疗'))+(good(v.time)?' <time>'+wall(v.time)+'</time>':'')+'</span>')
  }
  if(!active.length)return '<div class="kitInjuryNote unknown" role="status"><span>伤情未记录</span></div>';
  const unknown=Object.keys(bodyParts).filter(part=>!parts[part]||parts[part].status==='unknown').length;
  return '<div class="kitInjuryNote" role="status">'+active.join('')+(unknown?'<small>其余 '+unknown+' 个部位未记录</small>':'')+'</div>'
 }
 function crimeBadge(d){
  const v=d?.crew?.crime;let state='missing',text='无数据';
  if(!d||d.status!=='CONNECTED'){state='stale';text='过时'}
  else if(typeof v==='number'&&Number.isFinite(v)){state='valid';text=String(v)}
  return '<span class="kitCrime" data-crime="'+state+'" role="status" aria-label="犯罪等级：'+(state==='valid'?'当前 '+esc(text):text)+'"><small>犯罪等级</small><b>'+esc(text)+'</b></span>'
 }
 function supplies(f){
  const groups=Array.isArray(f?.supplies?.groups)?f.supplies.groups:[];
  let items=Array.isArray(f?.supplies?.items)?f.supplies.items:[];
  if(!items.length&&groups.length){
   items=[];
   for(const g of groups)for(const port of (Array.isArray(g.ports)?g.ports:[]))items.push({...g,port,label:g.label||(typeof g.name==='string'?g.name:'')});
  }
  supplyRows=items.filter(x=>x&&x.code&&x.port);
  const byPort=new Map(supplyRows.map(it=>[String(it.port||'').toLowerCase(),it]));
  // Port topology from the game logs: chest=2 grenade slots, waist=8
  // magazine/charge slots, legs=2 medPen + 2 oxyPen hemostatic slots.
  // A missing/unknown occupant is shown as "-" (never guessed from port name).
  const defs=[['chest','胸部挂载点 · 手雷',[['grenade',2]]],['waist','腰部挂载点 · 弹匣',[['magazine',8]]],['legs','腿部挂载点 · 止血针',[['medpen',2],['oxypen',2]]]];
  const sections=defs.map(([key,label,specs])=>{
   let no=0;const rows=[];
   for(const [prefix,base] of specs){
    let max=base;
    for(const it of supplyRows){const m=new RegExp('^'+prefix+'_attach_(\\d+)$','i').exec(String(it.port||''));if(m)max=Math.max(max,+m[1])}
    for(let i=1;i<=max;i++){
     no++;const port=prefix+'_attach_'+i,it=byPort.get(port);
     if(it){
      const nm=title(it.name||it.label||it.code,it.label||it.code);
      const at=good(it.time)?'最近挂载 '+wall(it.time):'最近挂载';
      rows.push('<button type="button" class="kitSlotRow has-item" data-supply="'+esc(it.port)+'" data-code="'+esc(it.code)+'" title="'+esc(nm+' · '+port+' · '+at)+'" aria-label="'+esc(no+' 号位，'+nm+'，挂点 '+port+'，'+at)+'" aria-haspopup="dialog"><span class="kitSlotNo">'+no+':</span><span class="kitSlotName">'+esc(nm)+'</span></button>')
     }else{
      rows.push('<div class="kitSlotRow empty" aria-label="'+no+' 号位，空"><span class="kitSlotNo">'+no+':</span><span class="kitSlotName">-</span></div>')
     }
    }
   }
   return '<section class="kitSupGroup" data-location="'+key+'"><div class="kitSupCat">'+label+'</div><div class="kitSlotList">'+rows.join('')+'</div></section>'
  }).join('');
  const at=good(f?.supplies?.observed_at)?'截至 '+wall(f.supplies.observed_at):'最近观测';
  return '<aside class="kitSupplies" role="group" aria-label="随身挂载点，最近观测"><div class="kitSupHead"><span>随身挂载点</span><small>'+at+'</small></div>'+sections+
   '<small class="kitSupNote">空位显示 -；仅列最近日志挂载，不代表当前仍在或余量。</small></aside>'
 }
 function portLabel(port){
  const m=/^(magazine|grenade|medpen|oxypen)_attach_(\d+)$/.exec(port||'');
  if(!m)return port||'备用挂点';
  const n={'magazine':'弹匣/电池','grenade':'手雷','medpen':'medPen','oxypen':'oxyPen'}[m[1]];
  return n+' 槽 '+m[2];
 }
 function shape(g,removed,tints=''){
  const front=!back;
  const layers=[['suit','base'],['suit',g.suit?.art],['legs',g.legs?.art],['core',g.core?.art],['arms',g.arms?.art],['helmet',g.helmet?.art],back?['pack',g.pack?.art]:null].filter(x=>x&&x[1]&&/^[a-z0-9]{2,16}$/.test(x[1]));
  const seen=new Set(),pieces=[];
  for(const [slot,art] of layers){if(seen.has(art))continue;seen.add(art);pieces.push({art,slot})}
  const packArt=back?g.pack?.art:null;
  return '<div class="kitShape" title="点击人体部位查看装备详情"><div class="kitFrame '+(g.suit?.art?'':'template')+'">'+pieces.map((p,i)=>'<img alt="" draggable="false" data-piece="'+p.art+'-'+(front?'f':'b')+'.png" data-slot="'+p.slot+'"'+(p.art===packArt?' data-pack="1"':'')+' class="'+(i===0?'base':'')+'">').join('')+(g.helmet?.art?'':removed.helmet?'<svg class="bare" viewBox="0 0 480 600" aria-hidden="true"><path d="M221 102V86Q210 72 212 49Q213 26 240 26Q267 26 268 49Q270 72 259 86V102Z"/></svg>':'<img alt="" class="outline" data-piece="helm-'+(front?'f':'b')+'.png">')+'</div>'+tints+'</div>'
 }
 function body(f,d){
  gear=f.gear||{};held=f.hand||null;
  const removed=f.pack?.removed||{};
  const time=Math.max(0,...Object.values(removed),...Object.values(gear).map(e=>e.time||0));
  const layers=['helmet','core','arms','legs','suit','pack'].filter(k=>gear[k]);
  const unmapped=layers.filter(k=>!gear[k].art);
  const belt=['w1','w2','w3','side','tool','tool2'].filter(k=>gear[k]);
  const tints=injuryTints(f);
  const side=supplies(f);
  return '<div class="opBlock kitBody"><h3>'+ico('shield')+'个人装备<span class="kitTools">'+crimeBadge(d)+'<span class="kitFlip" role="group" aria-label="装备视图">'+
   ['正面','背面'].map((n,i)=>'<button data-kit="view'+i+'" aria-pressed="'+(Number(back)===i)+'">'+n+'</button>').join('')+'</span></span></h3>'+
   '<div class="kitMain">'+(layers.length||Object.keys(removed).length||tints?shape(gear,removed,tints):'<div class="kitEmpty">'+ico('shield')+'等待装备挂载记录</div>')+side+'</div>'+
   '<div class="kitCaption">'+(demo?'演示搭配':time?'装备更新 · '+wall(time):'仅显示本人日志')+
   (unmapped.length?' · '+unmapped.length+' 件仅文字':time?layers.length&&(!gear.helmet&&!removed.helmet||!gear.suit)?' · 缺失部位用体模':' · 点部位查看':'')+'</div>'+
   injuryNote(f)+
   '<div class="kitBelt">'+belt.map(k=>'<button data-kit="'+k+'" aria-haspopup="dialog"><span>'+slots[k]+'</span><b>'+esc(title(gear[k]))+'</b></button>').join('')+'</div>'+'</div>'
 }
 function handheld(h){
  const labels=['瞄具','枪口','下挂','模块','弹匣'].filter(n=>n!=='模块'||h?.parts?.[n]);
  return '<h3>'+ico('gun')+'手持装备'+language()+'</h3>'+
   '<button class="heldTitle" data-kit="held" aria-haspopup="dialog" '+(h?.item?'':'disabled')+'>'+esc(title(h?.item,h?.name||'暂无手持记录'))+'</button>'+
   (h&&good(h.time)?'<small>最近挂载　'+wall(h.time)+'</small>':'')+
   labels.map(n=>'<button class="opLine kitPart" data-kit="'+n+'" '+(h?.addons?.[n]?'':'disabled')+'><span>'+n+'</span><b>'+esc(title(h?.addons?.[n],h?.parts?.[n]||'—'))+'</b></button>').join('')+
   (h?'<small>弹匣显示额定容量，余弹请查看游戏。</small>':'')
 }
 function groups(d){
  const byName=new Map();
  for(const [i,w] of (d.weapons||[]).entries()){
   const key=w.name||'武器 '+(i+1);
   if(!byName.has(key))byName.set(key,[]);
   byName.get(key).push({...w,index:i+1})
  }
  weapons=[...byName.values()];
  return weapons.map((list,i)=>{
   const w=list[0],n=list.filter(x=>x.ready).length;
   const state=n?'就绪':list.every(x=>x.on===false)?'关闭':'等待';
   const size=/_S(\d{1,2})$/i.exec(w.name||'');
   const name=title(w.title,w.name?.replaceAll('_',' ')||'武器 '+w.index);
   return [name,isDestroyer(w)?gunSummary(list).row:n?n+'/'+list.length+' '+state:state,'','gun',size?'S'+Number(size[1]):'',readyTone(list)]
  })
 }
 function weaponRows(rows){
  return '<div class="kitRowsHead"><span>当前席位遥测</span>'+language()+'</div>'+
   (rows.map(([n,v,,,size,color],i)=>'<button class="kitWeapon" data-kit="gun'+i+'"><span>'+esc(size||'武器')+' · ×'+weapons[i].length+'</span><b>'+esc(n)+'</b><strong style="color:'+color+'">'+esc(v)+'</strong></button>').join('')||'<p>暂无武器数据</p>')
 }
 let drawer='',serial=0,seen='',lastData;
 const dlg=document.getElementById('kitDialog');
 const bagIcon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linejoin="round" aria-hidden="true"><path d="M9 5V3h6v2M4 20V10a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v10q0 1-1 1H5q-1 0-1-1Z"/><path d="M8 21v-8h8v8M9 9h6M1 12v6h3m16 0h3v-6"/></svg>';
 function packCard(f){
  const p=f.pack||{},e=p.latest;
  if(!f.pack||demo)return '<div class="kitPending">'+bagIcon+'<span>'+(demo?'演示模式不读取个人存取记录':'等待个人存取记录')+'</span></div>';
  return '<div class="packBar"><button data-kit="contents">'+bagIcon+'背包'+(p.linked&&p.count?' · '+p.count+' 件':'')+'</button>'+
   '<button data-kit="history">存取历史 ›</button></div>'+
   (e?'<button class="packRecent" data-kit="history"><span>'+wall(e.time)+'　'+esc(e.action)+' · '+esc(e.place)+'</span><b>'+esc(title(e.item))+' × '+e.qty+'</b></button>':
    '<small>'+(p.linked?'只统计日志中确认的物品':'等待背包挂载记录')+'</small>')
 }
 function renderList(data){
  lastData=data;
  const showItems=drawer==='contents',rows=showItems?data.items:data.history;
  const area=dlg.querySelector('.packScroll');
  if(!area)return;
  dlg.querySelectorAll('.packTabs button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.kit===drawer)));
  const caption=dlg.querySelector('.packNote');
  caption.textContent=showItems?'仅列出本次日志追踪到的物品，数量可能与游戏库存不同。':'本次游戏最近 80 条记录，按时间倒序显示。';
  const empty=showItems?(data.linked?'暂无已确认的背包物品':'未识别到当前背包'):'暂无存取记录';
  const list=rows.map(e=>'<div class="packEvent"><div><time>'+wall(e.time)+'</time>'+
   (showItems?'':('<strong>'+esc(e.action)+'</strong><span>'+esc(e.place)+'</span>'))+
   '</div><div><b>'+esc(title(e.item))+'</b><em>× '+e.qty+'</em></div></div>').join('');
  area.innerHTML=list||'<p>'+empty+'</p>';
  area.setAttribute('aria-label',showItems?'背包物品':'存取历史')
 }
 async function refreshPack(d){
  if(!drawer||!dlg.open)return;
  if(demo||!d.field?.pack||d.status!=='CONNECTED'){dlg.close();return}
  const stamp=JSON.stringify([d.field.pack,d.field.gear?.pack,d.field.gear?.helmet]);
  if(stamp===seen)return;
  seen=stamp;
  const token=++serial,session=key;
  try{
   const res=await fetch('/inventory',{method:'POST',headers:{'X-Bridge':session},cache:'no-store',signal:AbortSignal.timeout(4000)});
   if(!res.ok)throw Error();
   const data=await res.json();
   if(serial!==token||session!==key||!drawer||!dlg.open)return;
   dlg.querySelector('.packName').textContent=title(d.field.gear?.pack,'当前未确认背包');
   renderList(data)
  }catch(_){
   if(serial===token&&drawer&&dlg.open){
    lastData=null;
    dlg.querySelector('.packScroll').textContent='未能同步，请重新打开。'
   }
  }
 }
 function resetList(){drawer='';seen='';lastData=null;serial++}
 dlg.addEventListener('close',()=>{if(!dlg.open)resetList()});
 function openPack(id){
  if(demo||!last?.field?.pack)return;
  if(!dlg.open||!drawer){
   resetList();
   dlg.setAttribute('aria-label','随身物资');
   dlg.innerHTML='<form method="dialog" class="packWindow"><header>'+bagIcon+'<strong>随身物资</strong><button>返回</button></header>'+
    '<div class="packName"></div><div class="packTabs"><button type="button" data-kit="contents">背包物品</button>'+
    '<button type="button" data-kit="history">存取历史</button></div><section class="packScroll" tabindex="0">正在同步…</section><small class="packNote"></small></form>';
   if(!dlg.open)dlg.showModal()
  }
  drawer=id;
  dlg.querySelectorAll('.packTabs button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.kit===drawer)));
  dlg.querySelector('.packScroll').scrollTop=0;
  if(lastData)renderList(lastData);
  refreshPack(last)
 }
 function inspectSupply(port){
  const it=supplyRows.find(x=>x.port===port)||supplyRows.find(x=>x.code===port);if(!it)return;
  const dlg=$('kitDialog');
  const zh=it.name?.zh||it.label||it.code,en=it.name?.en||'';
  const nm=title(it.name||{zh,en},zh);
  const at=good(it.time)?'最近挂载 '+wall(it.time)+' · ':'';
  dlg.setAttribute('aria-label','随身物品详情');
  dlg.innerHTML='<form method="dialog"><header>'+ico('shield')+'<strong>随身挂载详情</strong><button>返回</button></header><div class="kitInspect">'+
   '<h2>'+esc(nm)+'</h2>'+(en&&en!==zh&&lang===0?'<div>'+esc(en)+'</div>':'')+
   '<p><b>日志挂点：</b>'+esc(it.port)+'（'+esc(portLabel(it.port))+'）</p>'+
   '<p><b>日志物品：</b>'+esc(nm)+' · '+esc(it.code)+'</p>'+
   '<p>'+esc(at)+'按日志观测，此槽位最近一次挂载记录；不代表当前仍在或剩余数量。物品名按日志物品 class 判断，不按挂点名称推断。</p>'+
   (it.code?'<small class="kitCode">'+esc(it.code)+'</small>':'')+'</div></form>';
  if(!dlg.open)dlg.showModal()
 }
 function inspect(id){
  const dlg=$('kitDialog'),group=id.startsWith('gun')?weapons[+id.slice(3)]:null;
  const o=group?group[0].title:id==='held'?held?.item:gear[id]||held?.addons?.[id];
  if(!group&&!o)return;
  const details=group?group.map(w=>'<div class="kitUnit"><span>遥测序号 '+w.index+'</span><b>'+(isDestroyer(w)?gunPower(w):onOff(w.on)+' · '+(w.ready?'就绪':w.on===false?'关闭':'等待'))+'</b></div>').join('')+'<small>'+(group.some(isDestroyer)?driverNote:'序号按遥测顺序排列。点舰影上的挂点可以手动关联。')+'</small>':'';
  const time=o?.time||held?.time;
  const code=group?group[0].name:o?.code;
  dlg.setAttribute('aria-label',group?'武器状态':'装备详情');
  dlg.innerHTML='<form method="dialog"><header>'+ico(group?'gun':'shield')+'<strong>'+esc(group?'武器状态':slots[id]||id)+'</strong><button>返回</button></header><div class="kitInspect">'+
    '<h2>'+esc(o?.zh||code||'未命名')+'</h2>'+(o?.en&&o.en!==o.zh?'<div>'+esc(o.en)+'</div>':'')+
    (o?.desc?'<p>'+esc(o.desc)+'</p>':'')+details+
    (!group&&demo?'<p>演示搭配</p>':!group?'<p>'+(time?'最近挂载 '+wall(time)+' · ':'')+'按日志记录，未确认当前仍在装备。</p>':'')+
    (id==='pack'&&!demo?'<div class="packTabs"><button type="button" data-kit="contents">查看背包物品</button></div>':'')+
    (code?'<small class="kitCode">'+esc(code)+'</small>':'')+'</div></form>';
  if(!dlg.open)dlg.showModal()
 }
 document.addEventListener('click',e=>{
  const sup=e.target.closest('[data-supply]');
  if(sup){inspectSupply(sup.dataset.supply);return}
  const btn=e.target.closest('[data-kit]');if(!btn||btn.disabled)return;
  const id=btn.dataset.kit;
  if(id==='contents'||id==='history')return openPack(id);
  if(id==='lang'){
   lang=(lang+1)%3;
   try{localStorage.setItem('kitLanguage',String(lang))}catch(_){}
   redraw();document.dispatchEvent(new Event('kitlanguage'))
  }else if(id==='view0'||id==='view1'){back=id==='view1';redraw()}
  else inspect(id)
 });
 document.addEventListener('click',e=>{
  if(e.target.closest('[data-kit],[data-supply]'))return;
  const fig=e.target.closest('.kitShape');if(!fig)return;
  const slot=hitSlot(fig,e.clientX,e.clientY);if(slot)inspect(slot)
 });
 return {body,mount,clear,packCard,refreshPack,title,language,handheld,groups,weaponRows,get lang(){return lang}}
})();
