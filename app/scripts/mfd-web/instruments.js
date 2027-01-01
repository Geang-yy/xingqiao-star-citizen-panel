'use strict';
// Local instrument views. No actions, persistence of game data or network access.
let pane='status',scenario=0,baseDemo,recordKey='',currentWarnings=new Map();
const events=[],series=[];
let liveArchive=[];
let taskReturn='status',taskFromDeck=false;
let sampled=0,seriesEpoch='',lastGraphic='',frameView={},shownArt='',lastDemo=false;
function shipImage(path){
 const src=/^(fighter\.svg|f8c\.svg|ships\/[a-f0-9]{64}\.png)$/.test(path)?path:'';
 if(src===shownArt)return;
 const img=$('ship');shownArt=src;
 $('sketch').hidden=true;img.hidden=true;$('unmapped').hidden=false;
 if(!src){img.removeAttribute('src');return}
 img.onload=()=>{if(shownArt!==src)return;img.hidden=false;$('unmapped').hidden=true;$('sketch').hidden=!src.endsWith('.svg')};
 img.onerror=()=>{img.hidden=true;$('unmapped').hidden=false;$('sketch').hidden=true};
 if(lanMode)loadArt(src,img);else img.src=src;
}
function setScene(n){
 scenario=n;
 for(const key of Object.keys(sample)) delete sample[key];
 Object.assign(sample,baseDemo);
 if(n===1)Object.assign(sample,{ship:'F8C Lightning',maker:'ANVIL AEROSPACE',model:'ANVL_Lightning_F8C_Exec',art:document.documentElement.dataset.lightning||'f8c.svg',faces:[1],hp:1,shield:1,boost:1,decoy:48,noise:5,speed:0,g:1,systems:[1,4,1,1,2,2,1,2,2,2],place:'尼克斯 · 人民服务空间站',law:'人民联盟',weapons:[3,3,2,2,3,3,2,2].map(n=>({name:'MXOX_NeutronRepeater_S'+n,title:{zh:'NDB-'+(n===2?'28':'30')+' 中子速射炮',en:'NDB-'+(n===2?'28':'30')+' Repeater'},ready:true,on:true}))});
 if(n===2)Object.assign(sample,{shield:.43,faces:[.12,.74],speed:362,boost:.08,critical:true,hp:.59,vs:-38,gear:3,systems:[3,1,5,5,1,2,1,3,5,3],server:12.2,ping:158});
 if(n===3){
  for(const k of Object.keys(sample))delete sample[k];
  Object.assign(sample,{status:'CONNECTED',game:3,hz:20,fps:83,server:27.1,ping:42,loss:0,frameMs:12.1,gpu:10.6,place:'微科星 · 新巴贝奇',safe:true,law:'微科公司',crew:{...baseDemo.crew,role:0,movement:1,outside:-12.6,heart:92,task:{title:'物资配送',description:'前往新巴贝奇的配送终端，交付最后一箱医疗物资。',done:2,total:3}}});
 }
 // Demo-only records exercise the same tabs as a connected pilot's local journal.
 sample.journal={state:'演示记录',events:[
  ['14:18:06','交付确认',n===3?'医疗物资已交付 2 箱':'补给已交付 2 箱'],
  ['14:11:23','提货完成',n===3?'已装载 3 箱医疗物资':'已装载 4 箱补给'],
  ['14:07:12','接受合约',sample.crew.task.title]
 ],battles:[],total:0,crashes:0,identified:true,mine:0};
 if(n===3)sample.field={gear:Object.fromEntries(Object.entries({
   helmet:['helm','安腾头盔','Antium Helmet'],core:['chest','安腾胸甲','Antium Core'],arms:['arms','安腾臂甲','Antium Arms'],legs:['legs','安腾腿甲','Antium Legs'],
   suit:['base','TCS-4 基底服','TCS-4 Undersuit'],pack:['pack','彭布罗克背包','Pembroke Backpack'],
   w2:['','P8-AR 步枪','P8-AR Rifle'],tool:['','多功能工具','Multi-Tool']
  }).map(([k,[art,zh,en]])=>[k,{art,zh,en,time:1}]))};
 if(n===3){
  // A deterministic, local-only loadout. Never mix the demo with /inventory data.
  const now=new Date(2026,11,30,14,18,6).getTime()/1000;
  const items=[
    ['医疗笔（血红扎）','MedPen (Hemozal)',2],['P8-AR 步枪弹匣（15 发）','P8-AR Magazine (15 cap)',3],
    ['异星水果','Alien Fruit',4],['饮用水','Water',1],['医护宝药瓶','ParaMed Refill',2]
  ].map(([zh,en,qty])=>({item:{zh,en},qty}));
  const history=items.map((row,i)=>({...row,time:now-24*(i+1),action:'存入',place:'仓库 → 背包'}));
  const supply=(prefix,num,zh,en)=>({port:prefix+'_attach_'+num,code:'sample-'+prefix,name:{zh,en},time:now-144});
  sample.crew.crime=0;
  Object.assign(sample.field,{
   seconds:562,downs:0,low:91,missionSeconds:654,
   pack:{linked:true,count:items.reduce((a,b)=>a+b.qty,0)},preview:{linked:true,items,history},
   injury:{parts:{leftArm:{status:'treated',time:now-53}}},
   supplies:{observed_at:now,items:[
    supply('grenade',1,'MK-4 破片手榴弹','MK-4 Frag Grenade'),
    ...[1,2,5].map(i=>supply('magazine',i,items[1].item.zh,items[1].item.en)),
    ...[1,2].map(i=>supply('medpen',i,items[0].item.zh,items[0].item.en))
   ]}
  })
 }
 taskReturn='status';if(pane!=='squad'&&pane!=='flight')pane='status';taskFromDeck=false;tab=0;
}
function initInstruments(){
 // Prefer the browser's trusted activation for window and permission controls.
 // A few touch drivers omit click. Only those taps get a deferred fallback.
 let touch=null,pending=null,compat=null;
 function cancelPending(){
  if(pending)clearTimeout(pending.timer);
  pending=touch=null
 }
 document.addEventListener('pointerdown',e=>{
  cancelPending();compat=null;
  const target=e.target.closest('button');
  if(target&&e.pointerType==='touch'&&e.isPrimary&&!target.disabled)
   touch={id:e.pointerId,target,x:e.clientX,y:e.clientY}
 },true);
 document.addEventListener('pointercancel',cancelPending,true);
 window.addEventListener('blur',cancelPending);
 document.addEventListener('pointerup',e=>{
  const tap=touch;touch=null;
  if(!tap||tap.id!==e.pointerId||e.defaultPrevented||Math.hypot(tap.x-e.clientX,tap.y-e.clientY)>=18||
     tap.target!==document.elementFromPoint(e.clientX,e.clientY)?.closest('button'))return;
  pending=tap;
  tap.timer=setTimeout(()=>{
   if(pending!==tap)return;
   pending=null;
   if(document.hidden||!tap.target.isConnected||tap.target.disabled||
    tap.target!==document.elementFromPoint(e.clientX,e.clientY)?.closest('button'))return;
   compat={x:e.clientX,y:e.clientY,until:performance.now()+420};
   tap.target.click()
  },135)
 },true);
 for(const type of ['mousedown','mouseup','click'])document.addEventListener(type,e=>{
  if(!e.isTrusted)return;
  if(compat&&performance.now()<compat.until&&(e.pointerType==='touch'||e.sourceCapabilities?.firesTouchEvents)&&
     Math.hypot(e.clientX-compat.x,e.clientY-compat.y)<18){
   e.preventDefault();e.stopImmediatePropagation();if(type==='click')compat=null;
   return
  }
  if(type==='click'&&pending&&e.target.closest('button')===pending.target)cancelPending()
 },true);
 baseDemo={...sample,art:document.documentElement.dataset.gladius||'fighter.svg',game:3,fps:76.2,loss:0,frameMs:13.1,gpu:10.2,peak:5.4,thrust:.63,density:.87,engaged:false,critical:false,door:2,lock:2,landed:false,lights:true,assists:[true,true,true,false,true,true],spooled:true,
  crew:{task:{title:'补给运输',description:'把剩余两箱补给送到空间站货运中心。',done:2,total:4},vitals:[.97,.98,.72,.65],temp:36.7,heart:78,pressure:1.01,gravity:1,outside:21.2,air:true,radiation:0,movement:3,role:1}};
 setScene(0);
 document.querySelectorAll('[data-pane]').forEach(el=>el.onclick=()=>choose(el.dataset.pane));
 $('ann').onclick=()=>choose(pane==='log'?'status':'log');
 $('mission').addEventListener('click',e=>{
  const tab=e.target.closest('[data-journal]');
  if(tab){
   journalTab=tab.dataset.journal;
   walkPanel(frameView);
   const list=$('mission').querySelector('article');
   if(list)list.scrollTop=0;
   return
  }
  if(e.target.closest('#taskBack')&&pane==='task'){
   const deck=taskFromDeck;
   choose(taskReturn);
   if(deck)$('takeDeck').click()
  }
 });
 initTactics();
 const panes=['status','flight','task','log'];
 for(const node of [$('mid'),$('craft'),$('mission')]){
  let start;
  node.addEventListener('pointerdown',e=>{if(e.target.closest('button')||(node.id==='mission'&&pane!=='task'))return;start=[e.clientX,e.clientY]});
  node.addEventListener('pointercancel',()=>start=null);
  node.addEventListener('pointerup',e=>{
    if(!start)return;
    const dx=e.clientX-start[0],dy=e.clientY-start[1];start=null;
    if(Math.abs(dx)<48||Math.abs(dx)<1.5*Math.abs(dy))return;
    const n=dx>0?-1:1;
    if(node.id==='mid')change(n);else choose(panes[(panes.indexOf(pane)+n+panes.length)%panes.length]);
  })
 }
 $('alternate').addEventListener('click',e=>{
   const view=e.target.closest('button[data-log-view]');
   if(view){logPage=view.dataset.logView;drawAlternate(frameView)}
   if(e.target.closest('#clearLog')){events.length=0;drawAlternate(frameView)}
 });
}
function choose(next){
 if(next==='hull'||next==='crew')next='status';
 if(next==='squad'&&!globalThis.XQTeam)return;
 if(next==='task'&&pane!=='task'){
  journalTab='now';
  taskReturn=pane;
  taskFromDeck=!$('cockpit').hidden&&pane!=='flight'
 }
 pane=next;
 cockpitUI.navigate(next);
 drawAlternate(frameView)
}
function diagnostics(d){
 const issues=new Map();
 for(let [i,v] of (d.systems||[]).entries()){
  if(!isAlarm(i,v))continue;
  const name=i<7?systems[i]:alarms[i-7]?.[0];
  if(name)issues.set(name,v>=5?2:1)
 }
 const hit=hitLight(d);
 if(hit>=3&&hit<=6)issues.set('受击',hit>=5?2:1);
 if(d.fit?.alert)issues.set('武器配置不符',1);
 if(d.critical)issues.set('加力储备过低',1);
 return issues
}
function logWarnings(d,context){
 const issues=diagnostics(d),now=Date.now();
 const id=(demo?'demo':'live')+'|'+(d.model||d.ship||context);
 if(lastDemo!==demo){
  logPage='now';
  if(demo)liveArchive=events.slice();
  events.splice(0,events.length,...(demo?[]:liveArchive));lastDemo=demo
 }
 if(id!==recordKey){currentWarnings.clear();recordKey=id}
 const add=(label,severity)=>events.unshift({label,severity,stamp:new Date(now).toISOString().slice(11,19)});
 for(const [name,level] of issues)if(currentWarnings.get(name)!==level)add(name,level);
 if(d.ship)for(const name of currentWarnings.keys())if(!issues.has(name))add(name,0);
 currentWarnings=issues;events.splice(48);
 const hot=[...issues].sort((a,b)=>b[1]-a[1]);
 const list=hot.filter(([name])=>name!=='受击').map(([name,level])=>name+(alarms.some(a=>a[0]===name)?'警报':name.includes('储备')||name==='武器配置不符'?'':level===2?' · 严重':' · 轻微'));
 const state=hot.length?(hot[0][1]===2?'bad':'warn'):'';
 let badge=document.querySelector('[data-pane="log"]');badge.className=state;
 const alertText='告警'+(hot.length?' '+hot.length:'');if(badge.textContent!==alertText)badge.textContent=alertText;
 return {list,state,hit:issues.has('受击')};
}
// 载具帧优先。只切换状态页内容，任务、告警和飞行页保留用户的选择。
function onFoot(d){
 return !d.ship&&d.status==='CONNECTED'&&d.game===3&&[1,2].includes(d.crew?.movement)
}
function instruments(d,msg){
 frameView=d;
 const foot=onFoot(d);
 const context=foot?'foot':d.ship?'ship':'wait';
 navigateOps(d);
 $('scene').hidden=!demo;
 if(demo)put('live',['演示 · 短剑','演示 · F8C','演示 · 受损','演示 · 步行'][scenario]);
 else if(foot)put('live',d.crew.movement===2?'舱外活动':'步行中');
 put('localFPS',fix(d.fps,1,' FPS'));
 const fitWarn=!!(d.fit?.alert||d.fit?.cover?.check);
 $('bookOpen').classList.toggle('warn',fitWarn);
 put('bookOpen',fitWarn?'档案 !':'档案');
 const alertsNow=logWarnings(d,context);
 const impact=[...(d.field?.alerts||[])];
 if(d.field?.navdata?.result&&d.ship)impact.push(d.field.navdata.result);
 if(alertsNow.hit)impact.push(d.systems?.[7]>=3&&d.systems[7]<=6?'受击警报':'刚刚受击');
 if(d.recent?.hp)impact.push('船体下降');
 if(d.recent?.shield)impact.push('护盾下降');
 const note=[...impact,...alertsNow.list].join('　')||(d.ship?(d.systems?.some(x=>x>0)?'当前无系统警报':'未提供故障通告'):foot?'人员遥测在线':msg);
 put('ann',(demo?'演示 · ':'')+note+(d.safe?'　·　停火区':''));
 $('ann').className=alertsNow.state||(impact.some(n=>!n.startsWith('抵达')&&!n.startsWith('航行结束'))?'warn':'');
 if(!demo)sampleFlightSpeed(d,d.speed);
 drawAlternate(d)
}
function caption(title,text){return '<div class="cap"><strong>'+esc(title)+'</strong><span>'+esc(text)+'</span></div>'}
function cell(label,value,style='',tone=''){return '<div class="value '+style+'"><small>'+esc(label)+'</small><b'+toneAttr(tone)+'>'+esc(value??'—')+'</b></div>'}
// Use the same palette for the ship and crew. Completion and output are not reserves.
function toneAttr(tone){return tone?' style="color:'+tone+'"':''}
const mutedTone='#90aab5';
function heartBand(bpm){
 if(!good(bpm)||bpm<0||bpm>400)return {tone:mutedTone,label:''};
 const n=Math.round(bpm);
 if(!n)return {tone:'#ff5c69',label:'零值'};
 if(n<=60)return {tone:'#61baff',label:'舒缓'};
 if(n<100)return {tone:'#79c8ff',label:'平稳'};
 if(n<130)return {tone:'#ffca5c',label:'加快'};
 if(n<160)return {tone:'#ffa349',label:'高频'};
 return {tone:'#ff5c69',label:'极高'}
}
function countTone(n,low,warn){
 if(!good(n)||n<0)return mutedTone;
 return n<=low?'#ff5c69':n<=warn?'#ffca5c':'#79c8ff'
}
// A live S10 Destroyer can fire with ready_to_fire unset. Report only
// the power signal; neither charge level nor cooldown is in WeaponState.
const isDestroyer=w=>/^(?:entityclassdefinition\.)?klwe_massdriver_s10(?:_\d{8,})?$/i.test(String(w?.name||'').trim());
const driverNote='支持直射和蓄力发射。供电状态无法判断能否开火，蓄力和冷却请看游戏内指示。';
function gunPower(w){
 return w.on===true?'已供电':w.on===false?'已关闭':'供电未知'
}
function gunSummary(guns){
 if(!guns?.length)return {label:'武器就绪',value:'—',row:'—'};
 const power=guns.some(isDestroyer);
 const single=power&&guns.length===1;
 const n=guns.filter(w=>power?w.on===true:w.ready).length;
 const count=power&&guns.some(w=>typeof w.on!=='boolean')?'—':n+' / '+guns.length;
 return {label:single?'S10 主炮':power?'武器供电':'武器就绪',
  value:single?gunPower(guns[0]):count,
  row:single?gunPower(guns[0]):count.replaceAll(' ','')+(power?' 供电':' 就绪'),
  note:power?driverNote:'遥测就绪标志 '+count}
}
function readyTone(weapons){
 if(weapons?.some(isDestroyer))return weapons.every(w=>w.on===true)?'#91e7ff':mutedTone;
 return vitalColor(weapons?.length?weapons.filter(w=>w.ready).length/weapons.length:null)
}
function percentTone(n){return vitalColor(good(n)?n/100:null)}
const reserveStops=[[0,255,75,92],[.24,255,92,105],[.38,255,175,83],[.55,255,202,92],[.62,94,179,249],[.95,121,201,255],[1,158,219,255]];
function reserveRGB(value){
 if(!good(value))return [144,170,181];
 const v=clip(value),i=reserveStops.findIndex(p=>p[0]>=v);
 const a=reserveStops[Math.max(0,i-1)],b=reserveStops[i],t=i?(v-a[0])/(b[0]-a[0]):0;
 return [1,2,3].map(k=>Math.round(a[k]+t*(b[k]-a[k])))
}
function vitalColor(value){
 return 'rgb('+reserveRGB(value).join(',')+')'
}
function asGauge(name,v,color,vital=false){
 let bar=good(v)?Math.round(clip(v)*1000)/10:0;
 return '<div class="life"><div class="row">'+esc(name)+'<b'+(vital?' style="color:'+color+'"':'')+'>'+pct(v)+'</b></div><div class="bar"><i style="width:'+bar+'%;background:'+color+'"></i></div></div>'
}
// Sample across pages, but never connect different ships or bridge a telemetry gap.
function sampleFlightSpeed(d,speed){
 const id=(demo?'demo'+scenario:'live')+'|'+(d?.model||d?.ship||'');
 const now=performance.now();
 if(seriesEpoch!==id||!good(speed)||now-sampled>2300){
  series.length=0;seriesEpoch=id;sampled=0
 }
 if(!good(speed)||series.length&&now-sampled<250)return;
 sampled=now;series.push([now,speed]);
 while(series.length&&now-series[0][0]>30000)series.shift()
}
let logPage='now';
function paintLog(el,d){
 if(!$('bxWarnings')){
  el.innerHTML='<div class="cap"><strong>告警中心</strong><span>UTC</span><button id="clearLog" title="只清除本窗口的告警记录">清空记录</button></div>'+
   '<div id="bxWarnings" role="group" aria-label="查看告警"><button data-log-view="now">当前 <b id="bxNow"></b></button><button data-log-view="events">记录 <b id="bxEvents"></b></button></div>'+
   '<div class="history" tabindex="0" aria-label="告警明细"></div><div class="kv report">'+
   ['帧耗时','显卡耗时','丢包率'].map((n,i)=>'<div class="value"><small>'+n+'</small><b id="bxMetric'+i+'">—</b></div>').join('')+'</div>';
 }
 const active=logPage==='now',rows=active?[...currentWarnings.entries()].sort((a,b)=>b[1]-a[1]).map(([label,severity])=>({label,severity})):events;
 put('bxNow',String(currentWarnings.size));put('bxEvents',String(events.length));
 put('bxMetric0',fix(d.frameMs,1,' ms'));put('bxMetric1',fix(d.gpu,1,' ms'));put('bxMetric2',fix(d.loss,1,'%'));
 $('clearLog').disabled=events.length===0;
 const html=rows.map(e=>'<div class="evt" data-level="'+e.severity+'">'+(e.stamp?'<time>'+e.stamp+'</time>':'')+'<span>'+esc(e.label)+'</span><b class="'+['','warn','bad'][e.severity]+'">'+['解除','提示','严重'][e.severity]+'</b></div>').join('');
 const quiet=!active?'本窗口暂无记录':d.status!=='CONNECTED'?'等待遥测连接':!d.ship&&!onFoot(d)?'等待载具或人员遥测':'当前无告警';
 const htmlRows=html||'<div class="quiet">'+ico(active?'shield':'replay')+'<strong>'+quiet+'</strong></div>';
 const key=logPage+htmlRows;
 if(key===lastGraphic)return;
 const list=el.querySelector('.history');
 const old=el.dataset.logView===logPage?list.scrollTop:0;
 lastGraphic=key;el.dataset.type=pane;el.dataset.logView=logPage;
 for(const n of $('bxWarnings').children)n.setAttribute('aria-pressed',String(n.dataset.logView===logPage));
 list.innerHTML=htmlRows;list.scrollTop=old
}
// Some localized objectives arrive with unexpanded format tokens. The SDK's
// completed/total counts refer to objectives, never the parameters of their text.
function missionText(text){
 // Check the previous character in the callback. A lookbehind literal prevents
 // the entire instrument script from parsing on iPadOS versions before 16.4.
 return text.replace(/%(?:\d+\$)?(?:l{0,2}[sdiu]|S)(?![A-Za-z0-9_])/g,
  (match,offset)=>text[offset-1]==='%'?match:'—')
}
let journalTab='now';
function journalNav(j){
 if(!j)return '';
 return '<div class="journalNav" role="group" aria-label="任务和战斗">'+
  [['now','当前目标'],['timeline','任务动态'],['combat','战斗记录']].map(([key,title])=>
  '<button data-journal="'+key+'" aria-pressed="'+(journalTab===key)+'">'+title+'</button>').join('')+'</div>'
}
function journalList(j,back){
 const fight=journalTab==='combat',rows=(fight?j.battles:j.events)||[];
 const heading=fight?'战斗记录':'任务动态';
 const state=j.state==='已连接'?'本次游戏 · 本地时间':j.state;
 const stats=fight&&j.battles?'<div class="sortie">'+
  [['本人击毁',j.identified?j.mine:'—'],['碰撞损毁',j.crashes],['记录总数',j.total]].map(([k,v])=>
   '<div>'+k+'<b>'+esc(String(v))+'</b></div>').join('')+'</div>':'';
 const empty=j.state==='已连接'||j.state==='演示记录'?(fight?'本次游戏还没有飞船摧毁记录':'等待合约、目标或奖励通知'):
  j.state==='正在同步'?'正在读取本次记录':'可在电脑端「连接代码」中选择 LIVE 下的 Game.log';
 const body=rows.map(([stamp,a,b,owner])=>{
  const label=fight?owner||b:a;
  const tone=/击毁|合约完成|获得奖励/.test(label)?'success':/碰撞|己方|失败|放弃/.test(label)?'caution':'';
  const main=fight?a+(owner==='己方载具'?' · '+b:''):b;
  return '<div class="logRow '+tone+'"><time>'+esc(stamp)+'</time><b>'+esc(label)+'</b><span>'+esc(main)+'</span></div>'
 }).join('');
 return '<div class="cap"><strong>'+heading+'</strong><span>'+esc(state)+'</span>'+back+'</div>'+
  journalNav(j)+stats+'<article class="logRows">'+(body||'<p>'+empty+'</p>')+
  (fight&&rows.length?'<div class="logTip">'+(j.identified?'仅统计本人战斗击毁，碰撞不计入。':'暂未确认角色，个人战绩待定。')+'</div>':'')+'</article>'
}
function missionCard(d,expanded){
 const t=d.crew?.task,waiting=d.status!=='CONNECTED'||!d.crew;
 const progress=t?.total?t.done+'/'+t.total:'—';
 const title=waiting?'等待任务遥测':!t?'暂无追踪任务':t.pending?'正在同步任务':t.title||'已追踪任务';
 const objective=waiting?'等待游戏传回角色信息。':!t?'在游戏内选择追踪任务后，这里会显示任务目标和进度。':
  t.pending?'等待游戏发送当前任务详情。':t.description||'等待下一步目标';
 const shownTitle=missionText(title),shownGoal=missionText(objective);
 const missing=shownGoal!==objective||shownTitle!==title;
 const note=missing?(shownGoal!==objective&&/波次/.test(objective)?
  '游戏未传回波次数，请在游戏内查看。':'部分任务信息未传回，请在游戏内查看。'):'';
 const dest=taskFromDeck?'操控台':({status:'状态',flight:'飞行',qt:'量子',log:'告警'}[taskReturn]||'仪表');
 const back=expanded?'<button id="taskBack">‹ 返回'+dest+'</button>':'';
 const j=d.journal;
 if(!j)journalTab='now';
 if(journalTab!=='now')return journalList(j,back);
 const norm=s=>s.replace(/\s+/g,'').toLowerCase();
 const matches=(j?.active||[]).filter(([name])=>t?.title&&norm(name)===norm(t.title));
 const supplement=matches.length===1&&matches[0][1]&&(!t.description||missing)?matches[0][1]:'';
 const lastNotice=!t&&j?.events?.[0];
 const extra=supplement?'<div class="logGoal">日志目标 · '+esc(supplement)+'</div>':
  lastNotice?'<div class="logGoal">最近通知 · '+esc(lastNotice[1])+'　'+esc(lastNotice[2])+'</div>':'';
 return '<div class="cap"><strong>追踪任务</strong><span>'+(t?.total?'已完成目标 ':'')+esc(progress)+'</span>'+back+'</div>'+journalNav(j)+
  '<article>'+(expanded?objectiveRing(t):'')+'<h2>'+esc(shownTitle)+'</h2><small>当前目标</small><p>'+esc(shownGoal)+'</p>'+extra+
  (note?'<div class="missionNote">'+ico('alert')+'<span>'+esc(note)+'</span></div>':'')+
  (expanded&&t?missionNotices(j):'')+'</article>'+
  (expanded?objectiveCount(t):asGauge('目标完成率',t?.total?t.done/t.total:null,'#59b5ff'))
}
function missionNotices(j){
 // Game.log can contain other contracts. Keep the feed separate from the tracked objective.
 if(!j?.events?.length)return '';
 return '<section class="bxNotices"><div><b>最近任务动态</b><button data-journal="timeline">全部动态 ›</button></div>'+
  j.events.slice(0,2).map(([stamp,label,body])=>'<div class="bxNotice"><time>'+esc(stamp)+'</time><strong>'+
   esc(label)+'</strong><span>'+esc(body)+'</span></div>').join('')+'</section>'
}
function objectiveCount(t){
 const done=t?.done,total=t?.total;
 if(!Number.isInteger(total)||!Number.isInteger(done)||done<0||total<=0||done>total)return '';
 // The game returns counts, not the order or names of the completed objectives.
 const slots=total<=24?Array.from({length:total},(_,i)=>i<done?'<i class="done"></i>':'<i></i>').join(''):
  '<i><u style="width:'+(100*done/total)+'%"></u></i>';
 return '<div class="bxCount"><span>已完成 <b>'+done+'</b></span><div aria-hidden="true">'+slots+
  '</div><span>剩余 <b>'+(total-done)+'</b></span></div>'
}
function objectiveRing(task){
 const done=task?.done,total=task?.total,known=Number.isFinite(done)&&Number.isFinite(total)&&total>0&&done>=0;
 const value=known?Math.round(clip(done/total)*100):0;
 if(!known)return '<div class="bxObjective waiting" aria-hidden="true">'+ico('journal')+'</div>';
 return '<div class="bxObjective" aria-label="完成 '+value+'%">'+
  '<svg viewBox="-64 -64 128 128" aria-hidden="true"><g fill="none" transform="rotate(-90)">'+
  '<circle r="59" stroke="currentColor" stroke-width="3" stroke-dasharray="1.2 3.43" opacity=".55"/>'+
  '<circle r="49" stroke="#243e4a" stroke-width="6"/><circle r="49" pathLength="100" stroke="currentColor" stroke-width="6" stroke-dasharray="'+value+' 100"/></g></svg>'+
  '<strong>'+value+'<small>%</small></strong><span>目标进度</span></div>'
}
function walkPanel(d){
 const expanded=pane==='task';
 const walk=onFoot(d)&&(expanded||pane==='log');
 document.body.classList.toggle('walking',walk);
 document.body.classList.toggle('taskView',expanded);
 for(const id of ['outside','portable'])$(id).hidden=!walk;
 const set=(el,html)=>{if(el._value!==html){el.innerHTML=html;el._value=html}};
 $('mission').hidden=!walk&&!expanded;
 if(walk||expanded){
  const card=$('mission'),old=card.querySelector('article')?.scrollTop||0;
  set(card,missionCard(d,expanded));
  if(old&&card.querySelector('article'))card.querySelector('article').scrollTop=old
 }
 else if($('mission')._value)set($('mission'),'');
 if(!walk)return;
 const v=d.crew;
 const val=v.air==null?'未报告':v.air?'可呼吸':'不可呼吸';
 set($('outside'),caption('环境读数',v.movement===2?'EVA':'步行')+
  '<div class="envBlock '+(v.air===false?'bad':'')+'">'+ico('noise')+'<strong>'+val+'</strong><small>环境空气</small></div>'+
  [['环境温度',fix(v.outside,1,' °C')],['重力',fix(v.gravity,2,' G')],['气压',fix(v.pressure,2,' atm')],['辐射速率',fix(v.radiation,3)],['停火区',d.safe==null?'—':d.safe?'是':'否']].map(([label,value])=>'<div class="row"><span>'+label+'</span><b>'+esc(value)+'</b></div>').join(''));
 set($('portable'),cell('本机帧耗时',fix(d.frameMs,1,' ms'))+cell('显卡耗时',fix(d.gpu,1,' ms'))+cell('丢包率',fix(d.loss,1,'%'))+cell('区域状态',d.safe==null?'—':d.safe?'停火区':'非停火区'));
}
function drawAlternate(d){
 walkPanel(d);
 drawOps(d);
 document.querySelectorAll('[data-pane]').forEach(n=>n.setAttribute('aria-pressed',String(n.dataset.pane===pane&&(pane==='flight'||$('cockpit').hidden))));
 if($('console').dataset.focusView!==pane)$('console').dataset.focusView=pane;
 const team=pane==='squad';
 $('sqPanel').hidden=!team;
 globalThis.XQTeam?.update(team&&!$('console').classList.contains('inDeck'),demo,d);
 if(pane==='flight')cockpitUI.refreshFlight(d);
 const el=$('alternate');el.hidden=pane!=='log';
 if(el.hidden){lastGraphic='';return}
 paintLog(el,d);
}
