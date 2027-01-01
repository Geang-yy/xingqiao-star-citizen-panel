'use strict';
// Touch instruments. The main deck remains the single dispatcher for game actions.
// Only a claimed live throttle may write to the axis.
const createFlightDeck = ({request, dispatch, notice, repaint, current, icon, modeKeys, modeTitle, salvoLabels, panelValue, signalFor, retired, lanMode})=>{
 const panel=document.createElement('section');
 panel.id='flightDesk';panel.setAttribute('aria-label','飞行仪表与操控');panel.hidden=true;
 $('keys').after(panel);
 const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
 const polar=(cx,cy,r,a)=>[cx+r*Math.sin(a*Math.PI/180),cy-r*Math.cos(a*Math.PI/180)].map(n=>+n.toFixed(2));
 const arc=(cx,cy,r,a,b)=>'M'+polar(cx,cy,r,a)+' A'+r+' '+r+' 0 '+(Math.abs(b-a)>180?1:0)+' '+(b>a?1:0)+' '+polar(cx,cy,r,b);
 const tick=(cx,cy,inner,outer,a)=>'M'+polar(cx,cy,inner,a)+' L'+polar(cx,cy,outer,a);
 const ticks=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('');
 const iconSvg=d=>'<svg aria-hidden="true" class="ico" viewBox="0 0 24 24"><path d="'+d+'"/></svg>';
 const icons={
  gas:iconSvg('M4 20V4h4v16zM16 20V4h4v16zM2 9h8v4H2zM14 6h8v4h-8z'),
  tune:iconSvg('M3 7h8m4 0h6M3 17h3m4 0h11M15 7a2 2 0 1 1-4 0 2 2 0 0 1 4 0ZM10 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0Z'),
  bus:iconSvg('M13 2 4 14h7l-1 8 10-13h-8Z'),
  mark:iconSvg('M3 12h4m10 0h4M12 3v4m0 10v4m7-9a7 7 0 1 1-14 0 7 7 0 0 1 14 0ZM12 11v2'),
  off:iconSvg('M6 6l12 12M6 18 18 6'),
  cut:iconSvg('M5 18h14M12 3v11m-5-5 5 5 5-5'),
  lock:iconSvg('M5 10h14v10H5zM8 10V7a4 4 0 0 1 8 0v3m-4 4v2')
 };
 const shortcuts=[
  [['gear','起落架'],['lights','灯光'],['ifcs_coupled','矢量耦合'],['vtol','垂直起降'],
   ['ifcs_g_safe','过载保护'],['ifcs_esp','精准操控'],['transformation','舰体变形'],['v_flightready','飞行就绪']],
  [['ifcs_gravity_comp','重力补偿'],['ifcs_prox_assist','近距辅助'],['ifcs_stability','稳定性'],
   ['ifcs_wind_comp','风况补偿'],['ifcs_command_behaviour','操控行为'],['ifcs_core','飞控核心']]
 ];
 const quickButtons=(keys,index)=>'<div id="fcSet'+index+'" class="fcSet"'+(index?' hidden':'')+'>'+
  keys.map(([k,label])=>'<button type="button" data-flight-key="'+k+'">'+icon(k)+'<strong>'+label+'</strong><span class="fcSwValue"></span></button>').join('')+'</div>';
 const switchHTML=(key,label)=>'<button type="button" class="fcSwitch" data-flight-key="'+key+'"><span class="fcSwLabel">'+icon(key)+'<strong>'+label+'</strong></span><span class="fcSwValue"></span><i aria-hidden="true"></i></button>';
 const feeds=[['pwr_all','总电源'],['pwr_engines','引擎供电'],['pwr_shields','护盾供电'],['pwr_weapons','武器供电']];
 const modeIcons={
  mode_nav:'M12 2 3 21l9-5 9 5Z M12 7v9',
  mode_scm:'M12 2 3 6v6q0 6 9 10 9-4 9-10V6Z M8 13l4-4 4 4'
 };
 const masterNames={mode_nav:'导航',mode_scm:'战斗'};
 const opCodes={mode_flight:'FLT',mode_quantum:'QTM',mode_guns:'GUNS',mode_missile:'MISL',mode_scan:'SCN'};
 // The small plot marks are drawn here. They are button glyphs, not targets
 // or instrument readings. Only the gauge's data layer represents telemetry.
 const opGlyphs={
  mode_flight:'M6 29h12l4-4h20l4 4h12 M26 34h12m-6 0v5 M18 15l4 3m24-3-4 3M13 46l7-5m31 5-7-5',
  mode_guns:'M32 6v13m0 26v13M6 32h13m26 0h13 M29 32h6m-3-3v6 M13 22a22 22 0 0 1 9-9 M42 13a22 22 0 0 1 9 9 M51 42a22 22 0 0 1-9 9 M22 51a22 22 0 0 1-9-9',
  mode_missile:'M50 12l-3.5 11-17 17-7-7 17-17Z M39 16l7 7 M28 28l-9 1-5 5 9-.5m12 1-1 9-5 5 .5-9 M12 51l10-10m-3 12 5-5M10 45l5-5',
  mode_scan:'M10 32a22 22 0 1 0 44 0 22 22 0 1 0-44 0 M19 32a13 13 0 1 0 26 0 13 13 0 1 0-26 0 M32 32l16-16 M32 7v7m0 36v7M7 32h7m36 0h7',
  mode_quantum:'M14 23l18-10 18 10v18L32 51 14 41z M23 27l9-5 9 5v10l-9 5-9-5z M32 3v10m0 38v10M5 18l18 9m18 10 18 9M5 46l18-9m18-10 18-9'
 };
 const opArt=k=>'<svg class="fcOpGlyph" aria-hidden="true" viewBox="0 0 64 64">'+
  '<path class="fcGuide" d="M32 1v3m0 56v3M1 32h3m56 0h3M3 23A30 30 0 0 1 23 3m18 0a30 30 0 0 1 20 20M3 41a30 30 0 0 0 20 20m18 0a30 30 0 0 0 20-20"/>'+
  (k==='mode_scan'?'<path fill="currentColor" fill-opacity=".2" stroke="none" d="M32 32V10a22 22 0 0 1 16 6Z"/>':'')+
  '<path d="'+opGlyphs[k]+'"/></svg>';
 const modeKey=k=>'<button type="button" data-flight-key="'+k+'">'+(opGlyphs[k]?opArt(k):iconSvg(modeIcons[k]))+
  '<strong>'+modeKeys[k][0]+'</strong><span class="fcSwValue"></span></button>';
 const masters='<div id="fcMasters" role="group" aria-label="主模式">'+Object.keys(masterNames).map(modeKey).join('')+'</div>';
 const modePanel='<div id="fcModes" class="fcSet" role="group" aria-label="当前主模式的操作" hidden>'+
  ['mode_flight','mode_guns','mode_quantum','mode_missile','mode_scan'].map(modeKey).join('')+
  '<div id="fcSalvo" role="group" aria-label="导弹齐射数量" hidden>'+
  '<div class="fcSalvoTitle"><strong>导弹齐射</strong><span id="fcSalvoStatus"></span></div>'+
  '<div id="fcSalvoKeys">'+[['salvo_less','−1'],['salvo_more','+1'],['salvo_reset','重置']].map(([key,text])=>
   '<button type="button" data-flight-key="'+key+'" aria-label="'+salvoLabels[key]+'" aria-disabled="true">'+text+'</button>').join('')+'</div>'+
  '<div id="fcSalvoDefault" hidden><span><kbd>G</kbd> 增加</span><span><kbd>左 Alt + G</kbd> 重置</span></div></div>'+
  '<div id="fcStandby" role="status"><i aria-hidden="true"></i><span></span></div></div>';
 const relativeMarkup=(style,title)=>{
  const control=style==='dial'?
   '<span class="fcRing"><svg viewBox="0 0 180 180" aria-hidden="true">'+
    '<path class="fcDialScale" d="'+arc(90,90,87,-132,132)+'"/>'+
    ticks(33,i=>'<path class="fcT'+(i%4===0?' major':'')+'" d="'+tick(90,90,i%4===0?72:76,82,-132+i*8.25)+'"/>')+
    '</svg><i class="fcKnob"><i></i></i><span class="fcKnobText"></span></span>':
   '<span class="fcSlideBed"><i></i></span>';
  return '<button type="button" class="fcStep" data-step="-1" aria-label="'+title+'减">−</button>'+
    '<div class="fcWheel" tabindex="0" role="group" aria-label="'+title+'调节，左右或上下拖动一次调一档，方向键微调">'+control+'</div>'+
    '<button type="button" class="fcStep" data-step="1" aria-label="'+title+'加">＋</button>'
 };
 // The fixed zero leaves a quarter of the sweep for inferred reverse travel.
 // Both scales are m/s. The amber command above the digits stays in percent.
 const revEnd=-110,zeroAngle=-55,speedEnd=110;
 const speedAngle=p=>zeroAngle+(speedEnd-zeroAngle)*p;
 const reverseAngle=p=>zeroAngle+(revEnd-zeroAngle)*p;
 const speedArc=arc(210,159,140,zeroAngle,speedEnd);
 const reverseArc=arc(210,159,140,zeroAngle,revEnd);
 const speedTick=(i,a,rev=false,span=10)=>{
  const major=i%span===0,mid=i%(span/2)===0;
  return '<path class="fcT'+(rev?' rev':'')+(major?' major':mid?' mid':'')+'" d="'+tick(210,159,major?112:mid?116:122,129,a)+'"/>'
 };
 // Readable, stable instrument ranges, not a ship-specific flight limit.
 const SCM_RANGE=500,NAV_RANGE=1600;
 const reverseScale=limit=>ticks(2,i=>{
  const [x,y]=polar(210,159,156,reverseAngle((i+1)/2));
  return '<text class="fcRevLabel" text-anchor="end" x="'+x+'" y="'+(y+5)+'">'+(i?'<tspan class="fcBelow">‹</tspan>':'')+'−'+((i+1)*limit/2)+'</text>'
 });
 function speedScale(limit){
  const nav=limit===NAV_RANGE,major=nav?8:5,span=nav?4:10,count=major*span;
  return ticks(count,i=>speedTick(i+1,speedAngle((i+1)/count),false,span))+
   ticks(major+1,i=>{
    const angle=speedAngle(i/major);
    // Keep the four-digit NAV labels clear of the needle and reference tip.
    const radius=nav&&i>=5?181:Math.abs(angle)<18?171:176;
    const [x,y]=polar(210,159,radius,angle);
    return '<text class="fcLabel" text-anchor="middle" x="'+x+'" y="'+(y+5)+'">'+(limit*i/major)+(i===major?'<tspan class="fcOver">+</tspan>':'')+'</text>'
   })
 }
 // The two subgauges share the same markers as the large dial. Each
 // sweep represents a percentage, independently of the speed scale.
 const wing=(name,x)=>{
  const d=arc(0,0,35,-129,129);
  return '<g id="fcWing'+name+'" class="fcWing" transform="translate('+x+' 196)">'+
   '<path class="fcWingTrack" d="'+d+'"/>'+
   '<path class="fcWingBar" pathLength="100" stroke-dasharray="0 101" d="'+d+'"/>'+
   '<text y="-2" class="fcWingLabel"></text><text y="18" class="fcWingValue"></text></g>'
 };
 const gauges=['M12 20V4m-5 5 5-5 5 5M7 15l5 5 5-5',
  'M2 19h20M12 3v12m-4-4 4 4 4-4M4 14l-2 2m18-2 2 2',
  'M4 18a10 10 0 1 1 16 0M12 14l5-6M10 15a2 2 0 1 0 4 0 2 2 0 1 0-4 0',
  'M2 20 9 6l5 8 3-5 5 11H2ZM6 12h6',
  'M2 17h5l4-12 4 14 3-8 2 6h2',
  'm5 12 7-7 7 7M5 19l7-7 7 7'].map(iconSvg);
 const detents=[100,75,50,25,0,-25,-50,-75,-100];
 const gearName=v=>v===0?'中位归零':(v>0?'前进':'反推')+'油门 '+Math.abs(v)+'%';
 const signed=v=>v>0?'+'+v:v<0?'−'+Math.abs(v):'0';
 panel.innerHTML=
  '<section class="fcPanel fcPower" aria-label="油门输出">'+
   '<div class="fcTitle">'+icons.gas+'<span id="axTitle">油门</span><span class="fcBadge" id="axBadge"></span></div>'+
   '<div id="axBox"><div id="axRead"><b id="axNumber">—</b><small>%</small></div>'+
   '<div id="axLever" role="slider" aria-label="前后油门输出" aria-orientation="vertical" aria-valuemin="-100" aria-valuemax="100" aria-valuenow="0" tabindex="0">'+
    '<div id="axTravel"><svg viewBox="0 0 200 200" preserveAspectRatio="none" aria-hidden="true">'+
     ticks(41,i=>'<path class="fcT'+(i%5===0?' major':'')+'" d="M'+(i%5===0?45:51)+' '+(i*5)+'H59 M141 '+(i*5)+'H'+(i%5===0?155:149)+'"/>')+
    '</svg>'+detents.map((v,i)=>'<span aria-hidden="true" class="axMark" data-stop="'+v+'" style="top:'+(12.5*i)+'%"></span>').join('')+
     '<div id="axWell"><i></i></div><div id="axCap"><i></i></div></div>'+
   '</div></div>'+
   '<div id="axDock"><button id="axAction" type="button"></button></div></section>'+
  '<section class="fcPanel fcMiddle" aria-label="飞行仪表">'+
   '<div class="fcInstrument fcPanel">'+
   '<div class="fcTape" aria-label="航向"><span id="fcHead">—</span><div id="fcBearing" aria-hidden="true"></div></div>'+
   '<div class="fcMeterWrap"><div id="fcMeter" role="slider" tabindex="0" aria-label="航速参考标记，仅供对照，不发送到游戏" aria-description="零点向右是实测速率，左下方是推算倒车速度，单位均为米每秒" aria-valuemin="0" aria-valuemax="'+SCM_RANGE+'" aria-valuenow="0">'+
    '<svg viewBox="0 -22 420 252" id="fcScale" aria-hidden="true">'+
     '<defs><radialGradient id="fcGlass" cy="56%" r="62%"><stop stop-color="#0e273c"/><stop offset=".75" stop-color="#091824"/><stop offset="1" stop-color="#103149"/></radialGradient></defs>'+
     '<path class="fcFace" d="'+arc(210,159,109,-119,119)+'Z"/>'+
     '<path class="fcOuter" d="'+arc(210,159,151,revEnd,speedEnd)+'"/>'+
     '<path class="fcBack" d="'+speedArc+'"/><path id="fcProgress" pathLength="100" d="'+speedArc+'"/>'+
     '<path class="fcRevBack" d="'+reverseArc+'"/><path id="fcRevProgress" pathLength="100" stroke-dasharray="0 101" d="'+reverseArc+'"/>'+
     '<path class="fcSegments" pathLength="800" d="'+arc(210,159,140,revEnd,speedEnd)+'"/>'+
     '<path class="fcLens" d="'+arc(210,159,105,-88,-48)+' '+arc(210,159,105,48,88)+'"/>'+
     '<path class="fcInner" d="'+arc(210,159,121,-110,110)+'"/>'+
     ticks(20,i=>speedTick(i+1,reverseAngle((i+1)/20),true))+
     '<path id="fcZero" d="'+tick(210,159,111,148,zeroAngle)+'"/>'+
     '<g id="fcRevScale">'+reverseScale(SCM_RANGE)+'</g>'+
     '<g id="fcSpeedScale">'+speedScale(SCM_RANGE)+'</g>'+
     '<path id="fcNeedle" d="M210 10v27"/><path id="fcBug" d="M203 4h14l-7 12Z"/>'+
     '<path class="fcIndex" d="M166 78h18m52 0h18"/>'+
     '<text x="210" y="84" text-anchor="middle" class="fcMeterTitle">航速</text>'+
     '<g id="fcReverse"><path d="M156 61H264L275 80L268 89H152L145 80Z"/>'+
      '<path class="fcRevArrows" d="M159 69l6 5 6-5m-12 7 6 5 6-5"/>'+
      '<text id="fcRevCommand" x="220" y="81" text-anchor="middle" lengthAdjust="spacingAndGlyphs"></text></g>'+
     '<text x="210" y="146" text-anchor="middle" id="fcNumber">—</text>'+
     '<text x="210" y="175" text-anchor="middle" class="fcUnit">m/s</text>'+
     '<text x="210" y="202" text-anchor="middle" id="fcEstimate">推算</text>'+
     wing('L',146)+wing('R',274)+
    '</svg></div>'+
    '<div id="fcTarget">'+icons.mark+'<span id="fcGap"></span><button id="fcClear" type="button" aria-label="清除参考标记">'+icons.off+'</button></div></div>'+
   '<div class="fcData">'+
    '<span>'+gauges[0]+'垂直速度<b id="fcVertical">—</b></span><span>'+gauges[1]+'离地高度<b id="fcRadar">-</b></span><span>'+gauges[2]+'当前过载<b id="fcLoad">—</b></span>'+
    '<span>'+gauges[3]+'海拔<b id="fcAltitude">—</b></span><span>'+gauges[4]+'峰值过载<b id="fcPeak">—</b></span><span>'+gauges[5]+'加力输出<b id="fcBoost">—</b></span></div>'+
   '</div>'+
   '<div class="fcHistory"><div><span>航速 · 30 秒</span><span id="fcRange"></span><span>大气密度 <b id="fcDensity">—</b></span></div>'+
    '<svg viewBox="0 0 600 100" preserveAspectRatio="none" aria-label="最近三十秒航速">'+
    '<defs><linearGradient id="fcFade" x2="0" y2="1"><stop stop-color="#5dcefe" stop-opacity=".28"/><stop offset="1" stop-color="#5dcefe" stop-opacity=".02"/></linearGradient></defs>'+
    '<path d="M0 5H600M0 50H600M0 95H600M100 5V95M200 5V95M300 5V95M400 5V95M500 5V95" stroke="#2d4968" stroke-dasharray="3 4" vector-effect="non-scaling-stroke" fill="none"/>'+
    '<polygon id="fcArea" fill="url(#fcFade)"/><polyline id="fcTrace" stroke="#6ad4ff" stroke-width="2" vector-effect="non-scaling-stroke" fill="none"/>'+
    '<circle id="fcLatest" cx="597" cy="95" r="3" fill="#bdefff"/></svg></div>'+
  '</section>'+
  '<section class="fcPanel fcElectric" aria-label="飞船电源">'+
   '<div class="fcTitle">'+icons.bus+'<span>飞船电源</span></div>'+
   '<div class="fcSwitches">'+feeds.map(([key,label])=>switchHTML(key,label)).join('')+'</div></section>'+
  '<section class="fcPanel" id="fcPins" aria-label="飞行快捷键">'+
   '<button id="fcEditPins" aria-label="自定义飞行快捷键" title="自定义飞行快捷键" aria-controls="fcPinEditor" aria-expanded="false" type="button"><strong>快捷键</strong>'+
    iconSvg('M14 5l5 5M4 15 16 3l2-1 4 4-1 2L9 20l-6 1ZM4 15l5 5')+'</button>'+
   ticks(4,()=>'<button type="button" class="fcPin" aria-disabled="true"><span class="fcSwValue"></span></button>')+'</section>'+
  '<section id="fcPinEditor" role="dialog" aria-labelledby="fcPinTitle" hidden>'+
   '<div class="fcPinLine"><strong id="fcPinTitle">自定义快捷键</strong><button type="button" id="fcPinCancel">取消</button><button type="button" id="fcPinSave">保存</button></div>'+
   '<div id="fcPinSlots" role="group" aria-label="选择要替换的位置"></div>'+
   '<div id="fcPinGroups" role="group" aria-label="按键分类"></div>'+
   '<div id="fcPinChoices" role="group" aria-label="选择功能，已在使用的按键会交换位置"></div>'+
   '<div class="fcPinLine"><span id="fcPinPrompt"></span><small>选择已有按键可交换位置</small><button type="button" id="fcPinRestore">恢复默认</button></div>'+
  '</section>'+
  masters+'<section class="fcQuick" aria-label="快捷操作"><div class="fcGroup" role="group" aria-label="飞行按键分组">'+
   '<button type="button" aria-pressed="false" aria-controls="fcSet0">常用</button>'+
   '<button type="button" aria-pressed="true" aria-controls="fcModes">模式</button>'+
   '<button type="button" aria-pressed="false" aria-controls="fcSet1">辅助</button></div>'+
   shortcuts.map(quickButtons).join('')+modePanel+'</section>';
 // Four local slots reuse the ordinary deck dispatcher and its permission checks.
 const pinDefaults=['v_atc_request','doors_open','doors_lock','gear'];
 const pinFallback=['申请起降','舱门','门锁','起落架'];
 const pinStorage='xingqiao.flight.shortcuts.v1';
 const pinBar=$('fcPins'),pinEditor=$('fcPinEditor'),editPins=$('fcEditPins');
 const pinButtons=Array.from(pinBar.querySelectorAll('.fcPin'));
 let savedPins=pinDefaults.slice(),demoPins=null,pinDraft=null,pinIndex=0,pinGroup='常用';
 const pinLabel=k=>current().catalog?.labels[k]||pinFallback[pinDefaults.indexOf(k)]||k;
 const allowedPin=k=>{
  const cat=current().catalog;
  return !!(cat&&typeof k==='string'&&Object.hasOwn(cat.labels,k)&&
    !cat.danger.includes(k)&&!cat.groups['应急']?.includes(k)&&!retired.has(k))
 };
 function renderPins(keys){
  pinButtons.forEach((b,i)=>{
   const k=keys[i];
   b.dataset.pinKey=k;b.title=pinLabel(k);
   b.innerHTML=icon(k)+'<strong></strong><span class="fcSwValue"></span>';
   b.querySelector('strong').textContent=pinLabel(k);
   delete b.dataset.signal;b.removeAttribute('aria-pressed');
   wireButton(b,k)
  })
 }
 function loadPins(host){
  let stored=host;
  if(!stored)try{stored=JSON.parse(localStorage.getItem(pinStorage))}catch(_){}
  if(Array.isArray(stored)&&stored.length===4&&new Set(stored).size===4&&stored.every(allowedPin))savedPins=stored.slice();
  renderPins(current().demo&&demoPins||savedPins)
 }
 function pickButton(k,on,handler){
  const b=document.createElement('button');
  b.type='button';b.setAttribute('aria-pressed',String(on));
  b.innerHTML=icon(k)+'<span></span>';b.lastChild.textContent=pinLabel(k);
  b.title=pinLabel(k);b.onclick=handler;return b
 }
 function paintPinEditor(){
  const cat=current().catalog;
  $('fcPinSlots').replaceChildren(...pinDraft.map((k,i)=>{
   const b=pickButton(k,i===pinIndex,()=>{pinIndex=i;paintPinEditor();$('fcPinSlots').children[i].focus({preventScroll:true})});
   b.dataset.slot=i+1;b.setAttribute('aria-label','位置 '+(i+1)+'，'+pinLabel(k));return b
  }));
  $('fcPinGroups').replaceChildren(...Object.keys(cat.groups).filter(g=>cat.groups[g].some(allowedPin)).map(g=>{
   const b=document.createElement('button');b.type='button';b.textContent=g;
   b.setAttribute('aria-pressed',String(g===pinGroup));
   b.onclick=()=>{pinGroup=g;paintPinEditor();$('fcPinChoices').scrollTop=0};return b
  }));
  const choices=cat.groups[pinGroup].filter(allowedPin);
  $('fcPinChoices').replaceChildren(...choices.map(k=>{
   const other=pinDraft.indexOf(k);
   const b=pickButton(k,other===pinIndex,()=>{
    if(other>=0)pinDraft[other]=pinDraft[pinIndex];
    pinDraft[pinIndex]=k;paintPinEditor()
   });
   b.dataset.choice=k;
   if(other>=0)b.dataset.slot=other+1;
   return b
  }));
  put('fcPinPrompt','替换第 '+(pinIndex+1)+' 键')
 }
 function togglePinEditor(open){
  pinEditor.hidden=!open;
  editPins.setAttribute('aria-expanded',String(open));
  for(const el of panel.querySelectorAll('.fcMiddle,.fcElectric,#fcPins,.fcQuick,#fcMasters')){
   el.toggleAttribute('inert',open)
  }
  if(swipe){swipe.el.classList.remove('pressing');swipe=null}
 }
 function cancelPins(focus=true){
  if(!pinDraft)return;
  pinDraft=null;togglePinEditor(false);
  if(focus)editPins.focus({preventScroll:true})
 }
 editPins.onclick=()=>{
  const c=current();
  if(!c.catalog||c.busy||!flight||loading||throttle||swipe)return;
  pinDraft=(c.demo&&demoPins||savedPins).slice();pinIndex=0;pinGroup='常用';
  togglePinEditor(true);paintPinEditor();$('fcPinSlots').firstChild.focus({preventScroll:true});
  $('fcPinGroups').scrollLeft=0;$('fcPinChoices').scrollTop=0
 };
 $('fcPinCancel').onclick=()=>cancelPins();
 $('fcPinRestore').onclick=()=>{
  pinDraft=pinDefaults.slice();pinIndex=0;pinGroup='常用';paintPinEditor();
  $('fcPinGroups').scrollLeft=0;$('fcPinChoices').scrollTop=0
 };
 $('fcPinSave').onclick=()=>{
  if(!pinDraft||!pinDraft.every(allowedPin)||new Set(pinDraft).size!==4)return;
  const keys=pinDraft.slice(),c=current();cancelPins();
  if(c.demo)demoPins=keys;else savedPins=keys;
  renderPins(keys);repaint();
  if(c.demo){notice('演示 · 快捷键仅本次生效');return}
  const serial=JSON.stringify(keys);
  try{localStorage.setItem(pinStorage,serial)}catch(_){
   if(lanMode){notice('快捷键已应用，浏览器未允许保存');return}
  }
  if(lanMode){notice('快捷键已保存在此浏览器');return}
  request('layout',{'X-Layout-Kind':'pins','X-Layout':serial}).then(r=>{
   if(savedPins===keys&&flight)notice(r.saved?'快捷键已保存在本机':'仅当前页面生效')
  }).catch(()=>{if(savedPins===keys&&flight)notice('本机快捷键未能保存')})
 };
 const groups=Array.from(panel.querySelectorAll('.fcGroup button'));
 const badge=document.createElement('button');
 badge.id='fcModeBadge';badge.type='button';badge.hidden=true;
 badge.setAttribute('aria-controls','fcModes');badge.title='选择飞行模式';
 badge.innerHTML='<span id="fcModeCurrent"></span><span id="fcPhase" hidden></span><i aria-hidden="true"></i>';
 $('bankTitle').after(badge);
 badge.onclick=()=>group($('fcModes').hidden?1:0);
 panel.addEventListener('keydown',e=>{
  if(e.repeat&&(e.key==='Enter'||e.key===' ')&&e.target.closest('[data-flight-key],[data-pin-key]'))e.preventDefault()
 });
 function group(index){
  if(swipe){swipe.el.classList.remove('pressing');swipe=null}
  groups.forEach((b,i)=>{
   b.setAttribute('aria-pressed',String(i===index));
   $(b.getAttribute('aria-controls')).hidden=i!==index
  });
  badge.setAttribute('aria-expanded',String(index===1));
 }
 groups.forEach((b,i)=>{b.onclick=()=>group(i)});
 const setup=document.createElement('button');
 setup.type='button';setup.hidden=true;setup.id='fcSetup';setup.innerHTML=icons.tune+'轴设置';$('deckHead').insertBefore(setup,$('deckEdit'));
 const safety=document.createElement('button');
 safety.type='button';safety.id='fcStop';safety.innerHTML=icons.cut+'归零';safety.hidden=true;
 safety.setAttribute('aria-label','油门归零，保持接管');panel.append(safety);
 const gas=$('axAction'),dock=$('axDock');
 let releasePress=null,dismissZero=null;
 function placeAction(holding){
  if(holding&&gas.parentNode===dock)setup.before(gas);
  if(!holding&&gas.parentNode!==dock)dock.appendChild(gas);
  $('deckHead').classList.toggle('fcHolding',holding)
 }
 let knob=null,throttle=null,bug=null,swipe=null;
 const liveRefs=new Map(),demoRefs=new Map();
 const refs=()=>current().demo?demoRefs:liveRefs;
 let flight=false,generation=0,loading=false,axis=null,axisFault=false,range=SCM_RANGE,lastHeading=null;
 let sim=defaults(),anim=0,progress=0;
 const axDlg=document.createElement('dialog');axDlg.id='fcSetupDialog';axDlg.className='fcConfig';axDlg.setAttribute('aria-labelledby','fcOptTitle');
 document.body.append(axDlg);
 function defaults(){return {gas:0,speed:0}}
 const valid=()=>{const s=current();return flight&&s.visible&&!document.hidden&&!s.blocked};
 function showMode(isFlight){
  flight=isFlight;
  panel.hidden=badge.hidden=!flight;
  $('cockpit').classList.toggle('fly',flight);
  setup.hidden=!flight;safety.hidden=true;
  $('keys').hidden=flight;
  // The throttle owns the full left rail, including the height of the two
  // shared bars. Move the actual nodes so release and feedback stay unique.
  const container=flight?panel:$('deckBody');
  if($('deckHead').parentNode!==container){
   container.prepend($('deckHead'));container.append($('deckBar'))
  }
  if(flight){
   $('fcSalvo').hidden=true;group(1);
   renderPins(current().demo&&demoPins||savedPins)
  }else cancelPins(false)
 }
 let drawnSample;
 const wings=['L','R'].map(letter=>{
  const el=$('fcWing'+letter);
  const title=el.querySelector('.fcWingLabel'),number=el.querySelector('.fcWingValue'),bar=el.querySelector('.fcWingBar');
  return (name,v)=>{
   const known=Number.isFinite(v)&&v>=0&&v<=1;
   const label=known?pct(v):'—';
   if(title.textContent!==name)title.textContent=name;
   if(number.textContent===label)return;
   number.textContent=label;
   bar.setAttribute('stroke-dasharray',(known?Math.round(v*100):0)+' 101');
   el.classList.toggle('low',known&&v<.2)
  }
 });
 function wingReadout(master,data){
  const nav=master===1;
  const known=nav||master===2;
  wings[0](nav?'氢燃料':known?'护盾':'',known?(nav?data?.h2:data?.shield):null);
  wings[1](nav?'量子燃料':known?'船体':'',known?(nav?data?.qf:data?.hp):null)
 }
 function speedTrace(){
  const last=series[series.length-1];
  if(drawnSample===last&&last)return;
  drawnSample=last;
  $('fcLatest').style.display=last?'':'none';
  if(!last){
   $('fcTrace').removeAttribute('points');$('fcArea').removeAttribute('points');put('fcRange','');return
  }
  const top=Math.max(50,Math.ceil(Math.max(0,...series.map(p=>p[1]))/50)*50);
  const x=t=>(597-(last[0]-t)*.0198).toFixed(1),y=v=>(95-clamp(v/top,0,1)*90).toFixed(1);
  const points=series.map(([t,v])=>x(t)+','+y(v)).join(' ');
  put('fcRange','0 – '+top+' m/s');
  $('fcTrace').setAttribute('points',points);
  $('fcArea').setAttribute('points',x(series[0][0])+',95 '+points+' 597,95');
  $('fcLatest').setAttribute('cy',y(last[1]))
 }
 function refreshFlight(data){
  if(!flight)return;
  const simulated=current().demo;
  const speed=simulated?Math.abs(sim.speed):data?.speed;
  if(simulated)sampleFlightSpeed(data,speed);
  meter(data,speed);
  const c=current(),m=c.modes;
  wingReadout(m?.ready?m.master:0,c.demo||c.fresh?data:null)
 }
 function meter(data,speed){
  const real=Number.isFinite(speed),v=real?Math.max(0,speed):0;
  const c=current(),a=c.state?.axis,master=c.modes?.master??data?.mode;
  const backing=real&&v>=.5&&(c.demo?sim.speed<0:
    c.ready&&a&&(data?.reverseMotion??a.reverseMotion)&&!a.keyOverride&&((axis&&a.mine)||(!axis&&a.occupied)));
  const next=master===1?NAV_RANGE:master===2?SCM_RANGE:range;
  if(next!==range){
   // A drag that began on the old scale must never place a mark on the new one.
   range=next;bug=null;
   $('fcSpeedScale').innerHTML=speedScale(range);
   $('fcRevScale').innerHTML=reverseScale(range)
  }
  const mark=refs().get(range);
  const limit=range,p=clamp(v/limit,0,1);
  const scale=$('fcMeter');
  scale.setAttribute('aria-valuemax',range);
  scale.setAttribute('aria-valuenow',mark??0);
  scale.setAttribute('aria-valuetext',mark!=null?mark+' 米每秒，仅参考':'未标记');
  const dial=$('fcScale');
  dial.classList.toggle('backing',!!backing);
  dial.classList.toggle('overRange',!backing&&real&&Math.round(v)>range);
  dial.classList.toggle('belowRange',!!backing&&Math.round(v)>limit);
  const filled=(p*100).toFixed(2)+' 101';
  $('fcProgress').setAttribute('stroke-dasharray',backing?'0 101':filled);
  $('fcRevProgress').setAttribute('stroke-dasharray',backing?filled:'0 101');
  $('fcNeedle').setAttribute('transform','rotate('+(backing?reverseAngle(p):speedAngle(p))+' 210 159)');
  $('fcNeedle').style.display=real?'':'none';
  $('fcBug').style.display=mark==null?'none':'';
  if(mark!=null)$('fcBug').setAttribute('transform','rotate('+speedAngle(mark/range)+' 210 159)');
  put('fcNumber',real?(backing?'−':'')+Math.round(v):'—');
  $('fcNumber').classList.toggle('long',v>=(backing?99.5:999.5));
  const diff=real&&mark!=null?(backing?-1:1)*Math.round(v)-mark:0;
  put('fcGap',mark==null?'拖动刻度标记航速':('参考 '+mark+(real?(diff?'  ·  '+(diff>0?'+':'')+diff:'  ·  已到达'):'')+' m/s'));
  $('fcClear').hidden=mark==null;$('fcTarget').classList.toggle('set',mark!=null);
  const heading=Number.isFinite(data?.head)?Math.round((data.head%360+360)%360)%360:null;
  if(heading!==lastHeading||!$('fcBearing').firstChild){
   lastHeading=heading;
   put('fcHead',heading===null?'—':String(heading).padStart(3,'0')+'°');
   $('fcBearing').innerHTML=ticks(7,i=>{
    const t=(((Math.round((heading||0)/15)+i-3)*15)%360+360)%360;
    const offset=(i-3)*16+(Math.round((heading||0)/15)*15-(heading||0))*16/15;
    return '<span style="left:'+(50+offset)+'%">'+(heading===null||Math.abs(offset)<11?'':({0:'N',90:'E',180:'S',270:'W'}[t]||String(t).padStart(3,'0')))+'</span>'
   })
  }
  put('fcVertical',Number.isFinite(data?.vs)?(data.vs>0?'+':'')+data.vs.toFixed(1)+' m/s':'—');
  put('fcLoad',Number.isFinite(data?.g)?data.g.toFixed(1)+' G':'—');
  put('fcRadar',radarReading(data?.radar));
  put('fcAltitude',fix(data?.alt,0,' m'));
  put('fcPeak',fix(data?.peak,1,' G'));
  put('fcBoost',pct(data?.thrust));
  put('fcDensity',fix(data?.density,2,' kg/m³'));
  speedTrace();
 }
 function setRef(n){
  if(n==null)refs().delete(range);else refs().set(range,n);
  repaint()
 }
 function markFrom(e){
  const svg=$('fcScale'),matrix=svg.getScreenCTM();
  if(!matrix||!matrix.a||!matrix.d)return;
  const p=svg.createSVGPoint();p.x=e.clientX;p.y=e.clientY;
  const local=p.matrixTransform(matrix.inverse()),x=local.x-210,y=159-local.y;
  if(Math.hypot(x,y)<47||Math.hypot(x,y)>202)return;
  const a=Math.atan2(x,y)*180/Math.PI;
  // Tapping the reverse gauge must not create a speed target or send input.
  if(a<zeroAngle-3||a>speedEnd+17)return;
  return Math.round(clamp((a-zeroAngle)/(speedEnd-zeroAngle),0,1)*range)
 }
 $('fcMeter').onpointerdown=e=>{
  if(!valid()||!e.isPrimary||e.button!==0)return;
  const mark=markFrom(e);if(mark===undefined)return;
  bug=e.pointerId;e.currentTarget.setPointerCapture(bug);setRef(mark)
 };
 $('fcMeter').onpointermove=e=>{
  if(e.pointerId!==bug)return;
  const mark=markFrom(e);if(mark!==undefined)setRef(mark)
 };
 $('fcMeter').onpointerup=$('fcMeter').onpointercancel=$('fcMeter').onlostpointercapture=()=>{bug=null};
 $('fcMeter').onkeydown=e=>{
  if(['ArrowUp','ArrowRight','ArrowDown','ArrowLeft','Home','End','Delete'].includes(e.key)){
   e.preventDefault();
   const base=refs().get(range)??( $('fcScale').classList.contains('backing')?0:clamp(Math.round(Number($('fcNumber').textContent))||0,0,range));
   setRef(e.key==='Delete'?null:e.key==='Home'?0:e.key==='End'?range:clamp(base+(['ArrowUp','ArrowRight'].includes(e.key)?1:-1)*(e.shiftKey?10:1),0,range))
  }
 };
 $('fcClear').onclick=()=>setRef(null);
 // A deliberate gesture resolves to one action on release, never an action loop.
 function enabled(key){
  const c=current();
  return !!(c.catalog&&c.visible&&!c.blocked&&(c.demo||(c.ready&&c.state?.keys?.[key]?.[0])))
 }
 const modified=e=>e.altKey||e.ctrlKey||e.metaKey;
 function allowedStart(e){
  const c=current();
  return !modified(e)&&e.isPrimary&&e.button===0&&!knob&&!throttle&&!swipe&&!loading&&c.visible&&!c.blocked&&!c.busy
 }
 function same(a){
  const c=current();
  return a.gen===generation&&c.visible&&!c.blocked&&a.demo===c.demo&&(a.demo||a.nonce===c.state?.nonce)
 }
 function point(e,key){return {id:e.pointerId,el:e.currentTarget,key,gen:generation,demo:current().demo,nonce:current().state?.nonce,x:e.clientX,y:e.clientY,when:performance.now()}}
 function inside(b,e){return b.contains(document.elementFromPoint(e.clientX,e.clientY))}
 function wireButton(b,key,rock=false){
  const isMaster=!!masterNames[key];
  function activate(ms){
   if(!b.getClientRects().length)return;
   if(salvoLabels[key]&&b.getAttribute('aria-disabled')==='true'){
    notice(current().state?.keys?.[key]?.[1]||'请等待模式确认');return
   }
   if(isMaster){
    group(1);
    if(b.getAttribute('aria-pressed')==='true')return
   }
   dispatch(key,ms)
  }
  b.onpointerdown=e=>{
   if(!allowedStart(e))return;
   if((modeKeys[key]||salvoLabels[key])&&current().modePending)return;
   swipe=point(e,key);b.setPointerCapture(e.pointerId);b.classList.add('pressing')
  };
  b.onlostpointercapture=b.onpointercancel=e=>{
   if(swipe?.id===e.pointerId&&swipe.el===b){swipe=null;b.classList.remove('pressing')}
  };
  b.onpointerup=e=>{
   const a=swipe;if(!a||e.pointerId!==a.id||a.el!==b)return;
   swipe=null;b.classList.remove('pressing');
   if(modified(e)||!b.getClientRects().length||!inside(b,e)||Math.abs(e.clientY-a.y)>24)return;
   if(!same(a)){
    if(rock&&valid()&&!current().demo)notice('飞行状态已改变，请确认后再点按');
    return
   }
   const dx=e.clientX-a.x;
   if(rock&&Math.abs(dx)>16){
    const state=b.getAttribute('aria-pressed');
    if(state===null||state===String(dx>0))return
   }else if(!rock&&Math.abs(dx)>20)return;
   activate(Math.round(performance.now()-a.when))
  };
  b.onclick=e=>{if(!modified(e)&&e.isTrusted&&e.detail===0&&!e.pointerType)activate(0)}
 }
 panel.querySelectorAll('[data-flight-key]').forEach(b=>wireButton(b,b.dataset.flightKey,b.classList.contains('fcSwitch')));
 // The four pinned controls are rebound only when the slot choices change.
 function revert(){
  if(knob){
   knob.box.style.removeProperty('--turn');knob.box.style.removeProperty('--offset');
   knob.box.classList.remove('moving');knob=null
  }
 }
 function bindAdjust(box,up,down){
  const wheel=box.querySelector('.fcWheel');
  box.querySelectorAll('.fcStep').forEach(b=>wireButton(b,b.dataset.step==='1'?up:down));
  wheel.onkeydown=e=>{
   if(modified(e)||!['ArrowUp','ArrowRight','ArrowDown','ArrowLeft'].includes(e.key))return;
   e.preventDefault();if(!e.repeat)dispatch(['ArrowUp','ArrowRight'].includes(e.key)?up:down,0)
  };
  wheel.onpointerdown=e=>{
   if(!allowedStart(e))return;
   if(!enabled(up)&&!enabled(down)||box.getAttribute('aria-disabled')==='true'){dispatch(up,0);return}
   const rect=wheel.getBoundingClientRect(),cx=rect.left+rect.width/2,cy=rect.top+rect.height/2;
   const angle=Math.atan2(e.clientY-cy,e.clientX-cx);
   const turn=box.dataset.style==='dial'&&Math.hypot(e.clientX-cx,e.clientY-cy)>Math.min(rect.width,rect.height)*.245;
   knob={...point(e,up),box,rect,cx,cy,turn,angle,total:0,v:0};
   wheel.setPointerCapture(e.pointerId);box.classList.add('moving')
  };
  wheel.onpointermove=e=>{
   const a=knob;if(!a||a.id!==e.pointerId||a.el!==wheel)return;
   const dx=e.clientX-a.x,dy=a.y-e.clientY;
   const ang=Math.atan2(e.clientY-a.cy,e.clientX-a.cx),diff=ang-a.angle;
   a.angle=ang;a.total+=Math.atan2(Math.sin(diff),Math.cos(diff));
   const offset=a.turn?a.total*180/Math.PI:(Math.abs(dx)>Math.abs(dy)?dx:dy)*1.7;
   a.v=clamp(offset/85,-1,1);
   box.style.setProperty('--turn',a.v*106+'deg');box.style.setProperty('--offset',a.v*36+'%')
  };
  wheel.onpointerup=e=>{
   const a=knob;if(!a||e.pointerId!==a.id||a.el!==wheel)return;
   revert();
   if(modified(e)||!same(a)||!inside(box,e)||Math.abs(a.v)<.19)return;
   const k=a.v>0?up:down;
   const canHold=current().state?.keys?.[k]?.[2];
   const ms=canHold&&Math.abs(a.v)>.65?Math.min(1200,Math.max(350,Math.round(Math.abs(a.v)*1000))):0;
   dispatch(k,ms)
  };
  wheel.onpointercancel=wheel.onlostpointercapture=e=>{if(knob?.id===e.pointerId&&knob.el===wheel)revert()}
 }
 function paintAdjust(box,k,down){
  const a=enabled(k),b=enabled(down),can=a||b;
  box.setAttribute('aria-disabled',String(!can));
  box.querySelector('.fcWheel').setAttribute('aria-disabled',String(!can));
  const buttons=box.querySelectorAll('.fcStep');buttons[0].setAttribute('aria-disabled',String(!b));buttons[1].setAttribute('aria-disabled',String(!a))
 }
 function widget(k,style){
  const [down,title]=current().catalog.adjustments[k],wrap=document.createElement('div');
  wrap.className='pad fcMini';wrap.dataset.key=k;wrap.dataset.style=style;wrap.setAttribute('role','group');wrap.setAttribute('aria-label',title);
  wrap.innerHTML='<strong></strong><div class="fcAdjust" data-style="'+style+'">'+relativeMarkup(style,title)+'</div><span class="readout"></span>';
  wrap.firstChild.textContent=title;bindAdjust(wrap.querySelector('.fcAdjust'),k,down);return wrap
 }
 function paintWidget(w){
  const k=w.dataset.key,[down]=current().catalog.adjustments[k];
  paintAdjust(w.querySelector('.fcAdjust'),k,down);
  const ok=enabled(k)||enabled(down);
  w.setAttribute('aria-disabled',String(!ok));
  w.lastChild.textContent=ok?'拨动调节':(current().state?.keys?.[k]?.[1]||'不可用')
 }
 // The idle watchdog is on the host. A lost pointer, failed write or invalid
 // session detaches the lease; the next connection always starts disarmed.
 function drop(message,release=true){
  const prior=axis;axis=null;
  reverseFlag(null);
  dismissZero=null;
  releasePress=null;placeAction(false);
  if(prior){
   clearTimeout(prior.timer);
   if(release)request('axis',{'X-Axis-Op':'release','X-Axis-Token':prior.token},prior.screen).then(r=>{
    if(!r.ok&&r.feedback&&/未确认|失败/.test(r.feedback))notice(r.feedback,4500)
   }).catch(()=>{if(!current().demo)notice('连接丢失，请检查游戏油门',4200)})
  }
  if(message){axisFault=true;notice(message,3600)}
  throttle=null;$('axLever').classList.remove('moving')
 }
 function reset(){
  cancelPins(false);
  ++generation;loading=false;revert();drop();bug=null;
  if(swipe)swipe.el.classList.remove('pressing');
  swipe=null;clearTimeout(anim);anim=0;
  if(axDlg.open&&(!current().visible||!flight))axDlg.close()
 }
 function watchResponse(data,token){
  if(axis&&token===axis.token&&(!data.axis?.mine||!data.access||data.status!=='可操作')){
   drop(data.axis?.error||'油门已断开，请重新接管',false)
  }
  if(!data.access||data.status!=='可操作'){
   if(!current().demo){revert();swipe?.el.classList.remove('pressing');swipe=null}
  }
 }
 function onDemoChange(){
  reset();sim=defaults();demoRefs.clear();axisFault=false;
  demoPins=null;if(flight)renderPins(savedPins);
  if(axDlg.open)axDlg.close()
 }
 function animateDemo(){
  if(anim||!flight||!current().demo||!valid())return;
  progress=performance.now();
  function step(){
   anim=0;
   const c=current();if(!valid()||!c.demo)return;
   const now=performance.now(),elapsed=clamp(now-progress,0,90);progress=now;
   const goal=sim.gas*range/100;
   sim.speed+=(goal-sim.speed)*(1-Math.exp(-elapsed/360));
   if(Math.abs(goal-sim.speed)<.35)sim.speed=goal;
   else anim=setTimeout(step,42);
    refreshFlight(c.data)
  }
  step()
 }
 const marks=Array.from($('axTravel').querySelectorAll('.axMark'));
 const dual=()=>current().demo||(axis?.sense||current().state?.axis?.options?.sense||'full+').startsWith('full');
 let lastReverse;
 function reverseFlag(value){
  const c=current(),a=c.state?.axis;
  // This badge reports the accepted command independently of the direction
  // estimate. A negative lever by itself cannot turn the speed negative.
  const received=c.ready&&(axis?value<0&&a?.mine:a?.occupied);
  const command=c.demo?value:received?a.reverse:null;
  const reverse=Number.isInteger(command)&&command<0&&command>=-100;
  if(axis&&value!==null&&!c.demo)put('axBadge',value!==0&&a?.keyOverride?'键盘':value===0?'中位':value>0?'前进':'反推');
  $('axBadge').classList.toggle('reverse',!!axis&&reverse);
  const amount=reverse?-command:0;
  if(lastReverse===amount)return;
  lastReverse=amount;
  $('fcScale').classList.toggle('reversing',reverse);
  const label=$('fcRevCommand');
  if(command===-100&&!label.hasAttribute('textLength'))label.setAttribute('textLength','88');
  if(command!==-100&&label.hasAttribute('textLength'))label.removeAttribute('textLength');
  put('fcRevCommand',reverse?'反推 −'+Math.abs(command)+'%':'')
 }
 function throttleValue(value){
  const v=value??0,full=dual(),p=full?50+v/2:v;
  lever.style.setProperty('--input',p+'%');
  lever.style.setProperty('--from',Math.min(50,p)+'%');
  lever.style.setProperty('--travel',Math.abs(p-50)+'%');
  lever.setAttribute('aria-valuenow',v);
  lever.setAttribute('aria-valuetext',value===null?'未接管':gearName(v));
  $('axBox').classList.toggle('reverse',v<0);
  for(const b of marks){
   b.classList.toggle('latched',!b.hidden&&Number(b.dataset.stop)===value)
  }
  put('axNumber',value??'—');
  reverseFlag(value)
 }
 function sendValue(){
  const lease=axis;
  if(!lease||lease.busy||lease.timer||lease.pending===null)return;
  if(current().demo||!valid()||(!current().ready&&lease.pending!==0)){drop('控制暂停，请检查游戏油门');return}
  const now=performance.now(),delay=Math.max(lease.sent+50,lease.ackAt+22)-now;
  if(lease.pending!==0&&delay>0){
   lease.timer=setTimeout(()=>{lease.timer=null;if(lease===axis)sendValue()},Math.ceil(delay));
   return
  }
  const seq=++lease.seq,value=lease.pending;
  lease.busy=true;lease.sentValue=value;lease.pending=null;lease.sent=performance.now();
  request('axis',{'X-Axis-Op':'set','X-Axis-Token':lease.token,'X-Axis-Seq':String(seq),'X-Axis-Value':String(value)}).then(r=>{
   if(axis!==lease||seq!==lease.seq)return;
   if(r.limited&&r.seq===seq){
    // Coalesce only the latest manual axis value. Never repeat a native action.
    if(lease.delayed){drop('油门响应过慢，请核对游戏油门');return}
    lease.delayed=true;lease.ackAt=performance.now();lease.busy=false;
    if(lease.pending===null)lease.pending=value;
    sendValue();return
   }
   if(!r.ok||r.seq!==seq||r.value!==value){drop(r.feedback||'轴未响应，请检查游戏油门');return}
   lease.delayed=false;lease.ackAt=performance.now();lease.busy=false;
   if(lease.pending!==null)sendValue();else if(!throttle){
    throttleValue(value);
    if(!value)dismissZero=notice('油门指令已归零，请核对游戏状态')
   }
  }).catch(()=>{if(axis===lease&&lease.seq===seq)drop('油门回执中断，请检查游戏油门')})
 }
 function move(value){
  const v=clamp(Math.round(value),dual()?-100:0,100);
  if(!valid())return;
  if(v&&dismissZero){dismissZero();dismissZero=null}
  if(current().demo){
   sim.gas=v;throttleValue(v);animateDemo();return
  }
  if(!axis||(!current().ready&&v!==0))return;
  if(v===axis.preview)return;
  throttleValue(v);
  axis.preview=v;axis.pending=v;
  if(v===0){
   clearTimeout(axis.timer);axis.timer=null;
   // A deliberate cut must supersede a delayed higher command, including
   // its reply. The host rejects any subsequently arriving older sequence.
   if(axis.busy&&axis.sentValue===0){axis.pending=null;return}
   axis.busy=false
  }
  sendValue()
 }
 function nowValue(){return current().demo?sim.gas:axis?.preview??null}
 function fromY(e){
  const r=$('axTravel').getBoundingClientRect();
  return r.height>0?(r.bottom-e.clientY)*100/r.height:0
 }
 const lever=$('axLever');
 function selectLever(){
  const box=$('axBox'),full=dual(),mode=full?'dual':'half';
  if(box.dataset.mode===mode)return;
  box.dataset.mode=mode;
  box.classList.toggle('dual',full);
  box.classList.remove('reverse');
  lever.setAttribute('aria-label',full?'油门，上推前进，中位归零，下拉后退':'半程油门，底部归零');
  lever.setAttribute('aria-valuemin',full?'-100':'0');
  marks.forEach((mark,i)=>{
   const v=detents[i];
   mark.hidden=!full&&v<0;
   mark.style.top=(full?12.5*i:25*i)+'%';
   mark.classList.remove('latched');
   mark.textContent=full?signed(v):String(v);
   mark.dataset.label=full?({100:'前进',0:'中位','-100':'后退'})[v]||'':''
  })
 }
 // Detents work in axis space, at the same values on every screen.
 // A wider exit band resists finger jitter. A fast pass skips intermediate
 // catches. Never integrate motion after lift, cut, blur or lost capture.
 function damp(a,raw,e){
  const v=clamp(raw,a.full?-100:0,100),near=Math.round(v/25)*25;
  const delta=v-near,dist=Math.abs(delta);
  const elapsed=e.timeStamp-a.time;
  const crossing=near!==0&&Math.abs(near)<100&&near!==a.lock;
  const fast=crossing&&e.type==='pointermove'&&elapsed>0&&elapsed<90&&Math.abs(v-a.previous)>.45*elapsed;
  a.previous=v;a.time=e.timeStamp;
  const entry=near===0?4.5:2.75,exit=near===0?6.5:4.5;
  const band=a.lock===near?exit:entry;
  if(!fast&&dist<=band){
   a.lock=near;return near
  }
  // Once outside the release band, keep the full fine adjustment range.
  a.lock=null;
  if(!fast&&dist<exit){
   const t=(dist-entry)/(exit-entry);
   return near+delta*t*t*(3-2*t)
  }
  return v
 }
 lever.onpointerdown=e=>{
  if(!allowedStart(e)||!valid()||nowValue()===null)return;
  // Grab anywhere on the rail. Until the finger moves, never jump to a new setting.
  const value=nowValue();
  throttle={...point(e,'gas'),value,start:fromY(e),full:dual(),lock:value%25===0?value:null,previous:value,time:e.timeStamp};
  lever.setPointerCapture(e.pointerId);lever.classList.add('moving')
 };
 lever.onpointermove=e=>{
  if(!throttle||e.pointerId!==throttle.id)return;
  if(modified(e)){cancelGrip(e);return}
  const r=lever.getBoundingClientRect();
  // Pointer capture keeps a vertical drag on this rail. Its ends saturate
  // naturally at -100/+100 (0/+100 for a half axis). Sliding past either end
  // must not send a cut, release the lease or activate a neighbouring button.
  if(e.clientX<r.left-16||e.clientX>r.right+16)return;
  const change=fromY(e)-throttle.start;
  if(!throttle.moved&&Math.abs(e.clientY-throttle.y)<2)return;
  throttle.moved=true;
  const input=throttle.value+change*(throttle.full?2:1);
  move(damp(throttle,input,e))
 };
 lever.onpointerup=e=>{
  if(!throttle||e.pointerId!==throttle.id)return;
  lever.onpointermove(e);
  throttle=null;lever.classList.remove('moving')
 };
 function cancelGrip(e){
  if(!throttle||e.pointerId!==throttle.id)return;
  throttle=null;lever.classList.remove('moving');
  if(current().demo)move(0);else drop('油门操作中止，请检查油门位置')
 }
 lever.onpointercancel=lever.onlostpointercapture=cancelGrip;
 lever.onkeydown=e=>{
  if(modified(e))return;
  if(nowValue()===null||!['ArrowUp','ArrowDown','Home','PageUp','PageDown'].includes(e.key))return;
  e.preventDefault();if(e.repeat)return;
  move(e.key==='Home'?0:nowValue()+({ArrowUp:1,ArrowDown:-1,PageUp:5,PageDown:-5}[e.key]))
 };
 function zero(){
  throttle=null;lever.classList.remove('moving');
  if(axis&&axis.preview===0&&!axis.busy){dismissZero=notice('油门指令已为零，请核对游戏状态');return}
  move(0);
  dismissZero=notice(current().demo?'演示 · 油门已归零':'正在归零，请核对游戏油门')
 }
 // A touch browser may omit click after a drag. Cut on contact instead of
 // waiting for the global compatibility click, which must never cut twice.
 const keyActivation=e=>e.isTrusted&&e.detail===0&&!e.pointerType;
 safety.onpointerdown=e=>{if(e.button===0&&(axis||current().demo)&&valid())zero()};
 safety.onclick=e=>{if(keyActivation(e))zero()};
 async function take(){
  const c=current();
  if(c.demo){zero();return}
  if(axis){drop();notice('已请求归零并释放油门');repaint();return}
  if(!c.state?.axis?.configured){settings();return}
  if(!valid()||loading||c.busy||!c.ready||!c.state?.axis?.available){
   notice(c.state?.axis?.occupied?'已有其他屏幕接管油门':'请确认飞行员席位、操作权限和遥测');return
  }
  loading=true;axisFault=false;
  const g=generation;
  try{
   const r=await request('axis',{'X-Axis-Op':'take','X-Config-ID':c.state.axis.configId,'X-Nonce':c.state.nonce});
   if(g!==generation||!valid()||!current().ready){
    if(r.ok&&r.token)request('axis',{'X-Axis-Op':'release','X-Axis-Token':r.token},c.screen).catch(()=>{});
    return
   }
   if(r.ok&&r.token){
    const state=current().state;
    if(state&&state.nonce===c.state.nonce&&r.nonce)state.nonce=r.nonce;
    axis={token:r.token,sense:r.sense||c.state.axis.options?.sense||'full+',screen:c.screen,ackAt:-100,preview:0,seq:0,sent:-100,pending:null,timer:null,busy:false};
    notice(dual()?'已接管 · 中位 0% · 慢推吸附，快推跨挡':'已接管 · 半程油门 · 杆底 0%',3600)
   }else notice(r.feedback||'接管失败')
  }catch(_){if(g===generation)notice('未确认接管，请检查连接')}
  finally{if(g===generation){loading=false;repaint()}}
 }
 gas.onpointerdown=e=>{
  if(current().demo&&e.button===0&&valid()){zero();return}
  releasePress=axis&&e.isPrimary&&e.button===0&&!throttle?{owner:axis,id:e.pointerId}:null
 };
 gas.onpointercancel=()=>{releasePress=null};
 gas.onclick=e=>{
  const p=releasePress;releasePress=null;
  if(current().demo&&!keyActivation(e))return;
  if(modified(e)&&!axis)return;
  if(axis&&(throttle||e.detail>0&&(p?.owner!==axis||e.pointerId>0&&p?.id!==e.pointerId)))return;
  take()
 };
 async function readAxes(options){
  const dev=$('fcDevice'),name=$('fcAxis'),save=$('fcSave');
  const active=()=>axDlg.open&&$('fcDevice')===dev&&current().visible&&!current().demo;
  save.disabled=dev.disabled=name.disabled=true;
  try{
   // Opening a modal invalidates the previous flight view and its nonce.
   await new Promise(resolve=>setTimeout(resolve,0));
   if(!active())return;
   const s=await request('state',{'X-Flight':'1'});
   if(!active())return;
   if(!s.access||!s.axis||s.axis.restricted){put('fcCheckResult','当前没有设置权限，请重新打开轴设置');return}
   const reply=await request('axis',{'X-Axis-Op':'choices','X-Nonce':s.nonce});
   if(!active())return;
   if(!reply.ok||!reply.devices?.length){put('fcCheckResult',reply.feedback||'没有可用的油门轴，请检查设备');return}
   const found=new Map(reply.devices);
   dev.options.length=0;
   for(const id of found.keys())dev.add(new Option('vJoy '+id,String(id)));
   if(found.has(options.device))dev.value=String(options.device);
   dev.onchange=()=>{
    const list=found.get(Number(dev.value))||[];
    name.options.length=0;
    for(const item of list)name.add(new Option(item,item));
    name.value=list.includes(options.name)?options.name:list.includes('Z')?'Z':list[0];
    save.disabled=!list.length;name.onchange()
   };
   dev.onchange();dev.disabled=name.disabled=false
  }catch(_){if(active())put('fcCheckResult','未读到设备。请检查连接和操作权限后重试。')}
 }
 function settings(){
  const c=current(),a=c.state?.axis||{};
  if(!valid()||loading||axDlg.open)return;
  if(axis){notice('请先释放油门，再打开轴设置');return}
  if(!c.demo&&!c.state?.axis){notice('等待电脑同步油门状态');return}
  const o=a.options||{device:a.hint?.[0]||1,name:a.hint?.[1]||'Z',sense:'full+',remote:true};
  const remote=lanMode,editable=!c.demo&&c.state?.access&&!a.restricted;
  const canGuide=editable&&!remote&&a.guide&&!a.installing;
  const choose=editable&&a.present&&!a.installing&&!a.occupied;
  const canDisable=editable&&a.configured&&(!remote||!a.occupied);
  const reason={partial:'检测到不完整的 vJoy，已保留现有配置。',different:'检测到其他版本的 vJoy，已跳过安装。',unknown:'暂时无法确认驱动状态。',unsupported:'内置驱动仅支持 Windows 10 / 11 x64。',restart:'请先重启电脑，再检测 vJoy。',disabled:'vJoy 设备已停用，请在电脑上检查。'};
  const title=c.demo?'演示油门':'油门轴设置';
  const tip=c.demo?'上推前进，下拉后退，中位归零。慢推吸附到每 25% 的挡位，快速拖动可跨挡。可在飞船电源区试用各路开关。演示不会操作游戏。':
   !c.state?.access?'当前设备为只读。在控制中心「手机 / 平板」允许此设备操作后，就能在这里设置油门轴。':
   a.restricted?'当前油门已设为仅电脑使用。请在控制中心停用或允许移动端使用。':
   a.occupied?'另一台屏幕正在接管油门。请先在那台屏幕上释放油门。':
   a.installing?'请在电脑上完成或取消 vJoy 安装，完成后重新打开轴设置。':
   a.present?'请选择独立的 vJoy 设备。第一次绑定请先停稳飞船，关闭巡航。':
    (reason[a.driver]||'这台电脑未检测到 64 位 vJoy。')+'飞行仪表和电源开关可独立使用。需要连续油门时，在电脑「飞行操控」中安装驱动并绑定。';
  axDlg.innerHTML='<form method="dialog"><div class="fcModalHead">'+icons.tune+'<strong id="fcOptTitle">'+title+'</strong><button id="fcClose" aria-label="关闭">'+icons.off+'</button></div>'+
   '<div class="fcModalBody"><p>'+tip+'</p>'+
   (canGuide?'<button type="button" id="fcDriverGuide">'+(a.present?'查看校准与绑定步骤':'打开控制中心 · 飞行操控')+'  ↗</button>':'')+
   (choose?
    '<div class="fcSelects"><label>设备<select id="fcDevice"><option>检测中</option></select></label>'+
    '<label>油门轴<select id="fcAxis"><option>—</option></select></label>'+
    '<label>零位与方向<select id="fcSense"><option value="full+">最小值 → 最大值（中位零）</option><option value="full-">最大值 → 最小值（中位零）</option><option value="center+">半程 · 中位 → 正向</option><option value="center-">半程 · 中位 → 反向</option></select></label></div>'+
    '<p id="fcSenseTip"></p><ol class="fcBindSteps">'+
    '<li>点「本次启用」，在驾驶席点「接管油门」。</li>'+
    '<li>游戏「选项 → 按键绑定 → 高级控制自定义」选择「操控杆 / 油门杆（Joystick / HOTAS）」。</li>'+
    '<li>在「航行 - 移动」双击「节流阀 - 向前 / 向后」。等待输入时轻推星桥油门，再点归零。<b id="fcAxisTip"></b></li></ol>'+
    (remote?'':'<label class="fcCheck"><input id="fcRemote" type="checkbox">允许已授权的手机或平板使用此配置</label>'):'')+
   '<div class="fcNote">'+(c.demo||!a.present&&!a.configured?'表盘上的航速标记仅供对照，不会自动改变速度。':'油门百分比表示星桥发给摇杆的指令。切页、失焦或断联会尝试归零、释放设备。请保留实体控制并核对游戏状态。')+'</div>'+
   '<div id="fcCheckResult" role="status"></div></div>'+
   '<div class="fcModalFoot">'+(canDisable?'<button id="fcDisable" type="button">'+(a.occupied?'断开其他屏幕':'断开油门轴')+'</button>':'')+
   '<span></span><button type="button" id="fcSave">'+(choose?'本次启用':'知道了')+'</button></div></form>';
  if($('fcDevice')){
   const sense=$('fcSense'),name=$('fcAxis');
   sense.value=o.sense;if(!remote)$('fcRemote').checked=o.remote;
   sense.onchange=()=>put('fcSenseTip',sense.value.startsWith('full')?
    '上推前进 · 中间 0% · 下拉后退。每 25% 一挡，慢推吸附，快推跨挡。方向相反时换另一种全程。':'半程只用一个方向，杆底 0% 对应设备中位。');
   name.onchange=()=>{
    const id=name.value,caption=id.length===1?id+' 轴':({RX:'X 轴旋转',RY:'Y 轴旋转',RZ:'Z 轴旋转'})[id]||id;
    put('fcAxisTip','确认游戏显示 '+caption+(id==='Z'?'，别选 Z 轴旋转':'')+'，并清掉同一轴的冲突绑定。')
   };
   sense.onchange()
  }
  const guide=$('fcDriverGuide');
  if(guide)guide.onclick=async()=>{
   if(!axDlg.open||!current().visible||current().demo||lanMode)return;
   const gen=generation;guide.disabled=true;
   try{
    const r=await request('guide',{'X-Flight-Guide':'open'});
    if(!r.ok)throw Error();
    if(gen===generation&&axDlg.open){axDlg.close();setTimeout(()=>notice('请在电脑控制中心查看飞行操控',3500),0)}
   }catch(_){if(axDlg.open)put('fcCheckResult','请手动打开电脑控制中心 → 飞行操控')}
   finally{guide.disabled=false}
  };
  let confirmUntil=0;
  async function apply(which){
   if(current().demo||!editable||!axDlg.open||!current().visible)return;
   const gen=generation;
   const h={'X-Axis-Op':which,'X-Config-ID':a.configId||''};
   if(which==='disable'){
    if(a.occupied&&performance.now()>confirmUntil){
     confirmUntil=performance.now()+4500;
     put('fcCheckResult','另一台屏幕正在控制油门。4 秒内再点一次会尝试归零并断开。');
     put('fcDisable','确认断开');return
    }
    if(a.occupancy)h['X-Stop-Owner']=a.occupancy
   }
   if(which==='configure')h['X-Axis-Config']=[$('fcDevice').value,$('fcAxis').value,$('fcSense').value,remote||$('fcRemote').checked?1:0].join(',');
   const save=$('fcSave'),off=$('fcDisable');save.disabled=true;if(off)off.disabled=true;
   try{
    const v=await request('state',{'X-Flight':'1'});
    if(gen!==generation||!axDlg.open||current().demo)return;
    if(!v.axis||!v.access||v.axis.restricted){put('fcCheckResult','操作权限已改变，请重新打开轴设置。');return}
    const r=await request('axis',{...h,'X-Nonce':v.nonce});
    if(gen!==generation||!axDlg.open)return;
    if(!r.ok){put('fcCheckResult',r.feedback||'设置未生效');return}
    axDlg.close();setTimeout(()=>notice(r.feedback,3000),0)
   }catch(_){if(axDlg.open)put('fcCheckResult','设置未确认，请检查电脑上的连接')}
   finally{save.disabled=false;if(off)off.disabled=false}
  }
  if($('fcDisable'))$('fcDisable').onclick=()=>apply('disable');
  $('fcSave').onclick=()=>choose?apply('configure'):axDlg.close();
  axDlg.showModal();
  if(choose)readAxes(o)
 }
 setup.onclick=settings;
 function modeReadout(c){
  const m=c.modes;
  const changing=!!(m?.master&&!m.ready),masterBusy=!!masterNames[c.modePending];
  const ready=!!(m?.master&&m?.op&&m.ready&&!masterBusy);
  const ops=ready?c.catalog?.modePanels?.[m.master]:null;
  const salvo=!!(ops?.includes('mode_missile')&&m.op===modeKeys.mode_missile[2]);
  const phase=changing?'准备中':masterBusy?'确认中':'';
  const theme=m?.master===1?'nav':m?.master===2?'scm':'idle';
  if(panel.dataset.master!==theme)panel.dataset.master=theme;
  put('fcModeCurrent',modeTitle(m));
  $('fcPhase').hidden=!phase;put('fcPhase',phase);
  badge.classList.toggle('changing',!!phase);
  badge.setAttribute('aria-label','当前'+modeTitle(m)+'，'+phase+'，选择飞行模式');
  const standby=$('fcStandby');
  standby.hidden=!!ops;
  if(!ops){
   const text=phase?(modeTitle(m)+' · '+phase):!m?.master||!m?.op?'等待飞行数据':'此主模式暂无操作';
   if(standby.lastChild.textContent!==text)standby.lastChild.textContent=text
  }
  if(salvo&&$('fcSalvo').hidden&&!c.blocked)group(1);
  $('fcSalvo').hidden=!salvo;
  $('fcModes').classList.toggle('withSalvo',salvo);
  if(salvo){
   const states=c.state?.keys,reason=states?.salvo_more?.[1];
   const missing=!c.demo&&['请检查 vJoy','请检查游戏绑定'].includes(reason)&&
    !salvoButtons.some(b=>states?.[b.dataset.flightKey]?.[0]);
   $('fcSalvoKeys').hidden=missing;
   $('fcSalvoDefault').hidden=!missing;
   put('fcSalvoStatus',c.demo?'演示':missing?'默认键位':!c.state?.access?'只读':reason||'数量见 HUD');
   for(const b of salvoButtons){
    const k=b.dataset.flightKey,can=!c.modePending&&enabled(k);
    b.setAttribute('aria-disabled',String(!can));
    b.title=can?salvoLabels[k]+' · 按一次调整，数量见游戏 HUD':states?.[k]?.[1]||'等待确认'
   }
  }else if(swipe&&salvoLabels[swipe.key]){
   swipe.el.classList.remove('pressing');swipe=null
  }
  for(const b of modeButtons){
   const k=b.dataset.flightKey,[label,field,target]=modeKeys[k];
   const master=field==='master';
   const visible=master||!!ops?.includes(k);
   if(!visible&&swipe?.el===b){swipe=null;b.classList.remove('pressing')}
   b.hidden=!visible;
   const selected=!!(visible&&target&&m?.[field]===target&&m.ready);
   const pending=c.modePending===k||master&&changing&&m.master===target;
   const can=visible&&!changing&&!c.modePending&&!selected&&enabled(k);
   b.setAttribute('aria-disabled',String(!can));
   b.setAttribute('aria-busy',String(pending));
   b.setAttribute('aria-pressed',String(selected));
   const status=master?masterNames[k]:opCodes[k];
   const hint=pending?(changing?'准备中':'确认中'):master?status:selected?'已选中':
    !c.demo&&c.fresh&&!c.state?.access?'只读':!c.demo&&c.fresh&&c.state?.keys?.[k]?.[1]||(!m?.op?'—':status);
   const description=label+'，'+hint+(selected?'，当前模式':can?'，可切换':pending?'':'，当前不可切换');
   if(b.title!==description){b.title=description;b.setAttribute('aria-label',description)}
   const value=b.querySelector('.fcSwValue');
   if(value.textContent!==hint)value.textContent=hint
  }
 }
 const modeButtons=Array.from(panel.querySelectorAll('#fcMasters button,#fcModes>button'));
 const salvoButtons=Array.from(panel.querySelectorAll('#fcSalvoKeys button'));
 const otherButtons=Array.from(panel.querySelectorAll('[data-flight-key]')).filter(b=>!modeKeys[b.dataset.flightKey]&&!salvoLabels[b.dataset.flightKey]).concat(pinButtons);
 function report(){
  if(!flight)return;
  const c=current(),s=c.state,a=s?.axis||{},v=nowValue(),live=c.demo||!!axis;
  // Frame telemetry stays readable even if action permission is absent.
  refreshFlight(c.data);
  modeReadout(c);
  editPins.disabled=!c.catalog;
  for(const b of otherButtons){
   const k=b.dataset.flightKey||b.dataset.pinKey;
   if(!k)continue;
   const raw=c.demo?c.values[k]:c.fresh?s?.keys?.[k]?.[1]:null;
   const val=panelValue(k,raw),flag=signalFor(k,val);
   const on=flag==='on',off=flag==='off';
   if((b.dataset.signal||'')!==flag){
    if(flag)b.dataset.signal=flag;else delete b.dataset.signal;
    if(b.dataset.pinKey)b.querySelector('.ico').outerHTML=icon(k,flag)
   }
   if(on||off)b.setAttribute('aria-pressed',String(on));else b.removeAttribute('aria-pressed');
   const can=enabled(k),pending=c.pending.has(k);
   b.setAttribute('aria-disabled',String(!can));
   b.setAttribute('aria-busy',String(pending));
   const text=pending?'确认中':val||(c.demo?'演示':can?'点按':'—');
   const name=b.querySelector('strong').textContent;
   let hint=pending?'等待游戏确认':text;
   if(flag==='preset')hint=text+'，未确认对应系统供电';
   else if(k==='ifcs_coupled'&&!pending)hint=!can?'当前不可切换':on?'点击解除耦合':off?'点击恢复耦合':'等待游戏状态';
   else if(k==='pwr_all'&&!pending)hint=flag==='standby'?'待机，发电机在线，主要系统未供电':text+'，根据各系统供电推算';
   const description=name+'，'+hint;
   if(b.title!==description){b.title=description;b.setAttribute('aria-label',description)}
   const label=b.querySelector('.fcSwValue');if(label.textContent!==text)label.textContent=text
  }
  const disabled=!live&&!a.configured;
  placeAction(!!axis);
  selectLever();
  lever.setAttribute('aria-disabled',String(!live));lever.tabIndex=live?0:-1;
  $('axBox').classList.toggle('idle',!live);
  if(!throttle)throttleValue(v);else reverseFlag(v);
  const waiting=!c.demo&&!s?.axis;
  const readonly=!c.demo&&s&&!s.access;
  const action=c.demo?'归零':axis?'释放油门':waiting?'等待同步':readonly?'仅可查看':a.occupied?'已被接管':disabled?'连接油门轴':loading?'正在接管':'接管油门';
  if(gas.textContent!==action)gas.innerHTML=(c.demo?icons.cut:axis?'':icons.gas)+'<span>'+action+'</span>';
  gas.disabled=!!(!live&&(waiting||readonly||loading||a.occupied||!disabled&&(!c.ready||!a.available)));
  setup.disabled=waiting||loading;
  safety.hidden=!axis&&!c.demo;safety.disabled=loading;
  panel.classList.toggle('fcOwn',!safety.hidden);
  gas.classList.toggle('fcArmed',!!axis);
  if(!axis)put('axBadge',c.demo?'模拟':waiting?'等待':readonly?'只读':axisFault?'已中止':a.occupied?'占用':disabled?'未接入':!a.pilot?'非驾驶席':'待命');
  $('axBadge').classList.toggle('ready',live);
  if(!c.demo&&a.error&&/未确认|释放失败/.test(a.error))notice(a.error)
 }
 return {loadPins,cancelPins,editingPins:()=>!!pinDraft,showMode,refreshFlight,report,reset,watchResponse,onDemoChange,widget,paintWidget,
   wireSwitch:(b,k)=>wireButton(b,k,true),token:()=>axis?.token||'',active:()=>flight,
   interacting:()=>!!(throttle||knob||axis||swipe||loading),
   onDisconnect:()=>{if(axis)drop('失去油门连接，请核对游戏状态');revert()},
  getSpeed:()=>Math.abs(sim.speed)}
};
