'use strict';
let rpTimer,rpSelection='',rpData=null;
function duration(s){
 if(!Number.isFinite(s)||s<0)return '—';
 s=Math.round(s);return [Math.floor(s/3600),Math.floor(s/60)%60,s%60].slice(s>=3600?0:1).map(x=>String(x).padStart(2,'0')).join(':')
}
function wall(t){return new Date(t*1000).toLocaleTimeString('zh-CN',{hour12:false})}
function day(t){const d=new Date(t*1000);return (d.getMonth()+1)+' 月 '+d.getDate()+' 日'}
function valOr(x,u=''){return good(x)?Math.round(x)+u:'—'}
function opsMark(name,title){return '<h3>'+ico(name)+esc(title)+'</h3>'}
function trend(p){
 if(!p.length)return '<div class="emptyPlot">暂无生命体征采样</div>';
 const span=p.at(-1)[0]-p[0][0],dx=Math.max(span,1);
 const coord=x=>6+(x-p[0][0])*488/dx;
 const bands=[0,1,60,61,99,100,129,130,159,160,200].map(n=>'<stop offset="'+n/200+'" stop-color="'+heartBand(n).tone+'"/>').join('');
 let graph='<defs><linearGradient id="historyPulse" gradientUnits="userSpaceOnUse" x1="0" y1="112" x2="0" y2="10">'+bands+'</linearGradient></defs>';
 for(const [k,limit,tone] of [[1,100,'#bfd9fb'],[2,200,'url(#historyPulse)']]){
   let draw=false,prev=0,path='';
   for(const pt of p){
    if(!good(pt[k])){draw=false;continue}
    const x=coord(pt[0]).toFixed(1),y=(112-clip(pt[k]/limit)*102).toFixed(1);
    path+=(draw&&pt[0]-prev<Math.max(5,dx/p.length*4)?'L':'M')+x+' '+y+' l0.01 0 ';
    draw=true;prev=pt[0]
   }
   graph+='<path '+(k===1?'stroke-dasharray="5 5" ':'')+'d="'+path+'" fill="none" stroke="'+tone+'" stroke-width="2.6" stroke-linecap="round" vector-effect="non-scaling-stroke"/>'
 }
 return '<div class="bxHistory"><svg class="trend" viewBox="0 0 500 120" preserveAspectRatio="none" aria-label="生命与心率曲线">'+graph+
  '</svg><div class="bxCross" aria-hidden="true"><i></i><i></i></div>'+
  '<input type="range" id="rpProbe" aria-label="拖动查看复盘采样" min="'+p[0][0]+'" max="'+p.at(-1)[0]+'" step="1"'+(span>0?'':' disabled')+'></div>'+
  '<div class="traceKey"><span>虚线 · 生命 %</span><span>实线 · 心率 0–200</span><span>'+duration(span)+'</span></div>'+
  '<div class="bxReading"><span>采样 <b></b></span><span>生命 <b></b></span><span>心率 <b></b></span><span>氧气 <b></b></span></div>'
}
// Archived records are decimated in place. Follow timestamps, never the array index,
// and only show values actually measured at the selected sample.
let rpTrace=null;
function historySample(t){
 const {points}=rpTrace;
 let l=0,r=points.length-1;
 while(l<r){const m=(l+r)>>1;if(points[m][0]<t)l=m+1;else r=m}
 return l>0&&t-points[l-1][0]<points[l][0]-t?l-1:l
}
function showHistoryPoint(t,manual=false){
 const input=$('rpProbe');
 if(!rpTrace||!input)return;
 const {points,start}=rpTrace,first=points[0][0],last=points.at(-1)[0];
 const idx=historySample(t??last),[at,hp,hr,o2]=points[idx];
 rpTrace.index=idx;
 if(manual)rpTrace.time=at;
 const cross=input.previousElementSibling;
 cross.style.left=(1.2+97.6*(at-first)/Math.max(1,last-first))+'%';
 for(const [i,v] of [hp,hr].entries()){
  const dot=cross.children[i];dot.hidden=!good(v);
  if(good(v))dot.style.top=(112-clip(v/(i?200:100))*102)/1.2+'%'
 }
 const values=[wall(start+at),valOr(hp,'%'),valOr(hr),valOr(o2,'%')];
 $('rpMain').querySelectorAll('.bxReading b').forEach((b,i)=>{if(b.textContent!==values[i])b.textContent=values[i]});
 input.value=at;
 input.setAttribute('aria-valuetext',values[0]+'，生命 '+values[1]+'，心率 '+values[2]+'，氧气 '+values[3]);
 for(const b of $('rpMain').querySelectorAll('[data-rp-point]'))b.setAttribute('aria-pressed',String(+b.dataset.rpPoint===at))
}
function historyEvent([t,k,v]){
 let time='<time>'+wall(t)+'</time>';
 if(rpTrace&&good(t)){
  const off=t-rpTrace.start,p=rpTrace.points;
  if(off>=p[0][0]&&off<=p.at(-1)[0]){
   const at=p[historySample(off)][0];
   time='<button type="button" data-rp-point="'+at+'" aria-label="查看 '+wall(t)+' 附近的采样">'+time+'</button>'
  }
 }
 return '<div class="rpEvent">'+time+'<b>'+esc(k)+'</b><span>'+esc(v)+'</span></div>'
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
 const vital=opsMark('hit','生命体征')+'<div class="gPulse"><div><small>生命值</small><b style="color:'+vitalColor(v[0])+'">'+pct(v[0])+'</b></div><div class="pulseReadout" style="--pulse:'+tone+'"><small>心率 · 次/分</small><em>'+label+'</em><strong>'+valOr(c.heart)+'</strong></div></div>'+
   '<div class="pulsePlot" role="img" aria-label="按游戏心率绘制的节律示意"></div>'+
   ['氧气','饱食','水分'].map((n,i)=>asGauge(n,v[i+1],vitalColor(v[i+1]),true)).join('')+
   '<div class="opMini">'+cell('核心体温',fix(c.temp,1,' °C'))+cell('环境空气',c.air==null?'—':c.air?'可呼吸':'不可呼吸',c.air===false?'bad':'')+'</div>';
 const action=opsMark('radar','当前行动')+'<div class="opMini">'+cell('记录时长',duration(f.seconds))+cell('倒地次数',valOr(f.downs))+
   cell('最低生命',valOr(f.low,'%'),'',percentTone(f.low))+cell('任务用时',duration(f.missionSeconds))+'</div>'+
   '<small class="opRecording'+(f.error?' bad':'')+'">'+(f.error?'写入异常 · 查看复盘':f.active?'● 正在记录':f.enabled===false?'记录已暂停':demo?'演示数据':'等待采样')+'</small>';
 const equipment=kit.packCard(f);
 const task='<h3>'+ico('pin')+'任务目标<small>'+esc(t?'追踪合约':a?'日志合约':j.state||'等待同步')+'</small></h3>'+
   '<h2>'+esc(compact(title))+'</h2><div class="tObjective">'+esc(compact(target))+'</div>'+
   (t?.total?asGauge('目标 '+t.done+' / '+t.total,t.done/t.total,'var(--xq-amber)'):'');
 const right=kit.historyOpen?'<div class="opBlock opHand kitHistory">'+equipment+'</div><div hidden></div>':
  '<div class="opBlock opHand">'+equipment+'</div><div class="opBlock opObjective">'+task+'</div>';
 return '<div class="opBlock opVitals">'+vital+'</div>'+kit.body(f,d)+right+
  '<div class="opBlock opAction">'+action+'</div><div class="opBottom">'+
   cell('位置',compact(d.place)||'—')+cell('外部温度',fix(c.outside,1,' °C'))+cell('气压',fix(c.pressure,2,' atm'))+cell('重力',fix(c.gravity,2,' G'))+cell('辐射',fix(c.radiation,3))+cell('停火区',d.safe==null?'—':d.safe?'是':'否')+'</div>'
}
function kilometers(m){
 if(!good(m)||m<0)return '—';
 return (m/1000).toLocaleString('zh-CN',{maximumFractionDigits:m<1e6?1:0})+' km'
}
// Use the current vehicle's telemetry only. A saved destination alone may be stale.
const qtDocks=[...document.querySelectorAll('.qtDock')];
function hasQuantum(d){
 return !!d.ship&&(!d.vehicleType||d.vehicleType===1)&&
  (!d.status||d.status==='CONNECTED')&&(!d.game||d.game===3)&&
  (d.quantum>=2&&d.quantum<=5||d.qf>0||d.cal>0||d.spool>0||d.systems?.[5]>=3)
}
function navigateOps(d){
 const text=(btn,s)=>{const el=btn.querySelector('[data-label]')||btn;if(el.textContent!==s)el.textContent=s};
 const ready=hasQuantum(d);
 text($('navOpen'),ready&&d.quantum===4?'导航 · 量子中':document.body.classList.contains('routeLive')?'导航中':'导航');
 for(const dock of qtDocks){
  const visible=ready&&dock.closest('dialog').open;
  dock.hidden=!visible;
  if(!visible){
   if(dock.firstChild){dock.replaceChildren();dock._html=''}
   continue
  }
  const target=compact(d.target).trim();
  dock.classList.toggle('idle',!target&&!(d.quantum>=3&&d.quantum<=5)&&!(d.spool>0||d.cal>0));
  const f=d.field||{},q=f.navdata||{};
  const frac=d.quantum===4&&q.distance>0&&good(d.dist)&&d.dist>=0?clip(1-d.dist/q.distance):null;
  const metric=(label,value)=>'<div><span>'+label+'</span><b>'+esc(value)+'</b></div>';
  const bar=(label,n)=>'<div class="qtBar"><span>'+label+'</span><i><i style="width:'+clip(n)*100+'%"></i></i><b>'+pct(n)+'</b></div>';
  const route=(f.nav||[]).slice(0,3).map(([t,kind,ship])=>metric(wall(t),kind+(ship&&ship.toLowerCase()!==d.model?.toLowerCase()?' · 其他飞船':''))).join('');
  const html='<div class="qtLine"><b>量子导航</b><span>'+esc(phase[d.quantum]||'等待遥测')+'</span></div>'+
   '<strong>'+esc(target||'等待导航目标')+'</strong>'+
   '<div class="qtReadings">'+metric('剩余距离',kilometers(d.dist))+metric('预计剩余',duration(d.eta))+'</div>'+
   (good(frac)?bar('进度',frac):bar('预热',d.spool)+bar('校准',d.cal))+
   bar('量子燃料',d.qf)+
   '<details><summary>飞行数据与记录</summary>'+
   (good(frac)?bar('预热',d.spool)+bar('校准',d.cal):'')+bar('氢燃料',d.h2)+
   metric('速度',fix(d.speed,0,' m/s'))+metric('本段观测',duration(q.elapsed))+
   metric('当前状态',q.result||phase[d.quantum]||'—')+metric('所在区域',compact(d.place)||'—')+
   metric('最近估算',fix(q.fuel,1))+(q.at?'<small>'+esc(q.at)+' · 原始估算，单位未确认</small>':'')+
   '<p>导航记录</p>'+(route||'<small>暂无记录</small>')+'</details>';
  if(html===dock._html)continue;
  // Keep the disclosure button mounted even during rapid telemetry changes.
  const marker='<details><summary>飞行数据与记录</summary>',split=html.indexOf(marker);
  if(!dock.firstChild)dock.innerHTML='<div class="qtTop"></div>'+marker+'<div class="qtMore"></div></details>';
  dock.firstElementChild.innerHTML=html.slice(0,split);
  dock.querySelector('.qtMore').innerHTML=html.slice(split+marker.length,-10);
  dock._html=html;
 }
}
function drawOps(d){
 const el=$('ops'),walking=onFoot(d),field=pane==='status'&&walking;
 if(!walking)el._resetOnFoot=true;
 el.hidden=!field;
 kit.refreshPack(d,field);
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
     const scroll=old?.querySelector('.kitList'),next=child.querySelector('.kitList');
     const focus=old?.contains(document.activeElement)?document.activeElement.dataset.kit:null;
   child._static=raw;
   if(old)old.replaceWith(child);else el.append(child);
     if(scroll&&next&&scroll.dataset.section===next.dataset.section)next.scrollTop=scroll.scrollTop;
     if(focus)[...child.querySelectorAll('[data-kit]')].find(btn=>btn.dataset.kit===focus)?.focus({preventScroll:true});
   if(child.classList.contains('kitBody'))kit.mount(child)
  });
  while(el.childElementCount>kids.length)el.lastElementChild.remove();
  el._html=html;
  el.querySelectorAll('.opBlock').forEach((n,i)=>n.scrollTop=positions[i]||0)
 }
 if(el._resetOnFoot&&el.clientHeight){
  el.scrollTop=0;
  el._resetOnFoot=false
 }
 pulseTrace(el.querySelector('.pulsePlot'),d.crew?.heart,demo)
}
const replayReadOnlyHint='演示样例 · 只读';
// Nothing from this preview is fetched from, or written to, the personal recorder.
function sampleSortie(){
 const start=new Date(2026,11,30,14,7,12).getTime()/1000;
 const points=Array.from({length:121},(_,i)=>{
  const hp=i<38?100:i<56?86:i<77?62:94;
  const hr=Math.round(78+8*Math.sin(i*.25)+4*Math.cos(i*1.21)+71*Math.exp(-(((i-59)/16)**2))+29*Math.exp(-(((i-32)/9)**2)));
  return [i*3,hp,hr,100-Math.floor(i/8)]
 });
 const e={start,end:start+360,title:'新巴贝奇 · 医疗物资配送',reason:'演示分段',points,
  low:62,peak:Math.max(...points.map(p=>p[2])),oxygen:85,downs:0,losses:2,
  events:[[start,'行动开始','配送终端'],[start+114,'生命下降','100% → 86%'],
   [start+168,'生命下降','86% → 62%'],[start+231,'生命恢复','62% → 94%'],[start+360,'目标完成','交付医疗物资']]};
 return {enabled:false,past:[e],logs:[]}
}
function renderReplay(db,readOnly){
 const rows=[...(db.current?[db.current]:[]),...db.past,...db.logs];
 // Record identity stays stable when a new sortie is inserted at the top.
 const seen=new Map(),keys=new Map();
 for(const entry of rows){
  const base=(entry.logOnly?'l':'s')+Number(entry.start),ordinal=seen.get(base)||0;
  keys.set(entry,base+'-'+ordinal);seen.set(base,ordinal+1)
 }
 const identify=e=>keys.get(e);
 const chosen=rows.find(e=>identify(e)===rpSelection)||rows[0];
 const points=Array.isArray(chosen?.points)&&!chosen.logOnly?
  chosen.points.filter(pt=>Array.isArray(pt)&&good(pt[0])).sort((a,b)=>a[0]-b[0]):[];
 const same=rpTrace&&rpTrace.id===identify(chosen),keepFocus=same&&document.activeElement?.id==='rpProbe';
 rpTrace=points.length?{points,id:identify(chosen),start:chosen.start,time:same?rpTrace.time:null}:null;
 const render=(id,html)=>{
  const node=$(id);
  if(node._html===html)return;
  const y=node.scrollTop,x=node.scrollLeft,focused=document.activeElement?.dataset.report;
  node._html=html;node.innerHTML=html;node.scrollTop=y;node.scrollLeft=x;
  if(id==='rpList'&&focused)node.querySelector('[data-report="'+focused+'"]')?.focus({preventScroll:true})
 };
 $('replay').classList.toggle('bxSample',readOnly);
 put('rpStatus',readOnly?replayReadOnlyHint:db.error||(db.current?'● 记录中':db.enabled?'等待步行':'已暂停'));
 put('rpPause',db.enabled?'暂停记录':'继续记录');$('rpSplit').disabled=readOnly||!db.current;
 $('rpPause').disabled=readOnly;$('rpClear').disabled=readOnly||!rows.length;
 $('rpStatus').classList.toggle('active',readOnly||!!db.current&&!db.error);
 $('rpStatus').classList.toggle('bad',!!db.error);
 put('rpCount',rows.length+' 段');
 render('rpList',rows.map(e=>'<button data-report="'+identify(e)+'" aria-pressed="'+(e===chosen)+'"><small>'+day(e.start)+'　'+wall(e.start)+'</small><strong>'+esc(e.title||e.place||'地面行动')+'</strong><small>'+(e.logOnly?'日志 · ':'')+esc(e.reason)+'　'+duration(e.end-e.start)+'</small></button>').join(''));
 if(!chosen){render('rpMain','<div class="rpEmpty">'+ico('radar')+'<h2>等待地面行动</h2><p>'+(db.enabled?'步行或舱外活动时自动记录。':'恢复记录后，步行或舱外活动时会自动记录。')+'合约日志可补充历史事件。</p></div>');return}
 const e=chosen;
 const head='<div class="rpTitle"><div><small>'+day(e.start)+'　'+wall(e.start)+' — '+wall(e.end)+'　/　'+esc(e.reason)+'</small><h2>'+esc(e.title||e.place||'地面行动')+'</h2></div>'+
  '<div><small>行动时长</small><b>'+duration(e.end-e.start)+'</b></div></div>';
 const detail=e.logOnly?'<p>历史日志 · 下列事件发生在合约期间，未记录当时的生命体征。</p>':
   '<div class="rpValues">'+cell('最低生命',valOr(e.low,'%'),'',percentTone(e.low))+cell('心率峰值',valOr(e.peak),'',heartBand(e.peak).tone)+cell('最低氧气',valOr(e.oxygen,'%'),'',percentTone(e.oxygen))+cell('倒地次数',valOr(e.downs))+'</div>'+
   '<h3>'+ico('hit')+'生命与心率'+(points.length>1?'<small>拖动曲线或点事件时间</small>':'')+'</h3>'+trend(points)+linePair('生命下降次数',valOr(e.losses));
 render('rpMain',head+detail+opsMark('radar','事件记录')+([...e.events].reverse().map(historyEvent).join('')||'<p>没有记录到特殊事件</p>'));
 if(rpTrace)showHistoryPoint(rpTrace.time);
 if(keepFocus)$('rpProbe')?.focus({preventScroll:true})
}
function initTactics(){
 if(lanMode)return;
 const dlg=$('replay');
 dlg.querySelector('.rpHead').insertAdjacentHTML('afterbegin',ico('replay'));
 $('rpList').insertAdjacentHTML('beforebegin','<div class="rpLabel">行动记录 <small id="rpCount"></small></div>');
 const wipe=document.createElement('dialog');
 wipe.id='rpWipe';wipe.setAttribute('aria-labelledby','rpWipeTitle');wipe.setAttribute('aria-describedby','rpWipeHint');
 wipe.innerHTML='<h3 id="rpWipeTitle">清空全部复盘？</h3>'+
  '<p id="rpWipeHint">将删除星桥在这台电脑上的全部行动记录，包括正在记录的片段。清空后无法恢复。</p>'+
  '<div class="rpWipeActions"><button type="button" id="rpKeep" autofocus>取消</button>'+
  '<button type="button" id="rpConfirm" disabled>确认清空</button></div>';
 document.body.append(wipe);
 const clear=$('rpClear'),confirm=$('rpConfirm');
 clear.setAttribute('aria-haspopup','dialog');clear.setAttribute('aria-controls','rpWipe');
 let readyAt=0,unlock;
 function cancelClear(){
  clearTimeout(unlock);readyAt=0;confirm.disabled=true;
  if(wipe.open)wipe.close()
 }
 $('replayOpen').hidden=false;
 let req=0,clearing=false,openedInDemo=false;
 // A live frame can arrive while a demo is open. Only a fresh, live opening
 // may grant management of the real local recorder.
 const readOnly=()=>openedInDemo||demo;
 $('rpMain').addEventListener('input',e=>{
  if(e.target.id==='rpProbe')showHistoryPoint(e.target.valueAsNumber,true)
 });
 $('rpMain').addEventListener('keydown',e=>{
  if(!rpTrace||e.target.id!=='rpProbe')return;
  const step={ArrowLeft:-1,ArrowRight:1,ArrowDown:-1,ArrowUp:1}[e.key];
  if(!step)return;
  e.preventDefault();
  const next=rpTrace.points[rpTrace.index+step];
  if(next)showHistoryPoint(next[0],true)
 });
 $('rpMain').addEventListener('click',e=>{
  const btn=e.target.closest('[data-rp-point]');
  if(!btn||!rpTrace)return;
  showHistoryPoint(+btn.dataset.rpPoint,true);
  $('rpProbe').focus({preventScroll:true});
  $('rpMain').querySelector('.bxHistory').scrollIntoView({block:'nearest'})
 });
 async function fetchReports(op='view'){
  if(wipe.open||clearing||!dlg.open||op!=='view'&&readOnly())return;
  const seq=++req;
  if(op==='clear'){
   clearing=true;
   for(const id of ['rpSplit','rpPause','rpClear'])$(id).disabled=true;
   put('rpStatus','正在清空记录…')
  }
  try{
   const resp=await fetch('/sorties',{method:'POST',headers:{'X-Bridge':key,'X-Record':op},signal:AbortSignal.timeout(4000)});
   if(!resp.ok)throw Error();
   const db=await resp.json();if(seq!==req||!dlg.open)return;
    if(op==='view'&&$('rpProbe')?.matches(':active'))return;
    rpData=db;renderReplay(db,readOnly())
  }catch(_){
   if(seq===req)put('rpStatus',readOnly()?'演示中只读，记录仪暂不可用':op==='clear'?'未收到清空结果，正在重新读取':'记录仪暂不可用')
  }finally{if(seq===req)clearing=false}
 }
 $('replayOpen').onclick=()=>{
  cockpitUI?.close();openedInDemo=demo;dlg.classList.toggle('bxSample',openedInDemo);dlg.showModal();
  put('rpStatus',readOnly()?replayReadOnlyHint:'正在读取');$('rpStatus').className='';
  for(const id of ['rpSplit','rpPause','rpClear'])$(id).disabled=true;
  if(openedInDemo){rpData=sampleSortie();renderReplay(rpData,true);return}
  fetchReports();rpTimer=setInterval(()=>fetchReports(),3000)
 };
 $('rpClose').onclick=()=>dlg.close();
 dlg.onclose=()=>{
  clearInterval(rpTimer);req++;clearing=false;rpData=null;rpTrace=null;rpSelection='';cancelClear();put('rpCount','');
  for(const id of ['rpMain','rpList']){$(id).replaceChildren();$(id)._html=''}
 };
 $('rpPause').onclick=()=>{if(rpData&&!readOnly())fetchReports(rpData.enabled?'pause':'resume')};
 $('rpSplit').onclick=()=>{if(rpData?.current&&!readOnly()){rpSelection='';fetchReports('split')}};
 for(const node of [clear,wipe])node.onkeydown=e=>{if(e.repeat&&(e.key==='Enter'||e.key===' '))e.preventDefault()};
 clear.onclick=()=>{
  if(wipe.open||!dlg.open||!rpData||clearing||readOnly())return;
  req++; // Ignore an older poll while the confirmation is open.
  confirm.disabled=true;readyAt=performance.now()+450;
  wipe.showModal();$('rpKeep').focus({preventScroll:true});
  unlock=setTimeout(()=>{if(wipe.open)confirm.disabled=false},450)
 };
 $('rpKeep').onclick=cancelClear;
 // A second click at the old clear button lands on the new backdrop.
 wipe.onpointerdown=e=>{if(e.target===wipe){e.preventDefault();$('rpKeep').focus({preventScroll:true})}};
 wipe.onclose=()=>{if(!wipe.open)cancelClear()};
 window.addEventListener('blur',cancelClear);
 document.addEventListener('visibilitychange',()=>{if(document.hidden)cancelClear()});
 confirm.onclick=e=>{
  if(!wipe.open||!dlg.open||!rpData||clearing||readOnly()||confirm.disabled||e.detail>1||performance.now()<readyAt)return;
  cancelClear();rpSelection='';fetchReports('clear')
 };
 $('rpList').onclick=e=>{const btn=e.target.closest('[data-report]');if(btn&&rpData&&!clearing){cancelClear();rpSelection=btn.dataset.report;renderReplay(rpData,readOnly());$('rpMain').scrollTop=0}}
}
