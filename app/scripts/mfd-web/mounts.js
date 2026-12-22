'use strict';
// Atlas coordinates are in the same 704 px projection as the hull. A port is not a weapon index.
// Group inference only. A telemetry array index has no physical meaning.
// Match each caliber independently so missing turret feeds don't hide the pilot guns.
function mountGroup(name){
 const size=/(?:^|_)s(\d{1,2})(?:_|$)/.exec(name);
 return size?(name.includes('_pdc_')?'近防 S':'S')+Number(size[1]):name;
}
function mountProfile(variants,model,guns){
 if(Object.hasOwn(variants,model)&&!mountGeneric.includes(model))return mountFits[variants[model]];
 const simple=s=>s.replace(/[ _.-]+/g,'');
 const alias=simple(model);
 const matches=Object.keys(variants).filter(k=>!mountGeneric.includes(k)&&alias.length>=3&&
  (simple(k)===alias||simple(k.slice(k.indexOf('_')+1))===alias));
 const ids=new Set((matches.length?matches:Object.keys(variants).filter(k=>!mountGeneric.includes(k))).map(k=>variants[k]));
 if(ids.size===1)return mountFits[ids.values().next().value];
 if(!guns.length)return {};
 // Generic hull aliases may be shared by differently armed variants.
 // Accept only a unique fit consistent with the entire reported caliber list.
 const signature=names=>JSON.stringify(names.map(mountGroup).sort());
 const observed=signature(guns.map(w=>(w.name||'').toLowerCase()));
 const fits=[...ids].map(i=>mountFits[i]).filter(f=>
  signature(Object.values(f).flat().map(i=>mountClasses[i]))===observed);
 if(fits.length===1)return fits[0];
 return Object.hasOwn(variants,model)?mountFits[variants[model]]:{}
}
// Stock-empty gun sockets can receive weapons. Use a compatible sibling
// mount only when its size and position agree with the vehicle definition.
function optionalFit(digest,fit,guns){
 const extra=mountOptional[digest];
 if(!extra)return fit;
 const result={...fit};
 for(const [id,refs] of Object.entries(extra)){
  if(fit[id])continue;
  const group=mountGroup(mountClasses[refs[0]]);
  if(guns.some(w=>mountGroup(ordnance.model(w.name))===group))result[id]=refs
 }
 return result
}
function loggedFit(digest,fit,request){
 const result=Object.create(null);
 if(!request)return result;
 const ports=mountNames[digest]||{};
 for(const [slot,items] of Object.entries(request.direct)){
  const id=ports[slot];
  if(id&&items.length)result[id]={items,source:'改装记录'}
 }
 // A replacement below a gimbal has no physical slot ID. Only infer a group
 // if the save replaces every gun of that original type on this exact fit.
 for(const [before,after,count] of request.swaps){
  const matches=Object.entries(fit).filter(([,refs])=>refs.some(i=>mountClasses[i]===before));
  if(!matches.length||matches.some(([id,refs])=>id==='?'||result[id]||refs.some(i=>mountClasses[i]!==before)))continue;
  if(matches.reduce((n,[,refs])=>n+refs.length,0)!==count||mountGroup(before)!==mountGroup(after))continue;
  for(const [id,refs] of matches)result[id]={items:refs.map(()=>after),source:'改装记录 · 同组推断'}
 }
 return result
}
function mountMatch(fit,guns,manual){
 const result=Object.create(null),pool=new Map(),used=new Set(Object.values(manual).flat());
 const norm=s=>String(s||'').toLowerCase().replace(/^entityclassdefinition\./,'').replace(/_\d{8,}$/,'');
 function get(key){
  if(!pool.has(key))pool.set(key,{expected:[],actual:[]});
  return pool.get(key)
 }
 for(const [id,refs] of Object.entries(fit)){
  if(manual[id])continue;
  for(const ref of refs){
   const name=mountClasses[ref];
   get(mountGroup(name)).expected.push({id,name})
  }
 }
 guns.forEach((w,i)=>{
  const name=norm(w.name);
  if(name&&!used.has(i))get(mountGroup(name)).actual.push({i,name})
 });
 const sameList=(a,b)=>JSON.stringify(a.map(x=>x.name).sort())===JSON.stringify(b.map(x=>x.name).sort());
 for(const {expected,actual} of pool.values()){
  const equal=actual.length===expected.length;
  const homogeneous=equal&&new Set(actual.map(w=>w.name)).size===1;
  const stock=equal&&!homogeneous&&sameList(actual,expected);
  const ids=new Set(expected.map(w=>w.id));
  for(const id of ids){
   if(id==='?')continue;
   const r=result[id]??={indices:[],stock:false,issue:'',capacity:fit[id].length};
   if(!equal||(!homogeneous&&!stock&&ids.size>1)){
    r.issue=!actual.length?'无对应遥测':!equal?'数量不符':'同级混装';
    continue
   }
   const defaults=new Set(expected.filter(x=>x.id===id).map(x=>x.name));
   const candidates=stock&&ids.size>1?actual.filter(w=>defaults.has(w.name)):actual;
   r.stock||=stock&&ids.size>1;
   r.indices.push(...candidates.map(w=>w.i))
  }
 }
 // A multi-gun mount is never reported ready from a partial group.
 for(const r of Object.values(result))if(r.issue)r.indices=[];
 return result
}

const hardpoints=(()=>{
 const el=id=>document.getElementById(id),map=el('mountMap'),jump=el('mountJump'),dlg=el('mountDialog');
 const attr=s=>esc(s).replaceAll('"','&quot;');
 const pageSize=8;
 let state=null,stamp='',page=0,selected='',bindings={},draft=new Set(),previous=0;
 const color=w=>w.on===false?'off':isDestroyer(w)?w.on===true?'power':'none':w.ready?'ready':'wait';
 const status=w=>isDestroyer(w)?gunPower(w):({off:'断电',ready:'就绪',wait:'等待'})[color(w)];
 const title=(w,i)=>kit.title(w.title,w.name?.replaceAll('_',' ')||'武器 '+(i+1));
 function clear(){
  state=null;stamp='';page=0;bindings={};selected='';draft.clear();
  map.replaceChildren();map._geometry='';jump.hidden=true;el('mpRoster')?.remove();
  if(dlg.open)dlg.close();
  dlg.replaceChildren()
 }
 function storage(){
  return 'xq:ports:v1:'+state.model+':'+state.digest
 }
 function load(){
  bindings={};
  if(demo||!state.model)return;
  try{
   const rec=JSON.parse(localStorage.getItem(storage())||'null');
   if(rec?.sig!==state.sig)return;
   const taken=new Set();
   for(const [id] of state.ports){
    const ids=rec.links?.[id];
    if(Array.isArray(ids)&&ids.length&&ids.every(i=>Number.isInteger(i)&&state.guns[i]&&!taken.has(i))){
     bindings[id]=[...new Set(ids)];for(const i of ids)taken.add(i)
    }
   }
  }catch(_){}
 }
 function save(){
  if(demo||!state.model)return;
  try{localStorage.setItem(storage(),JSON.stringify({sig:state.sig,links:bindings}))}catch(_){}
 }
 function info(port){
  const [id,,,tag]=port,all=state.guns;
  const auto=state.matches[id],manual=bindings[id];
  const indices=manual||auto?.indices||[];
  const guns=indices.map(i=>all[i]);
  const stock=(state.fit[id]||[]).map(i=>mountClasses[i]);
  if(!guns.length){
   const log=state.logs[id];
   if(log&&(!auto||auto.issue==='无对应遥测')){
    const items=log.items;
    const names=items.map(c=>kit.title(state.request.titles[c],c.replaceAll('_',' ')));
    return {tag,mode:log.source+' · '+state.request.time,tone:'record',reference:'log',uniform:true,
     text:'未确认实装 · 无实时状态',name:[...new Set(names)].join(' / '),count:items.length,
     models:items.every(ordnance.known)?items:[]}
   }
   const reference=auto?.issue==='无对应遥测'&&stock.length>0&&stock.every(ordnance.known);
   return {tag,mode:reference?'原厂参考':'挂点位置',tone:'none',text:auto?.issue||'未校准',
    name:'',models:reference?stock:[],reference}
  }
  const mode=manual?'已校准':state.optional.includes(id)?'≈ 按可选挂点推断':auto.stock?'≈ 按原厂配置推断':'≈ 按同级推断';
  const uniform=guns.every(w=>color(w)===color(guns[0]));
  const shared=!manual&&indices.length>auto.capacity;
  const desc=uniform?status(guns[0]):'状态不一';
  const text=guns.some(isDestroyer)?gunSummary(guns).row:shared?'同组 '+guns.filter(w=>color(w)==='ready').length+'/'+guns.length+' 就绪'+(uniform?(desc==='就绪'?'':' · '+desc):' · 状态不一'):desc;
  const name=[...new Set(guns.map((w,i)=>title(w,indices[i])))].join(' / ');
  const types=guns.map(w=>ordnance.model(w.name));
  const models=shared?(auto.stock?stock:Array(auto.capacity).fill(types[0])):types;
  return {tag,mode,driver:guns.some(isDestroyer),models:models.every(ordnance.known)?models:[],tone:uniform?color(guns[0]):'mixed',text,name,shared,uniform,
    count:manual?indices.length:auto.capacity}
 }
 function roster(){
  const root=el('rows');
  if(!state||tab!==2||!root.classList.contains('weaponList'))return;
  let list=el('mpRoster');
  if(!list){
   list=document.createElement('div');list.id='mpRoster';list.onclick=handle;root.append(list)
  }
  const ports=state.ports.slice(page*pageSize,(page+1)*pageSize);
  const bySize=ports.some(p=>state.matches[p[0]]?.indices.length),logged=ports.some(p=>info(p).reference==='log');
  const html='<div>挂点位置 <small>'+(logged?'记 · 改装记录':bySize?'≈ 自动推断':'点选关联武器')+'</small></div>'+
   ports.map(p=>{
    const id=p[0],v=info(p),ids=bindings[id];
    const short=v.name.split(' ')[0];
    const hint=v.reference==='log'?'改装记录':v.reference?'原厂参考':v.text==='无对应遥测'?'无遥测':v.text==='未校准'?'关联':'待校准';
    const auto=(v.uniform?short:'状态不一')+(v.count>1?' ×'+v.count:'');
    const name=ids?ids.map(i=>'#'+(i+1)).join(' '):v.reference==='log'?'记 · '+auto:v.name?'≈ '+auto:hint;
    const label=[id,v.tag,v.mode,v.name,v.text].filter(Boolean).join(' · ');
    return '<button data-mp="'+id+'" class="mp-'+v.tone+'" title="'+attr(label)+'"><b>'+id+'</b><span>'+v.tag+'</span><small>'+esc(name)+'</small></button>'
   }).join('');
  if(list._html!==html){list.innerHTML=html;list._html=html}
 }
 function paint(){
  const visible=tab===2,ports=state.ports,pages=Math.ceil(ports.length/pageSize);
  const now=ports.slice(page*pageSize,(page+1)*pageSize);
  const out=now.map(info);
  const next=JSON.stringify([state.digest,page,visible,out,bindings]);
  if(next===stamp)return;stamp=next;
  map.hidden=!visible;
  jump.hidden=false;
  const jumpHtml='<button data-mp="switch" aria-pressed="'+visible+'">'+(visible?'收起挂点':'武器挂点')+'</button>'+
    (visible&&pages>1?'<button data-mp="before" aria-label="上一组挂点">‹</button><small>'+(page+1)+'/'+pages+'</small><button data-mp="after" aria-label="下一组挂点">›</button>':'');
  if(jump._html!==jumpHtml){jump.innerHTML=jumpHtml;jump._html=jumpHtml}
  if(!visible){map.replaceChildren();map._geometry='';return}
  // Weapon readiness can fluctuate at telemetry speed. Don't replace the
  // clickable pins, canvases and keyboard focus when only their status changed.
  const geometry=JSON.stringify([state.digest,now,out.map(v=>[v.models,v.reference])]);
  if(map._geometry===geometry){
   roster();
   for(const node of map.querySelectorAll('[data-mp],[data-slot],g[data-port]')){
    const id=node.dataset.mp||node.dataset.slot||node.dataset.port;
    const v=out[now.findIndex(port=>port[0]===id)];
    const old=[...node.classList].find(c=>c.startsWith('mp-'));
    if(old)node.classList.replace(old,'mp-'+v.tone);
    if(node.dataset.port)continue;
    node.title=[id,v.tag,v.mode,v.name,v.text].filter(Boolean).join(' · ');
    if(node.dataset.mp)node.setAttribute('aria-label',node.title)
   }
   return
  }
  map._geometry=geometry;
  // Route leader lines to vertical rails, preserving top-to-bottom order on each side.
  const sorted=now.map(([id,x,y],i)=>({id,x,y,i})).sort((a,b)=>a.x-b.x||a.y-b.y);
  let left=sorted.filter(p=>p.x<50).length;
  left=Math.max(sorted.length-4,Math.min(4,left));
  let lines='',buttons='',models='';
  for(const [side,rows] of [sorted.slice(0,left),sorted.slice(left)].entries()){
   rows.sort((a,b)=>a.y-b.y||Math.abs(a.x-50)-Math.abs(b.x-50));
   rows.forEach(({id,i,x,y},j)=>{
    // Keep all hit targets inside the shield ring, including the 4-face layout.
    const v=out[i],ty=46.3+(j-(rows.length-1)/2)*21;
    const radius=Math.abs(ty-46.3)>23?45:51;
    const edge=50+(side?radius:-radius);
    const label=attr([id,v.tag,v.mode,v.name,v.text].filter(Boolean).join(' · '));
    lines+='<g data-port="'+id+'" class="mp-'+v.tone+'"><path d="M'+x+' '+y+' L'+(side?86:14)+' '+ty+' H'+edge+'"/><circle cx="'+x+'" cy="'+y+'" r="1.28"/></g>';
    if(v.models.length&&v.models.length<=4){
     // In plan view a lower turret can coincide with an upper one. Keep
     // the two location markers distinct and show either mesh in detail.
     let height=Math.min(15,2*Math.min(y+1,101-y));
     const width=Math.max(1,v.models.length)*.33;
     now.forEach(([,px,py],other)=>{
      if(other===i||!out[other].models.length||(!v.reference&&out[other].reference))return;
      const extent=width+Math.max(1,out[other].models.length)*.33;
      height=Math.min(height,Math.max(Math.abs(px-x)*1.8/extent,Math.abs(py-y)*.94))
     });
     if(height>=6)models+='<span class="mpGun mp-'+v.tone+(v.reference==='log'?' mpLogged':v.reference?' mpStock':'')+'" style="left:'+x+'%;top:'+y+'%;height:'+height+'%" data-slot="'+id+'" title="'+label+'"></span>'
    }
    buttons+='<button class="mp-'+v.tone+'" data-mp="'+id+'" style="left:'+edge+'%;top:'+ty+'%" aria-label="'+label+'" title="'+label+'">'+id+'</button>'
   })
  }
  roster();
  map.innerHTML='<svg viewBox="0 0 100 100" aria-hidden="true">'+lines+'</svg>'+models+buttons;
  for(const pin of map.querySelectorAll('.mpGun')){
   const i=now.findIndex(p=>p[0]===pin.dataset.slot);
   ordnance.pin(pin,out[i].models)
  }
 }
 function update(d){
  const digest=/^ships\/([a-f0-9]{64})\.png$/.exec(d.art||'')?.[1];
  const atlas=mountAtlas[digest];
  if(!atlas||!d.ship||d.status!=='CONNECTED'){if(state)clear();return}
  const guns=d.weapons||[], model=(d.model||'').trim().toLowerCase().replace(/^entityclassdefinition\./,'').replace(/_\d{8,}$/,'');
  const sig=JSON.stringify(guns.map(w=>w.name)),note=JSON.stringify(d.refit||null);
  const changed=!state||model!==state.model||state.digest!==digest||state.demo!==demo||state.sig!==sig||state.note!==note;
  if(changed){
   const variants=mountVariants[digest];
   const original=mountProfile(variants,model,guns),fit=optionalFit(digest,original,guns);
   const optional=Object.keys(fit).filter(id=>!original[id]);
   const logs=loggedFit(digest,fit,d.refit);
   // Do not double-count a live class as an additional historical mount.
   const seen=new Set(guns.map(g=>ordnance.model(g.name)));
   for(const id in logs)if(logs[id].items.some(c=>seen.has(c)))delete logs[id];
   const base=mountBaseCounts[digest]??atlas.length;
   const ports=atlas.filter(([id],i)=>i<base||fit[id]||logs[id]);
   state={model,digest,ports,guns,sig,demo,fit,note,logs,optional,request:d.refit};
   if(dlg.open)dlg.close();
   selected='';page=0;stamp='';load();
   state.matches=mountMatch(fit,guns,bindings)
  }else state.guns=guns;
  paint();
  if(dlg.open&&selected)live()
 }
 function preview(v,pending=false){
  const names=pending?[...draft].map(i=>ordnance.model(state.guns[i]?.name)):v.models;
  const models=[...new Set(names.filter(ordnance.known))];
  const key=JSON.stringify([pending,models,v.reference]);
  let box=el('mpPreview');
  if(box._key===key)return;
  // Detaching the old preview keeps a slow mesh load from replacing a newer draft.
  const next=document.createElement('div');
  next.id='mpPreview';next.hidden=true;next._key=key;box.replaceWith(next);
  if(!models.length)return;
  ordnance.preview(next,models.slice(0,4),pending?false:v.reference).then(()=>{
   const caption=next.querySelector('small');
   if(!caption||!next.isConnected)return;
   if(pending)caption.textContent='待关联模型 · 尚未保存　拖动旋转 · 双击复位';
   if(models.length>4)caption.textContent+='　仅展示前 4 类'
  })
 }
 function live(){
  const port=state.ports.find(a=>a[0]===selected);
  if(!port)return;
  const v=info(port),top=el('mpInfo');
  const text=[v.mode,v.name,v.text,v.driver?driverNote:''].filter(Boolean).join(' · ');
  if(top.textContent!==text)top.textContent=text;
  top.className='mp-'+v.tone;
  if(!state.guns.length){preview(v);return}
  const transfer=new Set();
  dlg.querySelectorAll('[data-idx]').forEach(b=>{
   const i=+b.dataset.idx,w=state.guns[i],s=b.querySelector('small');
   const checked=draft.has(i);
   if(b.getAttribute('aria-pressed')!==String(checked))b.setAttribute('aria-pressed',String(checked));
   if(checked&&b.dataset.owner)transfer.add(b.dataset.owner);
   if(s.textContent!==status(w))s.textContent=status(w);
   s.className='mp-'+color(w)
  });
  const before=bindings[selected]||[];
  const same=draft.size===before.length&&before.every(i=>draft.has(i));
  dlg.querySelector('[data-mp=save]').disabled=!draft.size||same;
  preview(v,!!draft.size&&!same);
  const change=el('mpChange');
  const message=transfer.size?'保存后，所选武器将从挂点 '+[...transfer].join('、')+' 移至 '+selected:
   !draft.size&&before.length?'清除手动关联请点「恢复自动」':'仅调整仪表标记，游戏内武器不变';
  change.classList.toggle('mpTransfer',!!transfer.size);
  if(change.textContent!==message)change.textContent=message;
  const count='已选 '+draft.size+' / '+state.guns.length;
  if(el('mpCount').textContent!==count)el('mpCount').textContent=count
 }
 function detail(id){
  const port=state.ports.find(p=>p[0]===id);
  if(!port||dlg.open)return;
  selected=id;
  draft=new Set(bindings[id]||[]);
  const options=state.guns.map((w,i)=>{
   const other=Object.keys(bindings).find(k=>k!==id&&bindings[k].includes(i));
   return '<button data-idx="'+i+'" data-owner="'+attr(other||'')+'"><b>#'+(i+1)+'</b><span>'+esc(title(w,i))+
    (other?'<em>已配挂点 '+esc(other)+'</em>':'')+'</span><small></small></button>'
  }).join('');
  const scope=demo||!state.model?'本次关联仅在当前页面生效。':'关联保存在当前浏览器地址下。';
  dlg.classList.toggle('mpReadOnly',!options);
  dlg.setAttribute('aria-labelledby','mpTitle');
  dlg.innerHTML='<div class="mpHead">'+ico('gun')+'<strong id="mpTitle">挂点 '+esc(id)+'　'+esc(port[3])+'</strong><button data-mp="close">返回</button></div>'+
   '<div class="mpContent"><div class="mpCurrent"><h3>当前挂载</h3><div id="mpInfo"></div><div id="mpPreview" hidden></div>'+
   '<p>'+(/^\d+$/.test(id)?'数字来自机体武器槽。':'字母为舰影定位标记。')+'≈ 表示自动推断，同组状态无法确认单炮编号。</p>'+
   '<p>'+(options?'# 标识遥测顺序。可多选，已关联的序号会移动到此挂点。'+scope:'当前没有武器遥测，暂时无法关联。')+'</p></div>'+
   (options?'<div class="mpChoices"><h3>关联武器 <span id="mpCount" role="status"></span></h3><section aria-label="可关联的武器">'+options+'</section></div>':'')+'</div>'+
   (options?'<div class="mpActions"><div id="mpChange" role="status"></div><button data-mp="reset">恢复自动</button><button data-mp="save" disabled>'+(demo?'演示关联':'保存关联')+'</button></div>':'');
  live();dlg.showModal()
 }
 function handle(e){
  const pin=e.target.closest('[data-slot]');
  if(state&&pin){detail(pin.dataset.slot);return}
  const b=e.target.closest('button');
  if(!state||!b)return;
  if(b.hasAttribute('data-idx')){
   const i=+b.dataset.idx;
   if(draft.has(i))draft.delete(i);else draft.add(i);
   live();return
  }
  const action=b.dataset.mp;
  if(action==='switch'){
   if(tab!==2){previous=tab;tab=2}else{tab=previous===2?0:previous}
   panel(demo?sample:last);return
  }
  if(action==='before'||action==='after'){
   const n=Math.ceil(state.ports.length/pageSize);page=(page+n+(action==='before'?-1:1))%n;paint();return
  }
  if(action==='close'){dlg.close();return}
  if(action==='reset'||action==='save'){
   if(!dlg.open||!selected||!state.guns.length||b.disabled)return;
   if(action==='reset')draft.clear();
   for(const id in bindings){
    bindings[id]=bindings[id].filter(i=>!draft.has(i));
    if(!bindings[id].length||id===selected)delete bindings[id]
   }
   if(draft.size)bindings[selected]=[...draft].sort((a,b)=>a-b);
   save();state.matches=mountMatch(state.fit,state.guns,bindings);dlg.close();paint();return
  }
  detail(action)
 }
 for(const target of [map,jump,dlg])target.addEventListener('click',handle);
 return {update,clear,roster}
})();
