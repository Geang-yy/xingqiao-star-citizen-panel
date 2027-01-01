'use strict';
(()=>{
 const dlg=$('book'),form=$('bookForm');
 let state={},choice='',busy=false,epoch=0,editing=null,refresh,confirmDelete=false,armedTimer,inflight;
 dlg.querySelector('.bookHead').insertAdjacentHTML('afterbegin',ico('archive'));
 $('bookSide').querySelector('h3').insertAdjacentHTML('beforeend','<span id="bookCount"></span>');
 $('bookCards').insertAdjacentHTML('beforebegin','<input id="bookFilter" type="search" aria-label="搜索船名或编号" placeholder="搜索船名或编号" autocomplete="off" hidden>');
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
 const weapon=n=>(state.labels?.[n]?.zh||/^[A-Z0-9]+_\w+_S\d+$/i.test(n))?part(n):esc(n);
 function list(a,empty){
  return a.length?tally(a).map(([n,q])=>'<div class="fitItem"><span>'+weapon(n)+'</span><b>× '+q+'</b></div>').join(''):'<p>'+empty+'</p>'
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
  const tone=c.check?'due':['recorded','snapshot'].includes(c.state)?'recorded':'';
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
  return '<h3>改装记录 <small>保存请求 · 未核实装船</small></h3><p>每条记录只展示变动的槽位，箭头从拆下的部件指向装入的部件。</p>'+(html||'<p>还没有保存请求。可在电脑端导入同版本近期日志。</p>')
 }
 function compare(s){
  // Same class-name normalization as ship_book: a retrieval suffix isn't a new weapon.
  const norm=n=>String(n).normalize('NFKC').trim().replace(/^([A-Za-z0-9]{2,10}_[A-Za-z0-9_]+)_[0-9]{8,21}$/,'$1');
  const rows=new Map(),actual=s.actual||[],target=s.target||[];
  for(const [key,items] of [['a',actual],['t',target]])for(const value of items){
   const cls=norm(value),id=cls.toLowerCase();
   if(!rows.has(id))rows.set(id,{name:cls,a:0,t:0});
   rows.get(id)[key]++
  }
  const column=s.fromRequest?'最近改装请求':'当前预期';
  const missing=!target.length?(lanMode?'尚未设置预期武器':s.selected?'编辑预期可开始核验。':'请选择当前飞船档案。'):'';
  const body=[...rows.values()].map(({name,a,t})=>{
   const diff=s.alert&&actual.length&&target.length&&a!==t;
   return '<tr'+(diff?' class="fitDiff"':'')+'><th scope="row">'+weapon(name)+'</th><td>'+(actual.length?a:'—')+'</td><td>'+(target.length?t:'—')+'</td></tr>'
  }).join('');
  const long=rows.size>6;
  const limit=long?' class="fitCompare fitLong" role="region" tabindex="0" aria-label="武器核验，可滚动查看全部条目"':' class="fitCompare"';
  return '<div'+limit+'><table aria-label="实装和预期武器数量核验"><thead><tr><th scope="col">'+icon('gun')+'武器名称'+(long?' · '+rows.size+' 类':'')+'</th><th scope="col">实装数量</th><th scope="col">'+column+'</th></tr></thead><tbody>'+body+'</tbody></table>'+
   (!actual.length?'<p>等待游戏上报武器名称。</p>':'')+(missing?'<p>'+missing+'</p>':'')+'</div>'
 }
 const short=id=>esc(id.slice(0,6).toUpperCase());
 const attr=s=>esc(s).replaceAll('"','&quot;');
 const filter=$('bookFilter');
 function cards(){
  const all=state.cards||[];
  const word=filter.value.trim().toLowerCase();
  const matches=word?all.filter(c=>[title(c),c.model,c.id].join(' ').toLowerCase().includes(word)):all;
  $('bookFilter').hidden=all.length<2&&!word;
  put('bookCount',(word?matches.length+' / ':'')+all.length+' 艘');
  write('bookCards',matches.map(c=>'<button data-fit="'+attr(c.id)+'" aria-pressed="'+(state.id===c.id)+'"'+(editing?' disabled':'')+'><strong>'+esc(title(c))+'</strong><small>'+
   (c.id===state.selected?'当前 · ':c.called?'最近叫船 · ':'')+short(c.id)+'　'+esc(c.total)+' 次记录</small>'+badge(c.cover)+'</button>').join('')||
   (word?'<p>未找到相符的档案。</p>':'<p>驾驶飞船后可新建档案。</p>'))
 }
 // The preview must belong to the occupied ship. Never borrow a picture from
 // another model or fetch private artwork just to illustrate an empty archive.
 function sceneCard(data){
  const img=$('ship'),src=img.getAttribute('src')||'';
  const same=data.model&&data.model===frameView.model;
  if(!same||img.hidden||!img.complete||!img.naturalWidth||!(/^(fighter\.svg|f8c\.svg|ships\/[a-f0-9]{64}\.png)$/.test(src)||src.startsWith('blob:')))return '';
  return '<div class="bxShipThumb" aria-hidden="true"><img alt="" draggable="false" src="'+attr(src)+'"></div>'
 }
 function firstFlight(s){
  if(s.cards?.length||editing)return '';
  const ready=s.pilot&&s.model;
  return '<div class="bxEnroll"><strong>'+ico('archive')+'建立第一份档案</strong>'+
   '<div><span>'+ico('pilot')+'</span><p><b>识别载具</b>'+(ready?'已识别当前座舱。':'先进入驾驶席，等待舰船遥测。')+'</p></div>'+
   '<div><span>'+ico('gun')+'</span><p><b>保存预期</b>点击「新建档案」，核对武器清单并保存。已有记录也可以导入近期日志。</p></div>'+
   '<div><span>'+ico('shield')+'</span><p><b>核对实装</b>选用档案后，这里会标出武器名称和数量的差异。</p></div></div>';
 }
 function draw(s){
  if(state.id!==s.id||state.rev!==s.rev)unarm();
  if(editing&&editing.id!==s.id){cancel();note('档案已变更，请重新选择')}
  state=s;
  dlg.querySelector('.kitLang').textContent=['中文','EN','双语'][kit.lang];
  const cur=s.cards?.find(c=>c.id===s.id),using=!!cur&&s.id===s.selected;
  const active=s.cards?.find(c=>c.id===s.selected);
  const source=active?(s.source||'')+' · '+title(active)+' / '+active.id.slice(0,6).toUpperCase():s.source;
  const status=s.alert?'fitAlert':['武器一致','与请求一致'].includes(s.state)?'fitMatch':'';
  write('bookCheck',sceneCard(s)+'<div class="fitTop"><div><small>当前座舱 '+esc(source||'')+'</small><h2>'+esc(shipCaption(s.ship||'等待驾驶员就座',''))+
   '</h2></div><b class="fitStatus '+status+'">'+esc(s.state||'等待遥测')+'</b></div>'+
   (s.source&&s.cover?'<div class="fitCurrent">当前档案 · 装备保险 '+badge(s.cover)+'</div>':'')+
   compare(s)+(s.fromRequest?'<p>按最近一笔等量换装请求对照，未确认具体挂点。手动保存的预期优先。</p>':'')+
   (s.alert?'<p class="fitAlert">武器名称或数量有差异，请检查所选档案和游戏内改装记录。</p>':'')+
   '<p>只核验驾驶员遥测中的武器名称和数量。'+(lanMode?'请在电脑仪表管理个人档案。':'')+'</p>');
  if(lanMode)return;
  $('bookNew').disabled=!!editing||!s.pilot||!s.model;
  $('bookImport').disabled=!!editing;
  cards();
  if(!cur){write('bookArchive',firstFlight(s));write('bookHistory','');return}
  const ok=s.pilot&&s.model&&(!cur.model||s.model.toLowerCase()===cur.model.toLowerCase());
  const tools=confirmDelete===cur.id?
   '<span class="fitDanger">删除此档案和记录？</span><button id="bookDelete" class="fitDangerBtn">确认删除</button><button id="bookKeep">取消</button>':
   (using?'<small>当前核验档案</small>':ok?'<button id="bookUse">本次选用</button>':'')+
   '<button id="bookEdit" class="fitPrimary">编辑预期</button><button id="bookDelete">删除</button>';
  write('bookArchive','<div class="fitTop"><div><small>所选档案　'+short(cur.id)+'</small><h2>'+esc(title(cur))+'</h2></div><div class="fitTools">'+tools+'</div></div>'+
   '<p>'+esc(cur.model||'船型未确认')+(s.spawn?'　最近叫船 '+esc(s.spawn):'')+'</p>'+
   coverage(s.archiveCover)+
   (!using?'<h3>此档案的预期武器</h3>'+list(s.expected||[],'尚未指定预期武器'):'')+
   (s.observed?.length?'<details><summary>最近一次实装变化　'+esc(s.observedAt)+'</summary>'+list(s.observed,'')+'</details>':'')+
   (s.saved?'<p>预期保存于 '+esc(s.saved)+'</p>':'')+
   (!using&&ok&&!cur.model?'<p>选用后将关联当前船型，请先核对改装记录。</p>':''));
  $('bookLast').disabled=!s.observed?.length;
  $('bookCapture').disabled=!using||!s.pilot||!s.actual.length;
  write('bookHistory',history(s.history||[]))
 }
 function unarm(){clearTimeout(armedTimer);confirmDelete=false}
 function cancel(){editing=null;form.hidden=true;$('bookArchive').hidden=false;unarm()}
 async function request(op='view',args={},poll=false){
  if(!dlg.open||demo||(lanMode&&op!=='view')||busy&&(poll||busy!=='poll'))return;
  // A lightweight idle refresh may be pre-empted by an explicit user action.
  inflight?.abort();
  const controller=inflight=new AbortController();
  busy=poll?'poll':op;
  const seq=++epoch,session=key;
  const timer=setTimeout(()=>controller.abort(),4500);
  if(!poll)dlg.setAttribute('aria-busy','true');
  try{
   const data=lanMode?{op}:{op,id:choice,session:state.session,rev:state.rev,...args};
   const resp=await fetch('/book',{method:'POST',cache:'no-store',headers:{'X-Bridge':session||'','X-Fit':encodeURIComponent(JSON.stringify(data))},signal:controller.signal});
   const result=await resp.json();
   if(!dlg.open||seq!==epoch||session!==key)return;
   if(!resp.ok)throw Error(result.error||'档案暂不可用');
   if(op!=='view'){
    choice=result.id||'';cancel();
    note(({edit:'已保存到本机',delete:'已删除',use:'已选用',create:'新档案已选用',import:'正在导入'})[op])
   }
   if(result.info&&result.info!==state.info)note(result.info);
   draw(result);
   if(op==='create')edit();
   else if(!poll&&op!=='import')$('bookMain').scrollTop=0
  }catch(err){
   if(seq===epoch&&dlg.open)note(controller.signal.aborted?'读取超时，请稍后重试':err.message||'暂时无法读取')
  }finally{
   clearTimeout(timer);
   if(seq===epoch){busy=false;inflight=null;dlg.removeAttribute('aria-busy')}
  }
 }
 const lines=items=>tally(items||[]).map(([n,v])=>v+' × '+n).join('\n');
 function edit(){
  const cur=state.cards.find(c=>c.id===state.id);
  if(!cur)return;
  choice=cur.id;editing={id:cur.id,rev:state.rev};
  $('bookName').placeholder=title({...cur,alias:''});
  $('bookName').value=cur.alias||'';
  $('bookItems').value=lines(state.expected);
  $('bookArchive').hidden=true;form.hidden=false;
  draw(state);form.scrollIntoView({block:'nearest'});
  $('bookName').focus({preventScroll:true})
 }
 filter.oninput=()=>{cards();$('bookCards').scrollTo(0,0)};
 $('bookOpen').onclick=()=>{
  if(dlg.open)return;
  cockpitUI.close();epoch++;choice='';state={};cancel();busy=false;note('');
  $('bookSide').hidden=demo||lanMode;dlg.classList.toggle('fitRemote',demo||lanMode);dlg.querySelector('.kitLang').hidden=demo;
  $('bookNew').disabled=$('bookImport').disabled=true;
  dlg.showModal();$('bookBody').scrollTop=$('bookMain').scrollTop=0;
  if(demo){
   note('演示 · 只读');$('bookArchive').hidden=true;write('bookHistory','');
   const list=Array.isArray(sample.weapons)?sample.weapons:[];
   write('bookCheck',sceneCard(sample)+'<div class="fitTop"><div><small>'+esc(sample.maker||'演示数据')+'</small><h2>'+esc(sample.ship||'未进入载具')+'</h2></div><b class="fitStatus">示例档案</b></div>'+
    '<div class="fitCurrent">模拟武器</div><div class="bxArmory">'+(list.map(w=>'<div>'+ico('gun')+'<span>'+esc(w.name||'未识别')+'</span><b class="'+(w.ready?'fitMatch':'')+'">'+(w.ready?'就绪':w.ready===false?'未就绪':'—')+'</b></div>').join('')||'暂无载具武器记录')+'</div>'+
    '<p>演示期间不会读取或修改个人档案。返回仪表，点击「返回实时」后可核对自己的飞船。</p>');
   return
  }
  request();refresh=setInterval(()=>request('view',{},true),1250)
 };
 $('bookClose').onclick=()=>dlg.close();
 dlg.onclose=()=>{
  epoch++;clearInterval(refresh);inflight?.abort();cancel();state={};choice='';
  for(const id of ['bookCheck','bookCards','bookArchive','bookHistory'])write(id,'');
  filter.value=$('bookName').value=$('bookName').placeholder=$('bookItems').value='';
  filter.hidden=true;put('bookCount','');dlg.removeAttribute('aria-busy')
 };
 document.addEventListener('kitlanguage',()=>{if(dlg.open&&state.actual)draw(state)});
 dlg.addEventListener('keydown',e=>{
  if(e.repeat&&(e.key==='Enter'||e.key===' ')&&e.target.closest('button'))e.preventDefault()
 });
 dlg.addEventListener('click',e=>{
  const b=e.target.closest('button');if(!b||b.disabled||lanMode||demo||busy&&busy!=='poll')return;
  if(b.dataset.fit){
   choice=b.dataset.fit;cancel();note('');request();$('bookMain').scrollTop=0;return
  }
  const id=state.id;
  switch(b.id){
   case 'bookNew':filter.value='';request('create');break;
   case 'bookUse':request('use',{id});break;
   case 'bookImport':request('import');break;
   case 'bookDelete':
    if(confirmDelete===id){
     if(e.detail>1)return;
     unarm();request('delete',{id})
    }else{
     confirmDelete=id;choice=id;draw(state);
     $('bookKeep').focus({preventScroll:true});
     armedTimer=setTimeout(()=>{unarm();if(dlg.open)draw(state)},10000)
    }
    break;
   case 'bookKeep':unarm();draw(state);$('bookDelete').focus({preventScroll:true});break;
   case 'bookEdit':unarm();edit();break;
   case 'bookCancel':cancel();draw(state);note('');$('bookEdit')?.focus();break;
   case 'bookLast':$('bookItems').value=lines(state.observed);break;
   case 'bookCapture':$('bookItems').value=lines(state.actual);break;
   case 'bookSave':{
    if(!editing)return;
    const expected=[];
    for(const line of $('bookItems').value.split('\n').map(x=>x.trim()).filter(Boolean)){
     const m=line.match(/^(\d+)\s*[×*xX]\s*(.+)$/);
     const qty=m?Number(m[1]):1,name=m?m[2].trim():line;
     if(qty<1||qty+expected.length>48)return note('武器总数应在 1 到 48 之间');
     if(!name||[...name].length>90||/[\x00-\x1f\x7f]/.test(name))return note('每件武器名称限 1 到 90 个可显示字符');
     for(let i=0;i<qty;i++)expected.push(name)
    }
    request('edit',{...editing,alias:$('bookName').value.trim(),expected});break
   }
  }
 })
})();
