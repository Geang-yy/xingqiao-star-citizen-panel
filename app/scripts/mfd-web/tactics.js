'use strict';
let autoReturn='',lastTransit=false,navIdentity='',rpTimer,rpSelection='',rpData=null,clearConfirm=false;
function duration(s){
 if(!Number.isFinite(s)||s<0)return '—';
 s=Math.round(s);return [Math.floor(s/3600),Math.floor(s/60)%60,s%60].slice(s>=3600?0:1).map(x=>String(x).padStart(2,'0')).join(':')
}
function wall(t){return new Date(t*1000).toLocaleTimeString('zh-CN',{hour12:false})}
function day(t){const d=new Date(t*1000);return (d.getMonth()+1)+' 月 '+d.getDate()+' 日'}
function valOr(x,u=''){return good(x)?Math.round(x)+u:'—'}
function opsMark(name,title){return '<h3>'+ico(name)+esc(title)+'</h3>'}
function trend(points){
 const p=points||[];
 if(!p.length)return '<div class="emptyPlot">暂无生命体征采样</div>';
 const span=p.at(-1)[0]-p[0][0],dx=Math.max(span,1);
 const coord=x=>6+(x-p[0][0])*488/dx;
 const bands=[0,1,60,61,99,100,129,130,159,160,200].map(n=>'<stop offset="'+n/200+'" stop-color="'+heartBand(n).tone+'"/>').join('');
 let graph='<defs><linearGradient id="historyPulse" gradientUnits="userSpaceOnUse" x1="0" y1="112" x2="0" y2="10">'+bands+'</linearGradient></defs>';
 for(const [k,limit,tone] of [[1,100,'#a6ebff'],[2,200,'url(#historyPulse)']]){
   let draw=false,prev=0,path='';
   for(const pt of p){
    if(!good(pt[k])){draw=false;continue}
    const x=coord(pt).toFixed(1),y=(112-clip(pt[k]/limit)*102).toFixed(1);
    path+=(draw&&pt[0]-prev<Math.max(5,dx/p.length*4)?'L':'M')+x+' '+y+' l0.01 0 ';
    draw=true;prev=pt[0]
   }
   graph+='<path '+(k===1?'stroke-dasharray="5 5" ':'')+'d="'+path+'" fill="none" stroke="'+tone+'" stroke-width="3" stroke-linecap="round"/>'
 }
 return '<svg class="trend" viewBox="0 0 500 120" preserveAspectRatio="none" aria-label="生命与心率曲线">'+graph+'</svg><div class="traceKey"><span>虚线 · 生命 %</span><span>实线 · 心率 0–200</span><span>'+duration(span)+'</span></div>'
}
function linePair(label,value,tone=''){return '<div class="opLine"><span>'+esc(label)+'</span><b'+toneAttr(tone)+'>'+esc(value??'—')+'</b></div>'}
function compact(n){return String(n||'').replace(/%[\d$]*l?[sdiu]/g,'—').slice(0,150)}
// The game reports BPM only. This glyph illustrates the rhythm, not measured ECG samples.
const pulseTrace=(()=>{
 const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d');
 canvas.setAttribute('aria-hidden','true');
 const reduced=matchMedia('(prefers-reduced-motion: reduce)');
 const hz=150, count=4*hz, samples=new Float32Array(count);
 const shape=[[0,0],[.08,0],[.105,.035],[.13,.10],[.15,.11],[.18,.045],[.20,0],
  [.26,0],[.285,-.12],[.316,.95],[.349,-.42],[.38,.025],[.41,0],
  [.47,0],[.52,.08],[.57,.21],[.61,.24],[.65,.19],[.70,.055],[.75,0],[1,0]];
 let phase=0,rate=0,head=0,frame=0,lastTick=0,lastDraw=0,lastSignal=0,example=false;
 function step(){
  phase=(phase+rate/(60*hz))%1;
  let i=1;
  while(shape[i][0]<phase)i++;
  const [u,a]=shape[i-1],[v,b]=shape[i];
  samples[head]=a+(b-a)*(phase-u)/(v-u);
  head=(head+1)%count
 }
 function seed(now){
  phase=0;
  for(let i=0;i<count;i++)step();
  lastTick=now;lastDraw=0
 }
 function paint(){
  const w=canvas.clientWidth,h=canvas.clientHeight;
  if(!w||!h)return;
  const scale=Math.min(2,window.devicePixelRatio||1);
  const width=Math.round(w*scale),height=Math.round(h*scale);
  if(width!==canvas.width||height!==canvas.height){canvas.width=width;canvas.height=height}
  ctx.setTransform(scale,0,0,scale,0,0);
  ctx.clearRect(0,0,w,h);
  const {tone}=heartBand(rate);
  const stroke=ctx.createLinearGradient(0,0,w,0);
  stroke.addColorStop(0,tone+'55');stroke.addColorStop(.32,tone+'cf');stroke.addColorStop(1,tone);
  const end=w-9,pen=Math.max(1.6,Math.min(4,h*.018));
  let y=0;
  ctx.beginPath();
  for(let i=0;i<count;i++){
   y=h*(.60-.49*samples[(head+i)%count]);
   ctx.lineTo(end*i/(count-1),y)
  }
  ctx.lineJoin='round';ctx.lineCap='round';
  ctx.lineWidth=pen*3;ctx.strokeStyle=tone+'20';ctx.stroke();
  ctx.lineWidth=pen;ctx.strokeStyle=stroke;ctx.stroke();
  ctx.fillStyle=tone+'55';ctx.beginPath();ctx.arc(end,y,pen*3,0,Math.PI*2);ctx.fill();
  ctx.fillStyle=tone;ctx.beginPath();ctx.arc(end,y,pen*1.55,0,Math.PI*2);ctx.fill()
 }
 function animate(now){
  frame=0;
  if(!canvas.isConnected||!rate)return;
  if(!example&&now-lastSignal>2400){
   canvas.parentNode.textContent='等待心率更新';rate=0;return
  }
  if(now-lastTick>500)seed(now);
  if(now-lastDraw>=32){
   while(lastTick+1000/hz<=now){step();lastTick+=1000/hz}
   paint();lastDraw=now
  }
  if(!reduced.matches)frame=requestAnimationFrame(animate)
 }
 return (box,bpm,isDemo)=>{
  if(!box||!ctx||!good(bpm)||bpm<=0||bpm>400){
   cancelAnimationFrame(frame);frame=rate=0;
   if(box)box.textContent=bpm===0?'心率为 0':'暂无心率信号';
   return
  }
  const now=performance.now(),reset=!rate||example!==isDemo;
  const changed=bpm!==rate;
  const recolor=heartBand(bpm).tone!==heartBand(rate).tone;
  rate=bpm;example=isDemo;lastSignal=now;
  if(canvas.parentNode!==box)box.replaceChildren(canvas);
  if(reset||(reduced.matches&&changed))seed(now);
  if(reset||recolor||reduced.matches)paint();
  if(!frame&&!reduced.matches)frame=requestAnimationFrame(animate)
 }
})();
function groundPanel(d){
 const c=d.crew,v=c.vitals||[],f=d.field||{},h=f.hand,t=c.task,j=d.journal||{},l=j.active||[];
 const a=l.length===1?l[0]:null;
 const title=t?.title||a?.[0]||(t?.pending?'正在同步':'暂无追踪任务');
 const target=t?.description||(!t||t.title===a?.[0]?a?.[1]:'')||'等待任务目标';
 const {tone,label}=heartBand(c.heart);
 const vital=opsMark('hit','生命体征')+'<div class="gPulse"><b style="color:'+vitalColor(v[0])+'">'+pct(v[0])+'</b><span class="pulseReadout" style="--pulse:'+tone+'"><em>'+label+'</em>心率 <strong>'+valOr(c.heart)+'</strong> 次/分</span></div>'+
   '<div class="pulsePlot" role="img" aria-label="按游戏心率绘制的节律示意"></div>'+
   ['氧气','饱食','水分'].map((n,i)=>asGauge(n,v[i+1],vitalColor(v[i+1]),true)).join('')+
   linePair('体温',fix(c.temp,1,' °C'))+linePair('环境',c.air==null?'—':c.air?'可呼吸':'不可呼吸');
 const equipment=kit.handheld(h)+kit.packCard(f);
 const task=opsMark('pin','任务目标')+'<small>'+esc(t?'追踪合约':a?'日志合约':j.state||'等待同步')+'</small><h2>'+esc(compact(title))+'</h2><div class="tObjective">'+esc(compact(target))+'</div>'+
   asGauge(t?.total?'目标 '+t.done+' / '+t.total:'目标进度',t?.total?t.done/t.total:null,'#79cfee')+
   opsMark('radar','当前行动')+(good(f.missionSeconds)?linePair('任务用时',duration(f.missionSeconds)):'')+linePair('记录时长',duration(f.seconds))+linePair('最低生命',valOr(f.low,'%'),percentTone(f.low))+linePair('倒地次数',valOr(f.downs))+
   '<small>'+(f.error?'写入异常 · 查看复盘':f.active?'● 正在记录':f.enabled===false?'记录已暂停':demo?'演示数据':'等待采样')+'</small>';
 return '<div class="opBlock">'+vital+'</div>'+kit.body(f)+'<div class="opBlock">'+equipment+'</div><div class="opBlock">'+task+'</div><div class="opBottom">'+
   cell('位置',compact(d.place)||'—')+cell('外部温度',fix(c.outside,1,' °C'))+cell('气压',fix(c.pressure,2,' atm'))+cell('重力',fix(c.gravity,2,' G'))+cell('辐射',fix(c.radiation,3))+cell('停火区',d.safe==null?'—':d.safe?'是':'否')+'</div>'
}
function kilometers(m){
 if(!good(m)||m<0)return '—';
 return (m/1000).toLocaleString('zh-CN',{maximumFractionDigits:m<1e6?1:0})+' km'
}
function qtPanel(d){
 const f=d.field||{},q=f.navdata||{},transit=d.quantum===4;
 const frac=transit&&q.distance>0&&good(d.dist)&&d.dist>=0?clip(1-d.dist/q.distance):null;
 const theta=good(frac)?frac:0;
 const route=(f.nav||[]).slice(0,3).map(([t,kind,ship])=>linePair(wall(t),kind+(ship&&ship.toLowerCase()!==d.model?.toLowerCase()?' · 其他飞船':''))).join('');
 const readiness=opsMark('qt','量子引擎')+'<h2>'+esc(phase[d.quantum]||'等待飞船')+'</h2>'+asGauge('预热',d.spool,'#66efcd')+asGauge('校准',d.cal,'#86dbee')+
  linePair('本段观测',duration(q.elapsed))+linePair('速度',fix(d.speed,0,' m/s'))+'<p>跃迁期间可返回地图查看位置，导航卡片会持续更新。</p>';
 const center=opsMark('pin','导航目的地')+'<h2>'+esc(compact(d.target)||'等待导航目标')+'</h2>'+
 '<div class="qtDial"><svg viewBox="0 0 240 240" aria-hidden="true"><circle cx="120" cy="120" r="110" fill="none" stroke="#38616b" stroke-width="5" stroke-dasharray="1 4.76"/><circle cx="120" cy="120" r="98" fill="none" stroke="#183942" stroke-width="8"/><circle cx="120" cy="120" r="98" fill="none" transform="rotate(-90 120 120)" pathLength="100" stroke="#64f4cd" stroke-width="8" stroke-dasharray="'+theta*100+' 100"/></svg><div><small>预计剩余</small><b>'+duration(d.eta)+'</b><strong>'+kilometers(d.dist)+'</strong><small>观测进度　'+pct(frac)+'</small></div></div>';
 const supply=opsMark('power','燃料监测')+asGauge('量子燃料',d.qf,vitalColor(d.qf),true)+asGauge('氢燃料',d.h2,vitalColor(d.h2),true)+
 linePair('最近估算',fix(q.fuel,1))+'<p>'+(q.at?esc(q.at)+' · 路线估算原值，单位未确认':'等待当前船只的路线估算')+'</p>'+opsMark('radar','导航记录')+(route||'<p>暂无导航日志</p>');
 return '<div class="opBlock">'+readiness+'</div><div class="opBlock qtCore">'+center+'</div><div class="opBlock">'+supply+'</div><div class="opBottom">'+cell('当前位置',compact(d.place)||'—')+cell('当前状态',q.result||phase[d.quantum]||'—')+cell('剩余距离',kilometers(d.dist))+cell('预计剩余',duration(d.eta))+'</div>'
}
function navigateOps(d,foot){
 document.querySelector('[data-pane="crew"]').textContent=foot?'战术':'人员';
 const transit=!!d.ship&&d.quantum===4;
 $('navOpen').textContent=transit?'导航 · 量子中':'导航';
 $('wayTarget').textContent=compact(d.target)||'等待导航目标';
 $('wayTravel').textContent=[phase[d.quantum]||'等待飞船',kilometers(d.dist),duration(d.eta)].join('  ·  ');
 if($('wayQt').open)showQuantum(d)
}
function showQuantum(d){
 const el=$('wayQtContent'),html=qtPanel(d);
 if(html===el._html)return;
 const scroll=[...el.querySelectorAll('.opBlock')].map(v=>v.scrollTop);
 el.innerHTML=el._html=html;
 el.querySelectorAll('.opBlock').forEach((v,i)=>v.scrollTop=scroll[i]||0);
}
document.querySelectorAll('.navQt').forEach(el=>el.onclick=()=>{
 $('wayQt').showModal();showQuantum(demo?sample:last)
});
document.getElementById('wayQtBack').onclick=()=>document.getElementById('wayQt').close();
function drawOps(d){
 const el=$('ops'),field=pane==='crew'&&!d.ship&&d.game===3&&[1,2].includes(d.crew?.movement);
 el.hidden=!field;
 $('console').classList.toggle('operating',!el.hidden);
 if(el.hidden){pulseTrace(null);if(el._html){el.replaceChildren();el._html=''}return}
 const html=groundPanel(d);
 if(html!==el._html){
  const positions=[...el.querySelectorAll('.opBlock')].map(n=>n.scrollTop);
  const template=document.createElement('template');
  template.innerHTML=html;
  const kids=Array.from(template.content.children);
  kids.forEach((child,i)=>{
   const old=el.children[i],raw=child.outerHTML;
   if(old?._static===raw)return;
   child._static=raw;
   if(old)old.replaceWith(child);else el.append(child);
   if(child.classList.contains('kitBody'))kit.mount(child)
  });
  while(el.childElementCount>kids.length)el.lastElementChild.remove();
  el._html=html;
  el.querySelectorAll('.opBlock').forEach((n,i)=>n.scrollTop=positions[i]||0)
 }
 pulseTrace(el.querySelector('.pulsePlot'),d.crew?.heart,demo)
}
function renderReplay(db){
 const rows=[...(db.current?[db.current]:[]),...db.past,...db.logs];
 const identify=e=>(e.logOnly?'l':'s')+Number(e.start)+'-'+rows.indexOf(e);
 const chosen=rows.find(e=>identify(e)===rpSelection)||rows[0];
 const render=(id,html)=>{
  const node=$(id);
  if(node._html===html)return;
  const y=node.scrollTop;node._html=html;node.innerHTML=html;node.scrollTop=y
 };
 put('rpStatus',db.error||(db.current?'● 记录中':db.enabled?'等待步行':'已暂停'));
 put('rpPause',db.enabled?'暂停记录':'继续记录');$('rpSplit').disabled=!db.current;
 render('rpList',rows.map(e=>'<button data-report="'+identify(e)+'" aria-pressed="'+(e===chosen)+'"><small>'+day(e.start)+'　'+wall(e.start)+'</small><strong>'+esc(e.title||e.place||'地面行动')+'</strong><small>'+(e.logOnly?'日志 · ':'')+esc(e.reason)+'　'+duration(e.end-e.start)+'</small></button>').join(''));
 if(!chosen){render('rpMain','<h2>等待地面行动</h2><p>步行或舱外活动时自动记录。合约日志可补充历史事件。</p>');return}
 const e=chosen;
 const head='<small>'+day(e.start)+'　'+wall(e.start)+' — '+wall(e.end)+'　/　'+esc(e.reason)+'</small><h2>'+esc(e.title||e.place||'地面行动')+'</h2>';
 const detail=e.logOnly?'<p>历史日志 · 下列事件发生在合约期间，未记录当时的生命体征。</p>':
   '<div class="rpValues">'+cell('最低生命',valOr(e.low,'%'),'',percentTone(e.low))+cell('心率峰值',valOr(e.peak),'',heartBand(e.peak).tone)+cell('最低氧气',valOr(e.oxygen,'%'),'',percentTone(e.oxygen))+cell('倒地次数',valOr(e.downs))+'</div>'+trend(e.points)+linePair('生命下降次数',valOr(e.losses));
 render('rpMain',head+detail+opsMark('radar','事件记录')+([...e.events].reverse().map(([t,k,v])=>'<div class="rpEvent"><time>'+wall(t)+'</time><b>'+esc(k)+'</b><span>'+esc(v)+'</span></div>').join('')||'<p>没有记录到特殊事件</p>'))
}
function initTactics(){
 if(lanMode)return;
 const dlg=$('replay');
 $('replayOpen').hidden=false;
 let req=0;
 async function fetchReports(op='view'){
  const seq=++req;
  try{
   const resp=await fetch('/sorties',{method:'POST',headers:{'X-Bridge':key,'X-Record':op},signal:AbortSignal.timeout(4000)});
   if(!resp.ok)throw Error();
   const db=await resp.json();if(seq!==req||!dlg.open)return;
   rpData=db;renderReplay(db)
  }catch(_){if(seq===req)put('rpStatus','记录仪暂不可用')}
 }
 $('replayOpen').onclick=()=>{cockpitUI?.close();dlg.showModal();fetchReports();rpTimer=setInterval(()=>fetchReports(),3000)};
 $('rpClose').onclick=()=>dlg.close();
 dlg.onclose=()=>{clearInterval(rpTimer);req++;rpData=null;rpSelection='';clearConfirm=false;put('rpClear','清空复盘')};
 $('rpPause').onclick=()=>{if(rpData)fetchReports(rpData.enabled?'pause':'resume')};
 $('rpSplit').onclick=()=>{rpSelection='';fetchReports('split')};
 $('rpClear').onclick=()=>{
  if(clearConfirm){clearConfirm=false;put('rpClear','清空复盘');fetchReports('clear')}
  else{clearConfirm=true;put('rpClear','确认清空本机记录？');setTimeout(()=>{clearConfirm=false;put('rpClear','清空复盘')},4500)}
 };
 $('rpList').onclick=e=>{const btn=e.target.closest('[data-report]');if(btn&&rpData){rpSelection=btn.dataset.report;renderReplay(rpData);$('rpMain').scrollTop=0}}
}
