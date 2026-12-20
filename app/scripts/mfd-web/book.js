'use strict';
(()=>{
 const dlg=$('book'),form=$('bookForm');
 let state={},choice='',busy=false,epoch=0,editing=null,refresh,confirmDelete=false;
 const write=(id,html)=>{
  const el=$(id);
  if(el._book!==html){el.innerHTML=html;el._book=html}
 };
 const note=text=>put('bookNote',text);
 const title=c=>c.alias||({'AEGS_Idris_P':'伊德里斯 P','ANVL_Hornet_F7A_Mk2':'F7A 大黄蜂 Mk II','ANVL_Lightning_F8C_Exec':'F8C 闪电 行政版','ORIG_m80':'起源 M80','RSI_Constellation_Mk5_Centaurus':'星座 · Centaurus'}[c.model]||c.model.replaceAll('_',' ')||'待识别飞船');
 function tally(a){
  const m=new Map();
  for(const n of a)m.set(n,(m.get(n)||0)+1);
  return [...m]
 }
 function list(a,empty){
  return a.length?tally(a).map(([n,q])=>'<div class="fitItem"><span>'+(state.labels?.[n]?.zh||/^[A-Z0-9]+_\w+_S\d+$/i.test(n)?part(n):esc(n))+'</span><b>× '+q+'</b></div>').join(''):'<p>'+empty+'</p>'
 }
 const icon=(n)=>'<span class="fitIcon">'+ico(n)+'</span>';
 const slots={class:'武器挂点',weapon:'武器',gun:'舰炮',cooler:'冷却器',shield_generator:'护盾发生器',quantum_drive:'量子引擎',jump_drive:'跳跃引擎',power_plant:'发电机',paint:'涂装',radar:'雷达',missile_rack:'导弹架',turret:'炮塔',computer:'计算机',life_support:'生命维持',battery:'电池'};
 function slot(s){
  const name=s.replace(/^hardpoint_/,'');
  const pdc=/^pdc_(\d+)(_gun)?$/.exec(name);
  if(pdc)return '近防炮 '+pdc[1]+(pdc[2]?' · 炮管':'');
  const key=Object.keys(slots).find(k=>name===k||name.startsWith(k+'_'));
  return (key?slots[key]+name.slice(key.length):name).replaceAll('_',' ').replace('left','左').replace('right','右');
 }
 function part(s){
  if(!s)return '—';
  const localized=state.labels?.[s];
  if(localized?.zh)return esc(kit.title(localized));
  const known={Turret_PDC_BEHR_A:'BEHR A 型近防炮塔',Turret_PDC_VNCL:'VNCL 近防炮塔',VNCL_Gen2_LaserCannon_S1:'VNCL 二代激光炮 · S1'};
  if(Object.hasOwn(known,s))return known[s];
  const a=s.replace(/_SCItem$/,'').split('_');
  const size=a.find(v=>/^S\d+$/.test(v));
  const parts=a.filter(v=>v!==size);
  const base=parts.slice(/^(COOL|POWR|SHLD|QDRV|JDRV|RADR|Paint)$/.test(parts[0])?1:0).join(' ').replace('LaserCannon','激光炮').replace('LaserRepeater','激光速射炮').replace('NeutronRepeater','中子速射炮').replace('BallisticGatling','实弹加特林').replace('BallisticCannon','实弹炮');
  return esc((base||s)+(size?' · S'+Number(size.slice(1)):''));
 }
 function badge(c){
  if(!c)return '';
  const tone=c.check?'due':['recorded','snapshot'].includes(c.state)?'ok':'';
  return '<span class="fitCover '+tone+'">'+esc(c.label)+'</span>'
 }
 function coverage(c){
  if(!c)return '';
  const hint={check:'未见本次改装后的成功回执，请在终端核对。',failed:'本次请求未成功，请检查终端。',timeout:'未收到匹配的结果，请检查终端。',pending:'正在等待服务器返回结果。'}[c.state];
  const retry=c.state==='failed'&&c.receipt?'最近一次请求失败，保留上次成功记录。':'';
  return '<section class="fitPolicy"><div class="fitTop"><strong>装备保险</strong>'+badge(c)+'</div>'+
    '<div class="fitDates"><span>改装请求 <b>'+esc(c.modified||'—')+'</b></span><span>成功回执 <b>'+esc(c.receipt||'—')+'</b></span></div>'+
    '<small>'+esc(retry||hint||'仅有日志记录，当前保障以游戏终端为准。')+'</small></section>'
 }
 function history(entries){
  const html=entries.map((e,i)=>{
   const mounts=new Set(e.parts.filter(([p,,,k])=>k==='主舰'&&/^hardpoint_pdc_\d+$/.test(p)).map(r=>r[0]));
   const guns=new Map(e.parts.filter(([p,,,k])=>k==='主舰'&&p.endsWith('_gun')&&mounts.has(p.slice(0,-4))).map(r=>[r[0].slice(0,-4),r]));
   const rows=e.parts.filter(r=>!(r[3]==='主舰'&&guns.get(r[0].slice(0,-4))===r));
   const changes=rows.map(([p,a,b,k])=>{
    const gun=k==='主舰'&&guns.get(p);
    const extra=n=>gun&&gun[n]?'<small>'+part(gun[n])+'</small>':'';
    return '<div class="fitChange"><span>'+esc(slot(p))+'<small>'+esc(k==='主舰'?k:'挂载 '+k)+'</small></span><div>'+part(a)+extra(1)+'</div><span>→</span><strong>'+part(b)+extra(2)+'</strong></div>'
   }).join('');
   const label=mounts.size?'近防炮 '+mounts.size+' 座'+(rows.length>mounts.size?'，另有 '+(rows.length-mounts.size)+' 处变更':''):rows.length+' 处变更';
   return '<details '+(!i?'open':'')+'><summary>'+esc(e.time)+'　·　'+label+'</summary>'+changes+'</details>'
  }).join('');
  return '<h3>改装记录 <small>保存请求 · 未核实装船</small></h3><p>只记录有变动的槽位，同一请求可能涉及子挂载。左右两列分别为拆下和装入。</p>'+(html||'<p>还没有保存请求。可在电脑端导入同版本近期日志。</p>')
 }
 function draw(s){
  if(state.id!==s.id)confirmDelete=false;
  if(editing&&editing.id!==s.id){cancel();note('档案已变更，请重新选择')}
  state=s;
  $('book').querySelector('.kitLang').textContent=['中文','EN','双语'][kit.lang];
  const cur=s.cards?.find(c=>c.id===s.id),using=!!cur&&s.id===s.selected;
  const target=s.target||[];
  const active=s.cards?.find(c=>c.id===s.selected);
  const source=active?s.source+' · '+title(active)+' / '+active.id.slice(0,6).toUpperCase():s.source;
  write('bookCheck','<div class="fitTop"><div><small>当前座舱 '+esc(source||'')+'</small><h2>'+esc(shipCaption(s.ship||'等待驾驶员就座',''))+'</h2></div><b class="'+(s.alert?'warn':['武器一致','与请求一致'].includes(s.state)?'ok':'')+'">'+esc(s.state||'等待遥测')+'</b></div>'+
   (s.source&&s.cover?'<div class="fitCurrent">当前档案 · 装备保险 '+badge(s.cover)+'</div>':'')+
   '<div class="fitCompare"><div><h3>'+icon('gun')+'实装武器</h3>'+list(s.actual,'等待游戏上报武器名称')+'</div><div><h3>'+icon('hit')+(s.fromRequest?'最近改装请求':'当前预期')+'</h3>'+list(target,lanMode?'尚未设置':s.selected?'编辑预期可开始核验':'请选择当前飞船档案')+'</div></div>'+
   (s.fromRequest?'<p>按最近一笔等量换装请求对照，未确认具体挂点。手动保存的预期优先。</p>':'')+
   (s.alert?'<p class="warn">武器名称或数量有差异。请检查选用的档案和游戏内改装是否已保存。</p>':'')+
   '<p>仅比对驾驶员遥测中的武器名称和数量，其他部件暂时无法核实。'+(lanMode?'请在电脑仪表管理个人档案。':'')+'</p>');
  if(lanMode)return;
  $('bookNew').disabled=!s.pilot||!s.model;
  write('bookCards',s.cards.map(c=>'<button data-fit="'+c.id+'" aria-pressed="'+(s.id===c.id)+'"><strong>'+esc(title(c))+'</strong><small>'+(c.id===s.selected?'当前 · ':c.called?'最近叫船 · ':'')+c.id.slice(0,6).toUpperCase()+'　'+c.total+' 次记录</small>'+badge(c.cover)+'</button>').join('')||'<p>驾驶飞船后可新建档案。</p>');
  if(!cur){
   write('bookArchive','');write('bookHistory','');return
  }
  const ok=s.pilot&&s.model&&(!cur.model||s.model.toLowerCase()===cur.model.toLowerCase());
  write('bookArchive','<div class="fitTop"><div><small>所选档案　'+cur.id.slice(0,6).toUpperCase()+'</small><h2>'+esc(title(cur))+'</h2></div><div class="fitTools">'+
   (using?'<small>正在核验此档案</small>':ok?'<button id="bookUse">本次选用</button>':'')+
   '<button id="bookEdit" class="fitPrimary">编辑预期</button><button id="bookDelete">'+(confirmDelete?'确认删除':'删除')+'</button></div></div>'+
   '<p>'+esc(cur.model||'船型未确认')+(s.spawn?'　最近叫船 '+esc(s.spawn):'')+'</p>'+
   coverage(s.archiveCover)+
   (!using?list(s.expected,'尚未指定预期武器'):'')+
   (s.observed?.length?'<details><summary>最近一次实装变化　'+esc(s.observedAt)+'</summary>'+list(s.observed,'')+'</details>':'')+
   (s.saved?'<p>预期保存于 '+esc(s.saved)+'</p>':'')+
   (!using&&ok&&!cur.model?'<p>选用后将关联当前船型，请先核对改装记录。</p>':''));
  $('bookLast').disabled=!s.observed?.length;
  $('bookCapture').disabled=!using||!s.pilot||!s.actual.length;
  write('bookHistory',history(s.history))
 }
 function cancel(){editing=null;form.hidden=true;$('bookArchive').hidden=false;confirmDelete=false}
 async function request(op='view',args={}){
  if(busy||!dlg.open)return;
  busy=true;const seq=epoch,session=key;
  try{
   const data=lanMode?{op}:{op,id:choice,session:state.session,rev:state.rev,...args};
   const resp=await fetch('/book',{method:'POST',cache:'no-store',headers:{'X-Bridge':session||'','X-Fit':encodeURIComponent(JSON.stringify(data))},signal:AbortSignal.timeout(4500)});
   const result=await resp.json();
   if(!dlg.open||seq!==epoch||session!==key)return;
   if(!resp.ok)throw Error(result.error||'档案暂不可用');
   if(op!=='view'){
    choice=result.id||'';cancel();
    note(({edit:'已保存到本机',delete:'已删除',use:'已选用',create:'新档案已选用',import:'正在导入'})[op])
   }
   if(result.info&&result.info!==state.info)note(result.info);
   draw(result);
   if(op==='create')edit()
  }catch(err){if(seq===epoch)note(err.message||'暂时无法读取')}
  finally{if(seq===epoch)busy=false}
 }
 function edit(){
  const cur=state.cards.find(c=>c.id===state.id);
  if(!cur)return;
  choice=cur.id;editing={id:cur.id,rev:state.rev};
  $('bookName').value=cur.alias;
  $('bookItems').value=tally(state.expected).map(([n,v])=>v+' × '+n).join('\n');
  $('bookArchive').hidden=true;form.hidden=false;
  form.scrollIntoView({block:'nearest'})
 }
 $('bookOpen').onclick=()=>{
  if(demo){demo=false;show(last)}
  cockpitUI.close();epoch++;choice='';state={};cancel();busy=false;note('');
  $('bookSide').hidden=lanMode;dlg.classList.toggle('fitRemote',lanMode);
  dlg.showModal();request();refresh=setInterval(()=>request(),1250)
 };
 $('bookClose').onclick=()=>dlg.close();
 dlg.onclose=()=>{
  epoch++;clearInterval(refresh);cancel();state={};choice='';
  for(const id of ['bookCheck','bookCards','bookArchive','bookHistory'])write(id,'');
  $('bookName').value=$('bookItems').value=''
 };
 document.addEventListener('kitlanguage',()=>{if(dlg.open&&state.actual)draw(state)});
 dlg.addEventListener('click',e=>{
  const b=e.target.closest('button');if(!b||lanMode||busy)return;
  if(b.dataset.fit){choice=b.dataset.fit;cancel();note('');request();$('bookMain').scrollTop=0;return}
  const id=state.id;
  switch(b.id){
   case 'bookNew':request('create');break;
   case 'bookUse':request('use',{id});break;
   case 'bookImport':request('import');break;
   case 'bookDelete':
    if(confirmDelete===id)request('delete',{id});else{confirmDelete=id;choice=id;draw(state)}break;
   case 'bookEdit':confirmDelete=false;edit();break;
   case 'bookCancel':cancel();draw(state);break;
   case 'bookLast':$('bookItems').value=tally(state.observed).map(([n,v])=>v+' × '+n).join('\n');break;
   case 'bookCapture':$('bookItems').value=tally(state.actual).map(([n,v])=>v+' × '+n).join('\n');break;
   case 'bookSave':{
    const expected=[];
    for(const line of $('bookItems').value.split('\n').map(x=>x.trim()).filter(Boolean)){
     const m=line.match(/^(\d+)\s*[×*xX]\s*(.+)$/);
     const qty=m?Number(m[1]):1;
     if(qty<1||qty+expected.length>48)return note('武器总数应在 1 到 48 之间');
     for(let i=0;i<qty;i++)expected.push(m?m[2].trim():line)
    }
    request('edit',{...editing,alias:$('bookName').value.trim(),expected});break
   }
  }
 })
})();
