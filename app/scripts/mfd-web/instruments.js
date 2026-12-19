'use strict';
// Local instrument views. No actions, persistence of game data or network access.
let pane='hull',scenario=0,baseDemo,previousContext,recordKey='',currentWarnings=new Map();
const events=[],series=[];
let liveArchive=[];
let taskReturn='hull',taskFromDeck=false;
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
 if(n===1)Object.assign(sample,{ship:'F8C Lightning',maker:'ANVIL AEROSPACE',model:'',art:'f8c.svg',faces:[1],hp:1,shield:1,boost:1,decoy:48,noise:5,speed:0,g:1,systems:[1,4,1,1,2,2,1,2,2,2],place:'尼克斯 · 人民服务空间站',law:'人民联盟',weapons:Array.from({length:6},(_,i)=>({name:'武器 '+(i+1),ready:true,on:true}))});
 if(n===2)Object.assign(sample,{shield:.43,faces:[.12,.74],speed:362,boost:.08,critical:true,hp:.59,vs:-38,gear:3,systems:[3,1,5,5,1,2,1,3,5,3],server:12.2,ping:158});
 if(n===3){
  for(const k of Object.keys(sample))delete sample[k];
  Object.assign(sample,{status:'CONNECTED',game:3,hz:20,fps:83,server:27.1,ping:42,loss:0,frameMs:12.1,gpu:10.6,place:'微科星 · 新巴贝奇',safe:true,law:'微科公司',crew:{...baseDemo.crew,role:0,movement:1,outside:-12.6,heart:92,task:{title:'物资配送',description:'前往新巴贝奇的配送终端，交付最后一箱医疗物资。',done:2,total:3}}});
 }
 pane=n===3?'crew':'hull';tab=0;previousContext=null;
}
function initInstruments(){
 // Certain touch displays send a valid pointer release without a click after swiping.
 const touches=new Map();
 document.addEventListener('pointerdown',e=>{
  const target=e.target.closest('button');
  if(target&&e.pointerType==='touch'&&e.isPrimary)touches.set(e.pointerId,{target,x:e.clientX,y:e.clientY});
 },true);
 document.addEventListener('pointercancel',e=>touches.delete(e.pointerId),true);
 document.addEventListener('pointerup',e=>{
  const tap=touches.get(e.pointerId);touches.delete(e.pointerId);
  if(tap&&Math.hypot(tap.x-e.clientX,tap.y-e.clientY)<18&&tap.target===document.elementFromPoint(e.clientX,e.clientY)?.closest('button')){
    tap.target.click();
  }
 },true);
 document.addEventListener('click',e=>{
  if(e.isTrusted&&e.target.closest('button')&&(e.pointerType==='touch'||e.sourceCapabilities?.firesTouchEvents)){
    e.preventDefault();e.stopImmediatePropagation();
  }
 },true);
 baseDemo={...sample,art:'fighter.svg',game:3,fps:76.2,loss:0,frameMs:13.1,gpu:10.2,peak:5.4,thrust:.63,density:.87,engaged:false,critical:false,door:2,lock:2,landed:false,lights:true,assists:[true,true,true,false,true,true],spooled:true,
  crew:{task:{title:'补给运输',description:'把剩余两箱补给送到空间站货运中心。',done:2,total:4},vitals:[.97,.98,.72,.65],temp:36.7,heart:78,pressure:1.01,gravity:1,outside:21.2,air:true,radiation:0,movement:3,role:1}};
 setScene(0);
 document.querySelectorAll('[data-pane]').forEach(el=>el.onclick=()=>choose(el.dataset.pane));
 $('ann').onclick=()=>choose(pane==='log'?(frameView.ship?'hull':frameView.crew?'crew':'hull'):'log');
 $('mission').addEventListener('click',e=>{
  if(e.target.closest('#taskBack')&&pane==='task'){
   const deck=taskFromDeck;
   choose(taskReturn);
   if(deck)$('takeDeck').click()
  }
 });
 const panes=['hull','flight','crew','task','log'];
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
   if(e.target.closest('#clearLog')){events.length=0;drawAlternate(frameView)}
 });
}
function choose(next){
 if(next==='task'&&pane!=='task'){
  taskReturn=pane;
  taskFromDeck=!$('cockpit').hidden
 }
 pane=next;drawAlternate(frameView)
}
function diagnostics(d){
 const issues=new Map();
 for(let [i,v] of (d.systems||[]).entries()){
  if(v<3||v>6)continue;
  const name=i<7?systems[i]:alarms[i-7]?.[0];
  if(name)issues.set(name,v>=5?2:1)
 }
 const hit=hitLight(d);
 if(hit>=3&&hit<=6)issues.set('受击',hit>=5?2:1);
 if(d.critical)issues.set('加力储备过低',1);
 return issues
}
function logWarnings(d,context){
 const issues=diagnostics(d),now=Date.now();
 const id=(demo?'demo':'live')+'|'+(d.model||d.ship||context);
 if(lastDemo!==demo){
  if(demo)liveArchive=events.slice();
  events.splice(0,events.length,...(demo?[]:liveArchive));lastDemo=demo
 }
 if(id!==recordKey){currentWarnings.clear();recordKey=id}
 const add=(label,severity)=>events.unshift({label,severity,stamp:new Date(now).toISOString().slice(11,19)});
 for(const [name,level] of issues)if(currentWarnings.get(name)!==level)add(name,level);
 if(d.ship)for(const name of currentWarnings.keys())if(!issues.has(name))add(name,0);
 currentWarnings=issues;events.splice(48);
 const hot=[...issues].sort((a,b)=>b[1]-a[1]);
 const list=hot.filter(([name])=>name!=='受击').map(([name,level])=>name+(alarms.some(a=>a[0]===name)?'警报':name.includes('储备')?'':level===2?' · 严重':' · 轻微'));
 const state=hot.length?(hot[0][1]===2?'bad':'warn'):'';
 let badge=document.querySelector('[data-pane="log"]');badge.className=state;
 badge.textContent='告警'+(hot.length?' '+hot.length:'');
 return {list,state,hit:issues.has('受击')};
}
function instruments(d,msg){
 frameView=d;
 const foot=!d.ship&&d.game===3&&[1,2].includes(d.crew?.movement);
 const context=foot?'foot':d.ship?'ship':'wait';
 if(previousContext!==context){
  if(pane==='task'){
   if(foot)taskReturn='crew';
   else if(previousContext==='foot'||context==='wait')taskReturn='hull'
  }else if(foot)pane='crew';
  else if(context==='ship'&&previousContext==='foot')pane='hull';
  else if(context==='wait'&&pane!=='log')pane='hull';
  previousContext=context;
 }
 $('scene').hidden=!demo;
 if(demo)put('live',['演示 · 短剑','演示 · F8C','演示 · 受损','演示 · 步行'][scenario]);
 else if(foot)put('live',d.crew.movement===2?'舱外活动':'步行中');
 put('localFPS',fix(d.fps,1,' FPS'));
 const alertsNow=logWarnings(d,context);
 const impact=[];
 if(alertsNow.hit)impact.push(d.systems?.[7]>=3&&d.systems[7]<=6?'受击警报':'刚刚受击');
 if(d.recent?.hp)impact.push('船体下降');
 if(d.recent?.shield)impact.push('护盾下降');
 const note=[...impact,...alertsNow.list].join('　')||(d.ship?(d.systems?.some(x=>x>0)?'当前无系统警报':'未提供故障通告'):foot?'人员遥测在线':msg);
 put('ann',(demo?'演示 · ':'')+note+(d.safe?'　·　停火区':''));
 $('ann').className=alertsNow.state||(impact.length?'warn':'');
 const id=(demo?'demo'+scenario:'live')+'|'+(d.model||d.ship||'');
 if(seriesEpoch!==id||!good(d.speed)){series.length=0;seriesEpoch=id;sampled=0}
 let now=performance.now();
 if(good(d.speed)&&now-sampled>=250){
  sampled=now;series.push([now,d.speed]);
  while(series.length&&now-series[0][0]>30000)series.shift();
 }
 drawAlternate(d)
}
function caption(title,text){return '<div class="cap"><strong>'+esc(title)+'</strong><span>'+esc(text)+'</span></div>'}
function cell(label,value,style=''){return '<div class="value '+style+'"><small>'+esc(label)+'</small><b>'+esc(value??'—')+'</b></div>'}
function asGauge(name,v,color){
 let bar=good(v)?Math.round(clip(v)*1000)/10:0;
 return '<div class="life"><div class="row">'+esc(name)+'<b>'+pct(v)+'</b></div><div class="bar"><i style="width:'+bar+'%;background:'+color+'"></i></div></div>'
}
function person(d){
 const a=d.crew||{},v=a.vitals||[],state=['','驾驶员','炮手','舰员'][a.role]||['未报告','地面步行','舱外活动','在座'][a.movement]||'等待遥测';
 const info=a.air==null?'未知':a.air?'可呼吸':'不可呼吸';
 return caption('人员状态',state)+'<div class="vitals">'+['生命值','血氧','饱食度','水分'].map((n,i)=>asGauge(n,v[i],['#6beacc','#8addfb','#ffd798','#aeaffe'][i])).join('')+'</div><div class="kv">'+
 cell('心率',fix(a.heart,0,' bpm'))+cell('核心体温',fix(a.temp,1,' °C'))+cell('环境温度',fix(a.outside,1,' °C'))+
 cell('重力',fix(a.gravity,2,' G'))+cell('气压',fix(a.pressure,2,' atm'))+cell('环境空气',info,a.air===false?'bad':'')+'</div>'
}
function pathPoints(arr,scale){
 if(!arr.length)return '';
 const t=arr.at(-1)[0],x=v=>(598-(t-v[0])*.0198).toFixed(2),y=v=>(145-v[1]/scale*133).toFixed(2);
 return arr.map(p=>x(p)+','+y(p)).join(' ')
}
function flight(d){
 const top=Math.max(50,Math.ceil(Math.max(0,...series.map(a=>a[1]))/50)*50);
 const pts=pathPoints(series,top);
 const h=good(d.head)?(Math.round(d.head)%360+360)%360:null;
 const tape=Array.from({length:9},(_,i)=>{
   let angle=h==null?null:((Math.floor(h/15)+i-4)*15+360)%360;
   return '<span style="left:'+((i-4-(h%15)/15)*14+50)+'%">'+(angle==null?'·':({0:'北',90:'东',180:'南',270:'西'})[angle]||angle)+'</span>'
 }).join('');
 return caption('航向',fix(h,0,'°'))+'<div class="tape">'+tape+'</div>'+
 '<div class="kv flightkv">'+cell('垂直速度',fix(d.vs,1,' m/s'))+cell('雷达离地',fix(d.radar,0,' m'))+cell('海拔',fix(d.alt,0,' m'))+cell('峰值过载',fix(d.peak,1,' G'))+cell('加力输出',pct(d.thrust))+cell('大气密度',fix(d.density,2,' kg/m³'))+'</div>'+
 caption('航速 · 最近 30 秒',fix(d.speed,0,' m/s'))+
 '<div class="plot"><span>'+top+'</span><svg viewBox="0 0 600 150" preserveAspectRatio="none"><path d="M0 45H600M0 95H600M0 145H600M150 0V150M300 0V150M450 0V150" stroke="#305460" stroke-dasharray="5 7" fill="none"/><polyline points="'+pts+'" stroke="#68f4ce" stroke-width="3" fill="none"/></svg></div>'
}
function report(d){
 const lines=events.map(e=>'<div class="evt"><time>'+e.stamp+'</time><span>'+esc(e.label)+'</span><b class="'+['','warn','bad'][e.severity]+'">'+['解除','提示','严重'][e.severity]+'</b></div>').join('');
 return '<div class="cap"><strong>告警记录</strong><span>UTC · 本次窗口</span><button id="clearLog">清空</button></div><div class="history">'+(lines||'<div class="quiet">暂无记录</div>')+'</div><div class="kv report">'+cell('帧耗时',fix(d.frameMs,1,' ms'))+cell('显卡耗时',fix(d.gpu,1,' ms'))+cell('丢包率',fix(d.loss,1,'%'))+'</div>'
}
// Some localized objectives arrive with unexpanded format tokens. The SDK's
// completed/total counts refer to objectives, never the parameters of their text.
function missionText(text){
 return text.replace(/(?<!%)%(?:\d+\$)?(?:l{0,2}[sdiu]|S)(?![A-Za-z0-9_])/g,'—')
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
 const dest=taskFromDeck?'操控台':({hull:'舰况',crew:'人员',flight:'飞行',log:'告警'}[taskReturn]||'仪表');
 const back=expanded?'<button id="taskBack">‹ 返回'+dest+'</button>':'';
 return '<div class="cap"><strong>追踪任务</strong><span>'+(t?.total?'已完成目标 ':'')+esc(progress)+'</span>'+back+'</div>'+
  '<article><h2>'+esc(shownTitle)+'</h2><small>当前目标</small><p>'+esc(shownGoal)+'</p>'+
  (note?'<div class="missionNote">'+ico('alert')+'<span>'+esc(note)+'</span></div>':'')+'</article>'+
  asGauge('目标完成率',t?.total?t.done/t.total:null,'#60ebc5')
}
function walkPanel(d){
 const expanded=pane==='task';
 const walk=!d.ship&&d.game===3&&[1,2].includes(d.crew?.movement)&&(expanded||['crew','log'].includes(pane));
 document.body.classList.toggle('walking',walk);
 document.body.classList.toggle('taskView',expanded);
 for(const id of ['outside','portable'])$(id).hidden=!walk;
 const set=(el,html)=>{if(el._value!==html){el.innerHTML=html;el._value=html}};
 $('mission').hidden=!walk&&!expanded;
 if(walk||expanded)set($('mission'),missionCard(d,expanded));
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
 document.querySelectorAll('[data-pane]').forEach(n=>n.setAttribute('aria-pressed',String(n.dataset.pane===pane)));
 const el=$('alternate');el.hidden=pane==='hull'||pane==='task';
 if(el.hidden){lastGraphic='';return}
 const html=pane==='log'?report(d):pane==='flight'?flight(d):person(d);
 if(html===lastGraphic)return;
 const old=el.querySelector('.history')?.scrollTop||0;
 lastGraphic=html;el.dataset.type=pane;el.innerHTML=html;
 if(old&&pane==='log')el.querySelector('.history').scrollTop=old;
}
