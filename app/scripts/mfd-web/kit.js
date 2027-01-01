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
   let no=0,known=0;const rows=[],ports=[];
   for(const [prefix,base] of specs){
    let max=base;
    for(const it of supplyRows){const m=new RegExp('^'+prefix+'_attach_(\\d+)$','i').exec(String(it.port||''));if(m)max=Math.max(max,+m[1])}
    for(let i=1;i<=max;i++){
     no++;const port=prefix+'_attach_'+i,it=byPort.get(port);
     ports.push('<span'+(it?' class="known"':'')+'>'+no+'</span>');
     if(it)known++;
     if(it){
   const nm=title(it.name||it.label||it.code,it.label||it.code);
      const at=good(it.time)?'最近挂载 '+wall(it.time):'最近挂载';
      rows.push('<button type="button" class="kitSlotRow has-item" data-supply="'+esc(it.port)+'" data-code="'+esc(it.code)+'" title="'+esc(nm+' · '+port+' · '+at)+'" aria-label="'+esc(no+' 号位，'+nm+'，挂点 '+port+'，'+at)+'" aria-haspopup="dialog"><span class="kitSlotNo">'+no+':</span><span class="kitSlotName">'+esc(nm)+'</span></button>')
     }else{
      rows.push('<div class="kitSlotRow empty" aria-label="'+no+' 号位，空"><span class="kitSlotNo">'+no+':</span><span class="kitSlotName">-</span></div>')
     }
    }
   }
   const overview='<div class="bxSlotBar" aria-hidden="true">'+ports.join('')+'</div>';
   return '<section class="kitSupGroup" data-location="'+key+'"><div class="kitSupCat">'+label+
    '<span class="bxKnown" aria-label="有记录的挂点 '+known+' 个，共 '+no+' 个">'+known+' / '+no+'</span></div>'+
    overview+'<div class="kitSlotList">'+rows.join('')+'</div></section>'
  }).join('');
  const at=demo?'演示挂载':good(f?.supplies?.observed_at)?'截至 '+wall(f.supplies.observed_at):'最近观测';
  const worn=['helmet','core','arms','legs','suit','pack'].map(id=>{
   const item=gear[id],txt=title(item,f.pack?.removed?.[id]?'已卸下':'未记录');
   return '<button class="kitWear" data-kit="'+id+'" '+(item?'aria-haspopup="dialog"':'disabled')+'><span>'+slots[id]+(item&&!item.art?' · 仅文字':'')+'</span><b>'+esc(txt)+'</b></button>'
  }).join('');
  return '<aside class="kitSupplies" role="group" aria-label="随身挂载和穿戴"><div class="kitSupHead">'+
   tab('ports','','随身挂载',!wear)+tab('wear','','穿戴',wear)+'</div><div class="kitSupList" tabindex="0">'+
   (wear?worn:sections)+'</div><small class="kitSupNote">'+(wear?'点名称查看装备详情':at+' · 亮格有记录，不含余量')+'</small></aside>'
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
    (unmapped.length?' <button data-kit="wear" class="kitMissing">'+unmapped.map(k=>slots[k]).join('、')+'仅文字 ›</button>':time?layers.length&&(!gear.helmet&&!removed.helmet||!gear.suit)?' · 缺失部位用体模':' · 点部位查看':'')+'</div>'+
   injuryNote(f)+
   '<div class="kitBelt">'+belt.map(k=>'<button data-kit="'+k+'" title="'+esc(title(gear[k]))+'" aria-haspopup="dialog"><span>'+slots[k]+'</span><b>'+esc(title(gear[k]))+'</b></button>').join('')+'</div>'+'</div>'
 }
 function handheld(h){
  const labels=['瞄具','枪口','下挂','模块','弹匣'].filter(n=>n!=='模块'||h?.parts?.[n]);
  return ''+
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
 const bagIcon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linejoin="round" aria-hidden="true"><path d="M9 5V3h6v2M4 20V10a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v10q0 1-1 1H5q-1 0-1-1Z"/><path d="M8 21v-8h8v8M9 9h6M1 12v6h3m16 0h3v-6"/></svg>';
 let section='contents',handKey='',historyOpen=false,serial=0,seen='',lastData=null,failed=false,active=false;
 let rendered=null,renderLang=-1,bagHtml='',logHtml='',wear=false,packSession='',previewMode=false;
 function resetList(){
  section='contents';handKey='';historyOpen=false;serial++;seen='';lastData=null;failed=false;active=false;
  rendered=null;bagHtml=logHtml='';wear=false;packSession=''
 }
 function tab(id,icon,label,on){
  return '<button type="button" data-kit="'+id+'" aria-pressed="'+on+'">'+icon+label+'</button>'
 }
 function list(items){
  if(!lastData)return '<div class="kitWait">'+(failed?'同步失败 <button data-kit="retry">重试</button>':'正在同步…')+'</div>';
  if(rendered!==lastData||renderLang!==lang){
   rendered=lastData;renderLang=lang;
   const row=e=>'<div class="kitItem"><b>'+esc(title(e.item))+'</b><strong>× '+esc(String(e.qty))+'</strong></div>';
   bagHtml=lastData.items.map(row).join('');
   logHtml=lastData.history.map(e=>'<div class="kitMove"><div><time>'+wall(e.time)+'</time><em>'+esc(e.action)+'</em><span>'+esc(e.place)+'</span></div>'+row(e)+'</div>').join('')
  }
  return (items?bagHtml:logHtml)||'<div class="kitWait">'+(items?(lastData.linked?'暂无已确认的物品':'未识别到当前背包'):'暂无存取记录')+'</div>'
 }
 function packCard(f){
  const p=f.pack,bag=section==='contents',name=title(f.gear?.pack,'随身背包');
  const top='<div class="kitCardTabs" role="group" aria-label="随身装备">'+
   tab('contents',bagIcon,'背包',!historyOpen&&bag)+tab('inHand',ico('gun'),'手持装备',!historyOpen&&!bag)+
   '<button type="button" data-kit="history" aria-pressed="'+historyOpen+'" '+(!p?'disabled':'')+'>'+ico('replay')+'存取历史</button>'+language()+'</div>';
  if(historyOpen)return top+'<div class="kitList" data-section="history" tabindex="0" aria-label="存取历史">'+list(false)+'</div>'+
   '<div class="kitStorage"><small>'+(demo?'演示记录 · 仅供预览':'最近 80 条 · 仅统计日志记录')+'</small><button type="button" data-kit="collapse" aria-label="收起存取历史，返回任务目标">收起</button></div>';
  const panel=bag?'<div class="kitBagName"><b>'+esc(name)+'</b><span>'+(p?.linked?esc(String(p.count||0))+' 件':'')+'</span></div>'+
   (!p?'<div class="kitWait">等待背包记录</div>':list(true)):
    handKey?handheld(f.hand):'<div class="kitWait">当前未手持装备</div>';
  return top+'<div class="kitList" data-section="'+section+'" tabindex="0" aria-label="'+(bag?'背包物品':'手持装备')+'">'+panel+'</div>'+
   '<div class="kitStorage"><small>'+(demo?'演示搭配 · 不读取个人物品':bag?'仅统计日志已确认的物品':'根据最近手持记录切换')+'</small></div>'
 }
 // Request once per inventory revision, only while an inventory surface is visible.
 // Never apply a late response to a new session, backpack, demo or hidden page.
 async function refreshPack(d,visible){
  if(!visible||d.status!=='CONNECTED'){if(active)resetList();return}
  if(packSession!==key||previewMode!==demo){resetList();packSession=key;previewMode=demo}
  active=true;
  const f=d.field||{},h=f.hand,now=h?.item?.code||h?.name||h?.item?.zh||'';
  if(handKey!==now){handKey=now;section=now?'inHand':'contents'}
  if(demo){lastData=f.preview||null;return}
  if(!f.pack){
   if(seen||lastData){serial++;seen='';lastData=rendered=null;bagHtml=logHtml='';failed=false}
   historyOpen=false;return
  }
  const stamp=JSON.stringify([f.pack,f.gear?.pack?.code,f.gear?.pack?.time]);
  if(stamp===seen)return;
  if(section!=='contents'&&!historyOpen){
   if(seen){serial++;seen='';lastData=rendered=null;failed=false}
   return
  }
  seen=stamp;lastData=null;failed=false;
  const token=++serial,session=key;
  try{
   const res=await fetch('/inventory',{method:'POST',headers:{'X-Bridge':session},cache:'no-store',signal:AbortSignal.timeout(4000)});
   if(!res.ok)throw Error();
   const data=await res.json();
   if(serial!==token||session!==key||!active||demo)return;
   if(!Array.isArray(data.items)||!Array.isArray(data.history))throw Error();
   lastData=data
  }catch(_){
   if(serial!==token||session!==key||!active||demo)return;
   failed=true
  }
  redraw()
 }
 function switchPanel(id){
  if(!active)return;
  if(id==='retry'){seen='';failed=false}
  else if(id==='history'||id==='collapse'){
   if(!(demo?sample:last)?.field?.pack)return;
   historyOpen=id==='history'&&!historyOpen;
   if(historyOpen&&failed)seen=''
  }else{
   if($('kitDialog').open)$('kitDialog').close();
   historyOpen=false;section=id;if(failed)seen=''
  }
  redraw();
  if(id==='collapse')$('ops').querySelector('[data-kit="history"]')?.focus({preventScroll:true});
  if(historyOpen&&id==='history'){
   const region=$('ops').querySelector('[data-section="history"]');
   if(region){region.scrollTop=0;region.focus({preventScroll:true})}
  }
 }
 document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!e.defaultPrevented&&historyOpen&&!document.querySelector('dialog[open]')){
   e.preventDefault();switchPanel('collapse')
  }
 });
 function inspectSupply(port){
  const it=supplyRows.find(x=>x.port===port)||supplyRows.find(x=>x.code===port);if(!it)return;
  const dlg=$('kitDialog');
  const zh=it.name?.zh||it.label||it.code,en=it.name?.en||'';
  const nm=title(it.name||{zh,en},zh);
  const at=good(it.time)?'最近挂载 '+wall(it.time)+' · ':'';
  dlg.setAttribute('aria-label','随身物品详情');
  dlg.innerHTML='<form method="dialog"><header>'+ico('shield')+'<strong>随身挂载详情</strong><button>返回</button></header><div class="kitInspect">'+
   '<h2>'+esc(nm)+'</h2>'+(en&&en!==zh&&lang===0?'<div>'+esc(en)+'</div>':'')+
   (demo?'<p>演示样例 · '+esc(portLabel(it.port))+'</p>':
   '<p><b>日志挂点：</b>'+esc(it.port)+'（'+esc(portLabel(it.port))+'）</p>'+
   '<p><b>日志物品：</b>'+esc(nm)+' · '+esc(it.code)+'</p>'+
   '<p>'+esc(at)+'按日志观测，此槽位最近一次挂载记录；不代表当前仍在或剩余数量。物品名按日志物品 class 判断，不按挂点名称推断。</p>'+
   (it.code?'<small class="kitCode">'+esc(it.code)+'</small>':''))+'</div></form>';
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
  if(['contents','inHand','history','collapse','retry'].includes(id))return switchPanel(id);
  if(id==='ports'||id==='wear'){wear=id==='wear';redraw();return}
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
 return {body,mount,clear,packCard,refreshPack,title,language,groups,weaponRows,get historyOpen(){return historyOpen},get lang(){return lang}}
})();
