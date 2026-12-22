'use strict';
const kit=(()=>{
 const modes=['中文','EN','双语'],slots={helmet:'头盔',core:'胸甲',arms:'臂甲',legs:'腿甲',suit:'基底服',pack:'背包',w1:'武器 1',w2:'武器 2',w3:'武器 3',side:'副手',tool:'工具 1',tool2:'工具 2',held:'手持'};
 let lang=0,back=false,gear={},weapons=[],held=null;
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
  gear={};held=null;weapons=[];back=false;align.disconnect();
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
  if(blobs.has(url))img.src=blobs.get(url);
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
  el.querySelectorAll('img[data-piece]').forEach(picture)
 }
 function shape(g,removed){
  const front=!back;
  const art=['base',g.suit?.art,g.legs?.art,g.core?.art,g.arms?.art,g.helmet?.art,back?g.pack?.art:null];
  const pieces=[...new Set(art.filter(v=>v&&/^[a-z0-9]{2,16}$/.test(v)))];
  const markers=[['helmet',0,240,60,9],['core',0,199,149,41],['legs',0,192,425,73],['arms',1,357,143,12],['pack',1,298,181,44],['suit',1,267,314,69]];
  const line=markers.map(([k,r,x,y,v])=>'<path class="'+(g[k]?'':'mute')+'" data-point="'+[x,y,r,v].join(',')+'"/><circle r=".85"/>').join('');
  const buttons=markers.map(([k,r,x,y,v])=>'<button data-kit="'+k+'" style="top:'+v+'%;'+(r?'right':'left')+':0" '+(g[k]?'aria-haspopup="dialog" title="'+esc(title(g[k])).replaceAll('"','&quot;')+'"':removed[k]?'class="removed" disabled':'disabled')+'>'+slots[k]+(removed[k]&&!g[k]?'<small>已卸下</small>':'')+'</button>').join('');
  return '<div class="kitShape"><div class="kitFrame '+(g.suit?.art?'':'template')+'">'+pieces.map((k,i)=>'<img alt="" data-piece="'+k+'-'+(front?'f':'b')+'.png" class="'+(i===0?'base':'')+'">').join('')+(g.helmet?.art?'':removed.helmet?'<svg class="bare" viewBox="0 0 480 600" aria-hidden="true"><path d="M221 102V86Q210 72 212 49Q213 26 240 26Q267 26 268 49Q270 72 259 86V102Z"/></svg>':'<img alt="" class="outline" data-piece="helm-'+(front?'f':'b')+'.png">')+'</div>'+
   '<svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">'+line+'</svg>'+buttons+'</div>'
 }
 function body(f){
  gear=f.gear||{};held=f.hand||null;
  const removed=f.pack?.removed||{};
  const time=Math.max(0,...Object.values(removed),...Object.values(gear).map(e=>e.time||0));
  const layers=['helmet','core','arms','legs','suit','pack'].filter(k=>gear[k]);
  const unmapped=layers.filter(k=>!gear[k].art);
  const belt=['w1','w2','w3','side','tool','tool2'].filter(k=>gear[k]);
  return '<div class="opBlock kitBody"><h3>'+ico('shield')+'个人装备<span class="kitFlip" role="group" aria-label="装备视图">'+
   ['正面','背面'].map((n,i)=>'<button data-kit="view'+i+'" aria-pressed="'+(Number(back)===i)+'">'+n+'</button>').join('')+'</span></h3>'+
   (layers.length||Object.keys(removed).length?shape(gear,removed):'<div class="kitEmpty">'+ico('shield')+'等待装备挂载记录</div>')+
   '<div class="kitCaption">'+(demo?'演示搭配':time?'装备更新 · '+wall(time):'仅显示本人日志')+
   (unmapped.length?' · '+unmapped.length+' 件仅文字':time?layers.length&&(!gear.helmet&&!removed.helmet||!gear.suit)?' · 缺失部位用体模':' · 点部位查看':'')+'</div>'+
   '<div class="kitBelt">'+belt.map(k=>'<button data-kit="'+k+'" aria-haspopup="dialog"><span>'+slots[k]+'</span><b>'+esc(title(gear[k]))+'</b></button>').join('')+'</div></div>'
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
 return {body,mount,clear,packCard,refreshPack,title,language,handheld,groups,weaponRows,get lang(){return lang}}
})();
