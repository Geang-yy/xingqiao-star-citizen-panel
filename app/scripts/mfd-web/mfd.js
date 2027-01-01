'use strict';
const $=id=>document.getElementById(id),put=(id,v)=>{let t=v??'—';if($(id).textContent!==String(t))$(id).textContent=t};
const iconPaths={
mark:'M3 9V4h5M16 4h5v5M3 15v5h5M21 15v5h-5M12 7l5 5-5 5-5-5z',
route:'M12 3 21 21 12 17 3 21 12 3ZM12 9v6',
status:'M2 12h5l3-8 4 16 3-8h5',
squad:'M14 7.5a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM2.5 21v-2c0-3 2.6-4.7 7.5-4.7s7.5 1.7 7.5 4.7v2M17 4.4a3.4 3.4 0 0 1 0 6.5M18.5 14.3c1.8.6 3 2 3 4.1v1.4',
pilot:'M5 21v-2a7 5 0 0 1 14 0v2M12 3a4.4 4.4 0 1 1 0 8.8 4.4 4.4 0 1 1 0-8.8',
journal:'M8 5H5v16h14V5h-3M9 3h6v4H9ZM9 12h6m-6 4h5',
archive:'M12 7Q8 4 3 5v14q5-1 9 2 4-3 9-2V5q-5-1-9 2v14',
replay:'M3 5v5h5M3 10a9 9 0 1 1 1.4 7M12 7v6l3 2',
bell:'M5 10a7 7 0 1 1 14 0v4l2 3H3l2-3ZM10 20q2 2 4 0',
deck:'M3 3h7v7H3ZM14 3h7v7h-7ZM3 14h7v7H3ZM14 14h7v7h-7Z',
devices:'M11 17H3V4h18v4M9 17v4m-3 0h5m3-10h7v10h-7Z',
sun:'M12 7a5 5 0 1 1 0 10 5 5 0 0 1 0-10M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
expand:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
door:'M5 21V3h14v18M3 21h18M14 12h1',

speed:'M4 19a10 10 0 1 1 16 0M12 13l5-6M5 12h2m5-7v2m5 5h2M10 15a2 2 0 1 0 4 0 2 2 0 1 0-4 0',
power:'M14 2 4 14h7l-1 8 10-13h-7Z',gun:'M4 19V7l2-4 2 4v12zm8 0V7l2-4 2 4v12zM3 15h6m2 0h6m3-11v15',
thr:'M4 13 12 5l8 8M4 20l8-8 8 8',shield:'M12 2 3 5v6q1 7 9 11 8-4 9-11V5ZM12 6v11',
cool:'M12 2v20M3 7l18 10M3 17 21 7M9 4l3 3 3-3M9 20l3-3 3 3',
qt:'M16 3a10 10 0 1 0 5 6M14 7a6 6 0 1 0 3 4M12 12 22 2M19 2h3v3',
radar:'M3 10a9 9 0 1 0 11-7M7 10a5 5 0 1 0 7-3M12 12 5 3',
flare:'M12 1v6m0 10v6M1 12h6m10 0h6M4 4l4 4m8 8 4 4M4 20l4-4m8-8 4-4',
noise:'M2 9q10-11 20 0M5 12q7-8 14 0M8 15q4-5 8 0M11 18h2',
pin:'M12 22S4 14 4 10a8 8 0 1 1 16 0q0 5-8 12zM9 10a3 3 0 1 0 6 0 3 3 0 1 0-6 0',
hull:'M12 2 3 20l9-4 9 4ZM12 6v10',fuel:'M3 21h12M5 20V3h9v17M6 9h7m1 3h1q2 0 2 2v2a2 2 0 0 0 4 0V8l-4-4M19 7v3h2',
diamond:'M12 2 2 12l10 10 10-10ZM13 7l-4 6h5l-3 4',
gear:'M3 3h18M6 3l6 9 6-9m-6 9v7m-5-4h3v6H7zm7 0h3v6h-3z',
link:'M10 8l3-3a4 4 0 1 1 6 6l-3 3m-2 2-3 3a4 4 0 1 1-6-6l3-3m0 6 8-8',
vtol:'M12 17V3M6 9l6-6 6 6M3 20h18',
hit:'M12 2v5m0 10v5M2 12h5m10 0h5M4 12a8 8 0 1 0 16 0 8 8 0 1 0-16 0',
missile:'M10 15 5 14l3-4 3-1q4-6 10-6 0 6-6 10l-1 3-4 3ZM3 21l4-4m8-9 1 1',
alert:'M12 3 1 21h22ZM12 9v5m0 3v.3'
};
const ico=k=>'<svg aria-hidden="true" class="ico" viewBox="0 0 24 24"><path d="'+iconPaths[k]+'"/></svg>';
document.querySelectorAll('[data-logo]').forEach(e=>e.insertAdjacentHTML('afterbegin',ico(e.dataset.logo)));
$('noIcon').innerHTML=ico('radar');
const good=x=>Number.isFinite(x),fix=(v,k=0,s='')=>good(v)?v.toFixed(k)+s:'—',pct=v=>fix(good(v)?v*100:null,0,'%'),clip=v=>Math.max(0,Math.min(1,v||0));
const radarReading=v=>!good(v)||v<=0?'-':v<1?'<1 m':fix(v,0,' m');
const metrics=[['护盾','shield','shield'],['船体','hp','hull'],['氢燃料','h2','fuel'],['量子燃料','qf','diamond']];
$('meters').innerHTML=metrics.map(([name,k,icon])=>'<div class="meter"><div class="row"><span data-logo>'+ico(icon)+name+'</span><b id="'+k+'">—</b></div><div class="bar"><i id="bar-'+k+'"></i></div></div>').join('');
const switches=[['耦合','coupled','link'],['起落架','gear','gear'],['巡航','cruise','speed'],['垂直起降','vtol','vtol']];
$('toggles').innerHTML=switches.map(([name,k,icon])=>'<div><span data-logo>'+ico(icon)+name+'</span><b id="'+k+'"></b></div>').join('');
const alarms=[['受击','hit'],['导弹','missile'],['接近','alert']];
$('alerts').innerHTML=alarms.map(([n,k])=>'<div id="alert-'+k+'">'+ico(k)+n+'</div>').join('');
let ticks='<circle r="278" fill="none" stroke="#46678b"/><circle r="225" fill="none" stroke="#2c5585" stroke-dasharray="2 7"/><path fill="none" stroke="#38628b" stroke-width="1" stroke-dasharray="6 8" d="M0 -225V225M-225 0H225"/>';
for(let i=0;i<120;i++)ticks+='<path stroke="'+(i%5?'#477096':'#c7e5ff')+'" stroke-width="'+(i%5?1:2)+'" transform="rotate('+i*3+')" d="M0 -274v'+(i%5?6:13)+'"/>';
$('ticks').innerHTML=ticks;
const abbr=['前','后','左','右'],angles=[0,180,270,90];
function point(angle,r=244){let a=angle*Math.PI/180;return [Math.sin(a)*r,-Math.cos(a)*r].map(x=>x.toFixed(2)).join(' ')}
function arc(a,b,c,w){return '<path fill="none" stroke="'+c+'" stroke-width="'+w+'" d="M'+point(a)+'A244 244 0 '+(b-a>180?1:0)+' 1 '+point(b)+'"/>'}
let oldFaces='';
function ring(d){
 const a=[1,2,4].includes(d.faces?.length)?d.faces:[d.shield],n=a.length;
 const key=JSON.stringify(a.map(x=>good(x)?Math.round(clip(x)*1000):null));if(key===oldFaces)return;oldFaces=key;
 let html='';
 a.forEach((v,i)=>{
  let center=angles[i],s=center-180/n+1.5,e=center+180/n-1.5,c=vitalColor(v);
  html+=arc(s,e,'#203b59',13);
  if(good(v)&&v>0)html+=arc(s,s+(e-s)*clip(v),c,12);
  if(n>1){
    const tone=c;
    let [x,y]=point(center,246).split(' ');
    html+='<g transform="translate('+x+' '+y+')"><rect x="-42" y="-15" width="84" height="30" rx="3" fill="#0b192c" stroke="'+tone+'" stroke-width="1.4"/><text text-anchor="middle" y="6" font-size="17" font-weight="700" fill="'+tone+'">'+abbr[i]+' '+pct(v)+'</text></g>';
  }
 });
 $('faces').innerHTML=html
}
const statusNames=['—','正常','关闭','轻微','轻微','严重','严重'],levels=['','ok','','warn','warn','bad','bad'];
const systems=['电力','武器','推进器','护盾','冷却','量子引擎','雷达'],glyphs=['power','gun','thr','shield','cool','qt','radar'];
const elect=['发电机','引擎','武器供电','冷却器','生命维持','重力系统','传感器','护盾发生器','护盾发射器'];
const tabs=['系统状态','供电状态','武器状态','量子航行','飞行辅助','舱门灯光'];
const phase=['—','关闭','待机','对准中','航行中','冷却中'];
let tab=0,lastRows='',last={},demo=false,connected=false,markTelemetryAt=-Infinity;
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
function shipCaption(ship,maker){
 const lines=(ship||'').split(/\r?\n/).map(s=>s.trim()).filter(Boolean);
 let name=(lines.find(s=>/[\u3400-\u9fff]/.test(s))||lines[0]||'').replace(/^\d+\s*[-–—]\s*(?=\S)/,'');
 if(maker?.startsWith('铁砧'))name=name.replace(/^铁砧(?:航天)?\s+(?=F8C\b)/i,'');
 return name||'未接入载具';
}
function cooling(d){
 // The COOL lamp and the cooler power switch can disagree. Power does not measure heat removal.
 const lamp=d.systems?.[4]??0, power=d.power?.[3];
 const detail='冷却指示：'+(statusNames[lamp]||'—')+' · 冷却器供电：'+onOff(power);
 if([0,1,2].includes(lamp)){
  if(power===true && lamp!==1)return ['冷却','已供电','ok','cool',detail];
  if(power===false)return ['冷却','未供电','','cool',detail];
 }
 return ['冷却',statusNames[lamp]||'—',levels[lamp],'cool',detail];
}
// Tint measured whole-vehicle health only. Never infer a damaged part from the shield face.
let paintedHealth,paintedPins='',impactSource='',previousHit=false,previousRaw=false,lastPulse=-Infinity;
function paintHull(d){
 const h=d.ship&&good(d.hp)?Math.round(clip(d.hp)*1000)/1000:null;
 $('hullGauge').toggleAttribute('hidden',!d.ship);
 if(paintedHealth===h)return;
 paintedHealth=h;
 const rgb=reserveRGB(h),color='rgb('+rgb.join(',')+')';
 // Recolour luminance, retaining the original drawing's highlights, shading and alpha.
 const rows=rgb.map(c=>[.213,.715,.072].map(v=>(v*c*1.15/255).toFixed(4)).join(' ')+' 0 0');
 $('hullMatrix').setAttribute('values',rows.join(' ')+' 0 0 0 1 0');
 $('ship').style.setProperty('--hullGlow','rgba('+rgb.join(',')+',.29)');
 put('hullPct',pct(h));
 $('hullPct').setAttribute('fill',color);
 $('hullFill').setAttribute('stroke',color);
 $('hullFill').setAttribute('transform','scale('+clip(h)+' 1)');
}
const pinSlots=[[256,-256],[207,-256],[256,-207],[256,256],[207,256],[-256,256],[-207,256]];
// WPN/SHLD minor lamps can result from partial allocation. The feed gives no pip count or fault cause.
function powerHint(i,v){return (i===1||i===3)&&(v===3||v===4)}
function isAlarm(i,v){return v>=3&&v<=6&&!powerHint(i,v)}
const allocationTip='配电未满也会亮灯。请在游戏内查看配电格数。';
function systemPins(d){
 const pins=systems.map((name,i)=>({name,i,level:d.ship?d.systems?.[i]:0}))
  .filter(p=>isAlarm(p.i,p.level)).sort((a,b)=>(b.level>=5)-(a.level>=5));
 const key=pins.map(p=>p.i+'-'+p.level).join(',');
 if(key===paintedPins)return;
 paintedPins=key;
 // The corners form a legend, independent of the ship silhouette.
 $('systemPins').innerHTML=pins.map(({name,i,level},j)=>{
  const label=name+' · '+statusNames[level]+'告警';
  const [x,y]=pinSlots[j];
  return '<g transform="translate('+x+' '+y+')" role="img" aria-label="'+label+'" class="'+levels[level]+'">'+
   '<title>'+label+'</title><rect x="-21" y="-21" width="42" height="42" rx="6" fill="'+(level>=5?'#4b1e26':'#392c1b')+'" stroke="currentColor" stroke-width="1.6"/>'+
   '<path transform="scale(1.35) translate(-12 -12)" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" d="'+iconPaths[glyphs[i]]+'"/></g>'
 }).join('');
}
function impactPulse(d,hit){
 const source=d.ship?[demo?'demo'+scenario:'live',d.model,d.ship].join('|'):'';
 const active=!!source&&hit>=3&&hit<=6,raw=active&&d.systems?.[7]>=3&&d.systems[7]<=6;
 const changed=source!==impactSource,now=performance.now();
 if(changed||!active)$('ship').classList.remove('impactPulse');
 if(active&&(changed||!previousHit||(raw&&!previousRaw))&&(changed||now-lastPulse>=1000)){
  $('ship').classList.add('impactPulse');lastPulse=now;
 }
 impactSource=source;previousHit=active;previousRaw=raw;
}
$('ship').addEventListener('animationend',()=>$('ship').classList.remove('impactPulse'));
function systemRow(d,i){
 const lamp=d.systems?.[i]||0, hint=powerHint(i,lamp);
 if(i===4)return cooling(d);
 if(i===1&&d.weapons?.length){
  const report=gunSummary(d.weapons);
  const severe=levels[lamp]==='bad';
  const note=(hint?allocationTip:'武器指示：'+(statusNames[lamp]||'—'))+' · '+report.note;
  return ['武器',report.row,severe?'bad':'','gun',note,severe?'bad':hint?'allocation':''];
 }
 if(hint)return [systems[i],'检查配电','allocation',glyphs[i],allocationTip];
 return [systems[i],statusNames[lamp]||'—',levels[lamp],glyphs[i]];
}
function hitLight(d){
 const raw=d.systems?.[7];
 return raw>=3&&raw<=6?raw:d.recent?.hit||raw;
}
function panel(d){
 hardpoints.update(d);
 let a;
 if(tab===4)a=['过载保护','瞄准辅助','速度限制','重力补偿','近地辅助','稳定控制'].map((label,i)=>[label,onOff(d.assists?.[i]),d.assists?.[i]?'ok':'',i%2?'hit':'thr']);
 if(tab===5)a=[['外部灯光',onOff(d.lights),'','flare'],['舱门',['—','开启','关闭'][d.door]||'—',d.door===1?'warn':'','gear'],['门锁',['—','解锁','锁定'][d.lock]||'—',d.lock===2?'ok':'','shield'],['着陆',d.landed==null?'—':d.landed?'已着陆':'未着陆','','vtol'],['主模式',d.spooled==null?'—':d.spooled?'就绪':'切换中','','qt'],['加力',d.critical?'过低':onOff(d.engaged),d.critical?'warn':'','thr']];
 if(tab===0)a=systems.map((_,i)=>systemRow(d,i));
 if(tab===1)a=elect.map((n,i)=>{let v=d.power?.[i];return [n,onOff(v),v?'ok':'','power']});
 if(tab===2)a=kit.groups(d);
 if(tab===3)a=[['状态',phase[d.quantum]||'—','','qt'],[d.target||'目标未指定','目标','','pin'],['预热',pct(d.spool),'','power'],['校准',pct(d.cal),'','hit'],['剩余距离',good(d.dist)?fix(d.dist/1000,1,' km'):'—','','radar'],['预计抵达',fix(d.eta,0,' 秒'),'','speed']];
 let k=JSON.stringify([tab,kit.lang,a]);if(k===lastRows)return;lastRows=k;
 put('tab',tabs[tab]);$('rows').classList.toggle('many',a.length>8);
 const oldScroll=$('rows').scrollTop;
 $('rows').classList.toggle('weaponList',tab===2);
 $('rows').innerHTML=tab===2?kit.weaponRows(a):a.map(([n,v,cl,ic])=>'<div class="line '+(cl||'')+'"><span data-logo>'+ico(ic)+'<span>'+esc(n)+'</span></span><strong>'+esc(v)+'</strong></div>').join('');
 if(tab===0){
  a.forEach(([,,,,note,marker],i)=>{
   const row=$('rows').children[i];
   if(note)row.title=note;
   if(i===1&&d.weapons?.length&&marker!=='bad')row.lastElementChild.style.color=readyTone(d.weapons);
   if(!marker)return;
   const mark=document.createElement('span'), hint=marker==='allocation';
   mark.className='rowMark '+marker;
   mark.setAttribute('role','img');
   mark.setAttribute('aria-label',hint?'检查配电':'严重告警');
   mark.innerHTML=ico(hint?'power':'alert');
   row.firstElementChild.append(mark);
  });
 }
 if(tab===2)hardpoints.roster();
 $('rows').scrollTop=oldScroll;
 for(const n of $('pages').children)n.setAttribute('aria-pressed',String(Number(n.dataset.index)===tab));
}
const statusText={CONNECTING:'连接中',NO_GAME:'等待游戏启动',NEED_PASS:'请在控制中心填写连接代码',BAD_PASS:'请在控制中心更新连接代码',COOLDOWN:'遥测限流，正在重连',ERROR:'遥测暂不可用',STALE:'遥测已暂停',OFFLINE:'控制中心已断开'};
function onOff(v){return v==null?'—':v?'开启':'关闭'}
function show(d){
 const active=d.status==='CONNECTED';let msg=active?(d.ship?'遥测在线':d.game===1?'游戏菜单':d.game===2?'游戏载入中':'等待进入载具'):(statusText[d.status]||'等待游戏');
 put('live',demo?'演示数据':msg);$('live').className=demo?'warn':active?'ok':'';
 put('demo',demo?'返回实时':'演示模式');
 $('tryDemo').hidden=!!d.ship||demo||d.status==='CONNECTED'||lanMode||d.status==='OFFLINE';
 put('maker',d.maker||(d.ship?'载具遥测':'舰船识别'));put('title',shipCaption(d.ship,d.maker));
 if($('title').title!==(d.ship||''))$('title').title=d.ship||'';
 shipImage(d.art);
 if(lanMode)$('demo').hidden=!demo&&(active&&!!d.ship||d.game===3||d.status==='OFFLINE');
 put('reason',d.ship?'通用舰况':msg);
 put('hint',d.ship?'暂无专属舰影':d.status==='OFFLINE'?(lanMode?'正在重连电脑':'请从星桥重新打开仪表'):$('demo').hidden?'请进入驾驶席':d.status==='NO_GAME'?'可先试用「演示模式」':'请进入驾驶席');
 $('shieldTotal').parentElement.hidden=!d.ship||!good(d.shield);
 put('shieldTotal',pct(d.shield));$('shieldTotal').style.color=vitalColor(d.shield);ring(d);panel(d);
 put('speed',fix(d.speed));put('heading',fix(d.head,0,'°'));put('gforce',fix(d.g,1,' G'));put('vertical',fix(d.vs,1,' m/s'));
 let max=[250,500,1000,1500,2000,5000].find(x=>x>=(d.speed??500))||Math.ceil(d.speed/1000)*1000;
 put('half',max/2);put('max',max);$('pin').hidden=!good(d.speed);
 const marker=(good(d.speed)?clip(d.speed/max)*100:0)+'%';
 $('pin').style.left=marker;$('ruler').style.setProperty('--flight-pct',marker);
 put('decoy',d.decoy);put('noise',d.noise);const report=gunSummary(d.weapons);
 put('readyLabel',report.label);put('ready',report.value);$('ready').title=report.note||'';
 $('decoy').style.color=countTone(d.decoy,3,5);
 $('noise').style.color=countTone(d.noise,1,3);
 $('ready').style.color=readyTone(d.weapons);
 for(const [,k] of metrics){
  let v=d[k];put(k,pct(v));
  $(k).closest('.meter').classList.toggle('falling',good(v)&&!!d.recent?.[k]);
  $('bar-'+k).style.width=clip(v)*100+'%';
  $('bar-'+k).style.backgroundColor=$(k).style.color=vitalColor(v);
 }
 $('track').firstElementChild.style.backgroundColor=$('boost').lastElementChild.style.color=vitalColor(d.boost);
 $('track').firstElementChild.style.width=clip(d.boost)*100+'%';$('boost').lastElementChild.textContent=pct(d.boost);
 switches.forEach(([,k])=>{let v=d[k];put(k,typeof v==='boolean'?onOff(v):['—','收起','展开中','展开','收起中'][v]||'—');$(k).parentElement.classList.toggle('on',v===true||v===3)});
 $('mode').firstElementChild.textContent=['—','NAV','SCM','隐身'][d.mode]||'—';
 $('mode').lastElementChild.textContent=d.spooled===false?'切换中':'主模式';
 const hit=hitLight(d);
 alarms.forEach(([,k],i)=>{$('alert-'+k).className=levels[i===0?hit:d.systems?.[7+i]]||''});
 $('craft').classList.toggle('struck',hit>=3&&hit<=6);
 paintHull(d);systemPins(d);impactPulse(d,hit);
 put('alt',fix(d.alt,0,' m'));put('radar',radarReading(d.radar));put('place',d.place||'—');put('law',d.law||'—');
 put('rate',fix(d.hz,1,' Hz'));put('server',fix(d.server,1,' FPS'));put('ping',fix(d.ping,0,' ms'));
 instruments(d,msg);
 if(globalThis.XQCockpitSkin)XQCockpitSkin.update(d);
}
const sample={status:'CONNECTED',ship:'Gladius · 短剑',model:'AEGS_Gladius',maker:'AEGIS DYNAMICS',speed:184,vs:3.4,head:216,g:1.2,h2:.82,qf:.94,hp:.96,shield:.86,faces:[.72,.94,.88,.90],boost:.78,gear:1,vtol:null,coupled:true,cruise:false,mode:2,systems:[1,3,1,1,1,2,1,2,2,2],power:[true,true,true,true,true,true,true,true,true],quantum:2,spool:0,cal:0,weapons:['机鼻炮','左翼炮','右翼炮'].map((name,i)=>({name,on:true,ready:i!==1})),decoy:48,noise:5,place:'斯坦顿 · 微科星',law:'微科公司',alt:1360,radar:426,hz:20,ping:48,server:28.7};
for(const [i,k] of ['radar','power','gun','qt','speed','door'].entries()){
 const b=document.createElement('button');b.type='button';b.dataset.index=i;
 b.title=tabs[i];b.setAttribute('aria-label',tabs[i]);b.innerHTML=ico(k);
 b.onclick=()=>change(i-tab);$('pages').append(b)
}
$('tryDemo').onclick=()=>$('demo').click();
function change(n){tab=(tab+n+tabs.length)%tabs.length;panel(demo?sample:last)}
$('prev').onclick=()=>change(-1);$('next').onclick=$('tab').onclick=()=>change(1);
$('demo').onclick=()=>{demo=!demo;cockpitUI.modeChanged();setScene(0);show(demo?sample:last)};
$('scene').onclick=()=>{setScene((scenario+1)%4);show(sample)};
$('dim').onclick=()=>{const flag=document.body.classList.toggle('dim');$('dim').setAttribute('aria-pressed',flag);try{localStorage.setItem('dim',flag?'1':'0')}catch(_){}};
try{if(localStorage.getItem('dim')==='1')$('dim').click()}catch(_){}
// Fullscreen is feature-detected. A regular iPhone tab can condense the bridge,
// but only Safari or a Home Screen launch can hide Safari's own controls.
(function bridgeScreen(){
 const root=document.documentElement, btn=$('full'), info=$('screenTip'), panel=$('console');
 const standalone=()=>navigator.standalone===true||matchMedia('(display-mode: standalone)').matches;
 const appleTouch=()=>/iPhone|iPad|iPod/.test(navigator.userAgent)||(/Mac/.test(navigator.platform)&&navigator.maxTouchPoints>1);
 const active=()=>!!(document.fullscreenElement||document.webkitFullscreenElement||document.webkitCurrentFullScreenElement||document.webkitIsFullScreen);
 const request=()=>{
  if(typeof root.requestFullscreen==='function'&&document.fullscreenEnabled!==false)return root.requestFullscreen;
  const old=root.webkitRequestFullscreen||root.webkitRequestFullScreen;
  return typeof old==='function'&&document.webkitFullscreenEnabled!==false?old:null
 };
 const compact=()=>panel.classList.contains('immersive');
 let attempt=0,waiting=false,limit,notice;
 const hideInfo=()=>{clearTimeout(notice);info.hidden=true};
 function sync(){
  const native=active();
  if(native){panel.classList.remove('immersive');hideInfo()}
  const label=native?'退出全屏':compact()?'退出沉浸模式':request()?'全屏':'全屏显示（沉浸模式）';
  btn.title=label;btn.setAttribute('aria-label',label);btn.setAttribute('aria-pressed',String(native||compact()));
  btn.textContent=label;
 }
 function reset(){
  ++attempt;waiting=false;clearTimeout(limit);hideInfo();
  panel.classList.remove('immersive');sync()
 }
 function immersive(id){
  if(id!==attempt||!waiting)return;
  waiting=false;clearTimeout(limit);
  if(active()||panel.hidden){sync();return}
  panel.classList.add('immersive');sync();
  if(standalone())return;
  const safari=appleTouch();
  $('screenHelp').textContent=safari?
   '点右上角可恢复。要隐藏浏览器工具栏，请在 Safari 页面菜单选「隐藏工具栏」，或从「共享」添加到主屏幕。首次打开可能需要重新配对。':
   '浏览器未提供全屏。已收起仪表工具栏，再点右上角的按钮即可恢复。';
  info.hidden=false;notice=setTimeout(hideInfo,safari?15000:6000)
 }
 function changed(){
  if(active()){waiting=false;clearTimeout(limit)}
  sync()
 }
 for(const name of ['fullscreenchange','webkitfullscreenchange'])document.addEventListener(name,changed);
 for(const name of ['fullscreenerror','webkitfullscreenerror'])document.addEventListener(name,()=>immersive(attempt));
 window.addEventListener('pageshow',changed);
 window.addEventListener('mfd-pairing-locked',reset);
 $('screenGotIt').onclick=hideInfo;
 btn.onclick=()=>{
  if(active()){
   const legacy=document.webkitExitFullscreen||document.webkitCancelFullScreen;
   const exit=(document.fullscreenElement?document.exitFullscreen:legacy)||document.exitFullscreen||legacy;
   if(exit)try{Promise.resolve(exit.call(document)).then(changed,changed)}catch(_){changed()}
   return
  }
  if(compact()||waiting){reset();return}
  const id=++attempt,open=request();
  waiting=true;
  if(!open){immersive(id);return}
  limit=setTimeout(()=>immersive(id),1800);
  // Invoke in the same tap handler, including WebKit implementations returning void.
  try{Promise.resolve(open.call(root)).then(()=>{if(active())changed()},()=>immersive(id))}
  catch(_){immersive(id)}
 };
 document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&compact()&&!document.querySelector('dialog[open]')&&!e.defaultPrevented){
   e.preventDefault();e.stopImmediatePropagation();reset()
  }
 },true);
 sync()
})();
document.onkeydown=e=>{if(e.defaultPrevented||e.altKey||e.metaKey||e.ctrlKey||e.target.closest?.('input,select,textarea,[contenteditable]')||document.querySelector('dialog[open]')||!$('gate').hidden||!$('cockpit').hidden||!$('ops').hidden||pane==='task')return;if(e.key==='ArrowLeft')change(-1);if(e.key==='ArrowRight')change(1)};
async function poll(){
 if(lanMode&&(!key||inactive()))return;
 const epoch=frameEpoch,headers={'X-Bridge':key||''},ctl=new AbortController();
 if(pane==='squad'&&!demo)headers['X-Squad-Page']='1';
 frameRequest=ctl;
 let failed=false;
 try{
  const data=await timedJson('/frame',{headers},lanMode?3000:2000,ctl);
  if(epoch!==frameEpoch)return;
  if(typeof data?.status!=='string')throw Error('frame');
  markTelemetryAt=performance.now();last=data;connected=data.status==='CONNECTED'&&!!data.ship
 }catch(err){
  if(epoch!==frameEpoch)return;
  if(lanMode&&err.status===403)return lockView('此设备已断开或配对已过期，请在电脑上重新配对。');
  failed=true;last={status:'OFFLINE'};connected=false
 }finally{if(frameRequest===ctl)frameRequest=null}
 if(epoch!==frameEpoch)return;
 if(!lanMode)globalThis.XQSquadPins?.update(demo?[]:last.squad);
 if(lanMode){
  // A valid OFFLINE frame still proves that the PC and our session are reachable.
  misses=failed?misses+1:0;
  $('linkNote').hidden=!failed;
  if(misses>=5)return lockView('连接暂时中断，正在自动重试。请检查共享和无线网络。',true)
 }
 const delay=lanMode&&failed?[400,800,1600,3000][misses-1]:document.hidden?1500:last.status==='CONNECTED'?100:800;
 // A malformed instrument value or a stopped page must not leave polling orphaned.
 try{
  if(!demo)show(last);else if(pane==='flight')instruments(sample,'演示')
 }finally{
  if(epoch===frameEpoch&&!inactive())pollTimer=setTimeout(poll,delay)
 }
}
if(typeof kit==='undefined'||typeof initTactics!=='function'||typeof startView!=='function')
 throw Error('仪表资源加载不完整，请重新打开。');
initInstruments();
function utc(){put('clock',new Date().toISOString().slice(11,19))}
utc();setInterval(utc,1000);startView();
$('bridgeBoot').hidden=true;

// Keep button names as text nodes. Telemetry may replace the text at any time.
function dressBridge(){
 const deck=$('takeDeck');if(deck){deck.dataset.symbol='deck';$('navOpen').after(deck)}
 for(const button of document.querySelectorAll('[data-symbol]')){
  if(button.style.getPropertyValue('--symbol'))continue;
  const path=iconPaths[button.dataset.symbol];if(!path)continue;
  const svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path stroke="white" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" fill="none" d="'+path+'"/></svg>';
  button.style.setProperty('--symbol','url("data:image/svg+xml,'+encodeURIComponent(svg)+'")')
 }
 const draw=()=>{
  const sky=$('skyfield'),w=innerWidth,h=innerHeight;
  if(w<=0||h<=0)return;
  const scale=Math.min(1.65,devicePixelRatio||1,2400/w,1700/h);
  sky.width=Math.round(w*scale);sky.height=Math.round(h*scale);
  const g=sky.getContext('2d');if(!g)return;
  g.scale(scale,scale);
  let n=71853;const rnd=()=>((n=Math.imul(n,1664525)+1013904223>>>0)/4294967296);
  const nebula=(x,y,r,c)=>{const p=g.createRadialGradient(x,y,0,x,y,r);p.addColorStop(0,c);p.addColorStop(1,'transparent');g.fillStyle=p;g.fillRect(x-r,y-r,2*r,2*r)};
  nebula(w*.42,h*.35,w*.53,'rgba(30,81,154,.56)');
  nebula(w*.90,h*.75,w*.33,'rgba(62,82,145,.28)');
  for(let i=0;i<Math.min(w*h/570,4100);i++){
   const x=rnd()*w,y=rnd()*h,s=.28+.95*Math.pow(rnd(),6),alpha=.2+rnd()*.65;
   if(s>1.16)nebula(x,y,s*6,'rgba(101,176,255,.42)');
   g.fillStyle='rgba(202,228,255,'+alpha+')';g.beginPath();g.arc(x,y,s,0,Math.PI*2);g.fill()
  }
 };
 // Static stars in the instrument itself keep the chart readable even when
 // the OS requests opaque surfaces. Nothing outside the app is sampled.
 const dust=Array.from({length:235},(_,i)=>{
  const x=(17+239*i+79*i*i)%919,y=(23+353*i+73*i*i)%739;
  const r=i%17===0?1.62:i%4?.78:1.11;
  return '<circle cx="'+x+'" cy="'+y+'" r="'+r+'" opacity="'+(.3+.7*(i%13)/12).toFixed(2)+'"/>'
 }).join('');
 const texture='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 740" fill="#bddfff">'+dust+'</svg>';
 $('craft').style.setProperty('--bridge-stars','url("data:image/svg+xml,'+encodeURIComponent(texture)+'")');
 draw();let request=0;window.addEventListener('resize',()=>{clearTimeout(request);request=setTimeout(draw,130)},{passive:true});
}
document.addEventListener('DOMContentLoaded',dressBridge,{once:true});
