'use strict';
const cockpitUI=(()=>{
 const ui=$('cockpit'),grid=$('keys'),banks=$('banks');
 const openBtn=smallBtn('takeDeck','操控台',toggleDeck);
 openBtn.setAttribute('aria-controls','cockpit');
 openBtn.setAttribute('aria-pressed','false');
 $('views').append(openBtn);
 const uid=()=>Array.from(crypto.getRandomValues(new Uint8Array(12)),x=>x.toString(16).padStart(2,'0')).join('');
 let screen=uid(),version=0,timer,refreshing=false,busy=false,seen=0,active='常用',page=0,arm=null,press=null;
 let awaiting=false,transaction=0;
 const stamps=new Map();
 const abortAction=smallBtn('deckAbort','取消确认',()=>{suspend();say('已取消确认')});
 $('deckBar').insertBefore(abortAction,$('deckInfo'));
 abortAction.hidden=true;
 $('deckMode').setAttribute('role','status');
 grid.setAttribute('aria-labelledby','bankTitle');
 grid.setAttribute('role','group');
 // Key repeat must never count as a second, deliberate confirmation.
 grid.addEventListener('keydown',e=>{
  if(e.repeat&&(e.key==='Enter'||e.key===' '))e.preventDefault()
 });
 const deckCount=document.createElement('span');
 deckCount.id='deckCount';$('bankTitle').after(deckCount);
 $('deckEdit').setAttribute('aria-haspopup','dialog');
 $('deckEdit').setAttribute('aria-controls','layoutEditor');
 let catalog=null,state=null,previousDemo=false,demoLayout=null,layout=[],choices=[],layoutKey='xingqiao.controls.v1',receiptUntil=0;
 // Associate every glyph by action name. Catalog order can vary by build.
 const face='M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0Z';
 const eyes='M8.5 10v1m7-1v1';
 const head='M12 3a2 2 0 1 0 0 4 2 2 0 1 0 0-4Z';
 const mic='M9 5a3 3 0 1 1 6 0v6a3 3 0 0 1-6 0ZM6 11a6 6 0 0 0 12 0M12 17v5M9 22h6';
 const dial='M3 17a10 10 0 1 1 18 0M6 8l1 1m5-4v2m6 1-1 1';
 const reticle='M15 3h6v6M3 9V3h6M3 15v6h6m6 0h6v-6';
 const target='M19 12a7 7 0 1 1-14 0 7 7 0 1 1 14 0ZM12 2v5m0 10v5M2 12h5m10 0h5';
 const visor='M4 6h16q2 0 2 3v6q0 3-3 3h-3l-4-4-4 4H5q-3 0-3-3V9q0-3 2-3Z';
 const toolHead='M4 3h16v5l-4 4H8L4 8ZM12 12v3';
 const sketches={
  emote_agree:'M7 10H3v10h4zM7 10l4-5V2q4 0 4 4l-1 3h5q3 0 2 3l-2 7q-.5 2-3 2H9l-2-1',
  emote_angry:face+'M6 8l4 2v1m8-3-4 2v1M8 17q4-4 8 0',
  emote_atease:head+'M9 21l2-6-3-4 4-2 4 2-3 4 2 6',
  emote_attention:head+'M8 16V9h8v7m-6-4v9m4-9v9',
  emote_blah:'M3 4h18v13H10l-5 4v-4H3ZM7 9h10M7 12h7',
  emote_bored:face+'M7 10h3m4 0h3M8 16h8',
  emote_bow:'M5 18v-7l8-4 3 6M9 20v-7l4-2M19 6a2 2 0 1 0 0 4 2 2 0 1 0 0-4ZM14 17l4 3 3-5',
  emote_burp:'M15 4a9 9 0 1 0-1 17M8 10h1m4 0h1M9 15q2-2 4 0M16 15h5m-4-3 3-2m-3 8 3 2',
  emote_cheer:head+'M4 4l4 7 4-2 4 2 4-7M12 10v5m-4 6 4-6 4 6',
  emote_chicken:'M7 8q4-5 10-3l2 3 3 2-4 2q-1 8-9 7l-4-3-3-7 6 3M15 7v1M9 19v3m5-3v3',
  emote_clap:'M8 19l-5-6q0-3 3-1l3 2-4-7q1-2 3 0l4 5-2-8q2-2 3 1l3 7 2-2 2 1-3 8-4 2ZM18 4l1-2m1 5 2-1',
  emote_come:'M8 4h7l4 4v5l-4 4H4m6 5-6-5 6-5',
  emote_cry:face+'M7 11l3-2m4 0 3 2M8 17q4-4 8 0M6 13v2m12-2v2',
  emote_dance:'M14 3a2 2 0 1 0 0 4 2 2 0 1 0 0-4ZM4 7l7 2 5 4 4-3M11 9l-2 6 5 1 1 6m-6-7-5 5',
  emote_disagree:'M7 14H3V4h4zM7 14l4 5v3q4 0 4-4l-1-3h5q3 0 2-3l-2-7q-.5-2-3-2H9L7 4',
  emote_failure:face+'M6 9l3 3m-3 0 3-3m6 0 3 3m0-3-3 3M9 17q3-3 6 0',
  emote_flex:'M3 15l2-8 3-4 5 2-1 4-3-1 1 6q6-6 10 0l1 4q-7 4-15 1Z',
  emote_flirt:'M12 21 4 13C-2 6 7 0 12 7c5-7 14-1 8 6Z',
  emote_gasp:face+eyes+'M10 16a2 2 0 1 0 4 0 2 2 0 1 0-4 0',
  emote_gloat:face+'M7 10h3m4-1h3M9 16q6 2 8-3',
  emote_greet:'M3 9l4-4 4 2 3-1 7 4-5 7-4 2-5-3ZM11 7l-3 4 2 2 3-2 4 4',
  emote_laugh:face+'M6 10l2-2 2 2m4 0 2-2 2 2M7 14h10a5 5 0 0 1-10 0Z',
  emote_launch:'M6 14q3-10 15-11-1 12-11 15ZM8 10H4l-2 4h4m8 3v5h-4v-4m-4 0-3 3M14 9l1 1',
  emote_point:'M6 9l4-5q3-1 2 2l-1 3h10q2 2 0 3h-6v5l-3 3H6ZM6 10H2v9h4',
  emote_rude:'M3 5h18v13H9l-5 4v-4H3ZM7 9v2m3-2v2m3-2v2m4-3v4m0 2v.2',
  emote_salute:head+'M4 4l3 5 3-3M7 20v-7l5-4 5 4v7M4 4l4-2',
  emote_sit:'M7 4a2 2 0 1 0 0 4 2 2 0 1 0 0-4ZM3 9v8h10M7 10l1 4h8l2 7h3M5 17v4',
  emote_sleep:'M4 4h7l-7 7h7m3-4h6l-6 7h6M6 15a7 7 0 0 0 10 5Q8 25 6 15Z',
  emote_smell:'M17 3l-5 10 4 1 1 5 4 2M4 8q4 0 4 4m-5 1q3 0 3 3m-4 2h3',
  emote_taunt:face+'M7 10h2m6-1 2 2-2 1M7 15h9m-5 0v2a2 2 0 1 0 4 0v-2',
  emote_threaten:'M5 13V6q2-3 4 0v3-5q2-3 4 0v5-4q2-3 4 0v5-3q2-2 3 0v8l-4 6H7L3 13q0-3 3-2l3 2h5',
  emote_wait:'M5 3h14m0 18H5M7 3v4l5 5-5 5v4m10 0v-4l-5-5 5-5V3M9 7h6',
  emote_wave:'M6 18 2 9q0-3 3-1l2 4-1-7q1-2 3-1l1 7V3q2-2 3 0v8l2-5q3-2 3 1l-1 8 3-2q3-1 2 2l-7 6H9ZM19 3l3 4',
  emote_whistle:'M14 3a9 9 0 1 0 0 18M8 10l1-1 1 1m3 0 1-1 1 1M12 14l2 1-2 1m5 0v-5l4-1m-4 6a1 1 0 1 0-2 0 1 1 0 0 0 2 0',
  transformation:'M4 3h6v6H4ZM14 15h6v6h-6ZM15 4h5v6l-3-3m-8 13H4v-6l3 3',
  ifcs_speed_limiter:dial+'M8 16h8M12 12l5-3',
  v_ifcs_speed_limiter_up:dial+'M7 17h10m-5-5v10',v_ifcs_speed_limiter_down:dial+'M7 17h10',
  ifcs_esp:reticle+'M7 12h10m-5-5v10',
  ifcs_g_safe:'M3 6l9-4 9 4v6q-1 6-9 10-8-4-9-10ZM15 9a4 4 0 1 0 0 6v-3h-3',
  ifcs_gravity_comp:'M2 18h20m-16 3h12M6 9l6-6 6 6M12 3v12',
  ifcs_prox_assist:'M3 4v16M21 4v16M7 16l5-9 5 9z',
  ifcs_stability:'M2 12h6l4 4 4-4h6M6 6h12M6 19h12',
  ifcs_wind_comp:'M3 8h11a3 3 0 1 0-3-3M6 12h13a2 2 0 1 0-2-2M2 16h10a3 3 0 1 1-3 3',
  ifcs_command_behaviour:'M9 3h6v4l-2 3v7h-2v-7L9 7ZM4 14v6h16v-6M6 11h1',
  ifcs_core:'M5 5h14v14H5ZM9 9h6v6H9ZM9 2v3m6-3v3m-6 14v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
  v_dec_scan_focus_level:reticle+'M8 12h8',v_inc_scan_focus_level:reticle+'M7 12h10m-5-5v10',
  light_amp:'M2 12q10-14 20 0-10 14-20 0ZM16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM12 3V1',
  wpn_gimbal:'M2 9h4m12 0h4M5 7v4a7 7 0 0 0 14 0V7M12 18v4m-4 0h8M12 4a5 5 0 1 0 .1 0Z',
  wpn_stagger:'M7 21V8m-4 4 4-4 4 4m6 4V3m-4 4 4-4 4 4',
  wpn_lag_pip:'M3 17h4m-2-2v4M8 14l4-4m9-3a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z',
  wpn_single_pip:target+'M12 12h.1',wpn_pip_fade:'M12 3a9 9 0 1 0 0 18m0-14v10m-5-5h10m2-6h1m0 12h-1m2-6h1',
  wpn_magnified:'M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0ZM16 16l6 6M6 10h8m-4-4v8',
  wpn_prec_lines:'M3 3l7 7m4 0 7-7M3 21l7-7m4 0 7 7M12 7v10M7 12h10',
  foip_cyclechannel:'M5 4h14M9 2v4M5 12h14M15 10v4M5 20h14M9 18v4',
  foip_pushtotalk:mic,foip_pushtotalk_proximity:mic+'M3 6v6m18-6v6',
  foip_viewownplayer:reticle+'M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0ZM7 17q5-7 10 0',
  v_flight_advanced_hud_toggle:'M2 5h20v14H2ZM5 9h3m8 0h3M9 14l3-3 3 3',
  toggle_flashlight:'M2 6h9v3L8 13v8H5v-8L2 9ZM5 3h3m7 6 5 5M15 5h7M15 13v6',
  visor_wipe:visor+'M5 13l5-5m3 4 4-4',
  headtrack_enabled:reticle+'M8 8a5 5 0 1 1 7 7v3H9v-3H6Z',
  headtrack_recenter_device:target,hmd_recenter:visor+'M12 8v4m-2-2h4',
  hmd_theater_mode_toggle:'M2 4h20v14H2ZM8 21h8M10 8l5 3-5 3Z',
  hmd_toggle:visor+'M7 9v3m10-3v3',
  v_toggle_mining_laser_type:'M5 3l5 5-3 3-5-5ZM9 10l11 11M13 6l3-3m-1 5h6M6 14l-3 3',
  v_mining_use_permanent_modifier:'M3 5h18v14H3ZM7 12h10m-5-5v10',
  tractor_beam_vehicle_decrease_distance:'M2 12h8l-4-4m4 4-4 4m16-4h-8l4-4m-4 4 4 4',
  tractor_beam_vehicle_increase_distance:'M10 12H2l4-4m-4 4 4 4m8-4h8l-4-4m4 4-4 4',
  v_salvage_toggle_gimbal_mode:toolHead+'M6 17q6 6 12 0m-1-3 2 3-2 4',
  v_salvage_reset_gimbal:'M4 8a9 9 0 1 1-1 7M4 3v6h6M12 8v8m-4-4h8',
  v_salvage_cycle_modifiers_left:'M20 12H4l7-7m-7 7 7 7',v_salvage_cycle_modifiers_right:'M4 12h16l-7-7m7 7-7 7',
  v_salvage_cycle_modifiers_structural:'M3 3h18v18H3ZM3 21 12 3l9 18M3 12h18',
  v_salvage_toggle_beam_spacing_axis:'M3 12h18m-9-9v18M8 7l4-4 4 4m1 1 4 4-4 4',
  v_salvage_decrease_beam_spacing:'M3 3l7 18M21 3l-7 18M8 4h8',
  v_salvage_increase_beam_spacing:'M10 3 3 21M14 3l7 18M8 18h8m-4-4v8',
  v_salvage_focus_disintegrate:toolHead+'M6 18h1m4 3h1m6-3h1m-6-1h1',
  v_salvage_focus_fracture:toolHead+'M4 16l5 4 3-4 3 5 5-4'
 };
 ['M10 10l3-2v8','M9 10a3 2 0 1 1 5 1l-5 5h6','M9 9q6-3 5 2l-2 1q6 4-3 4'].forEach((n,i)=>{
  sketches['v_enter_remote_turret_'+(i+1)]='M4 19V8l5-3h6l5 3v11ZM8 5V2m8 3V2'+n;
  sketches['v_mining_use_consumable'+(i+1)]='M7 5h10l2 3v12H5V8ZM8 2h8'+n
 });
 const glyph={
  gear:'gear',ifcs_coupled:'link',v_atc_request:'tower','master-mode':'swap','operator-mode':'switch',
  pwr_all:'ignition',pwr_engines:'thr',pwr_weapons:'gun',pwr_shields:'shield','quantum-drive':'qt',
  lights:'lamp',doors_lock:'lock',doors_open:'deckDoor',v_invoke_ping:'radar',v_starmap:'map',
  v_eject:'eject',v_self_destruct:'blast',v_emergency_exit:'exit',v_jettison_volatile_cargo:'cargo',
  v_flightready:'hull',vtol:'vtol',transformation:'swap',ifcs_cruise:'speed',ifcs_speed_limiter:'speed',
  v_inc_scan_focus_level:'plus',v_dec_scan_focus_level:'minus',v_ifcs_speed_limiter_up:'plus',v_ifcs_speed_limiter_down:'minus',
  v_atc_loading_area_request:'cargo',toggle_flashlight:'lamp',mobiglas:'watch',pc_pit_inventory:'cargo',
  v_toggle_docking_request:'link',v_toggle_all_portlocks:'lock',v_set_refuel_mode:'fuel',v_target_hail:'tower',
  light_amp:'lamp',toggleEquipHelmet:'helmet',visor_wipe:'helmet',v_scanning_trigger_scan:'hit'
 };
 Object.assign(iconPaths,{
  ignition:'M12 2v10M7 5a9 9 0 1 0 10 0',
  unlocked:'M4 10h16v11H4ZM7 10V7a5 5 0 0 1 10 0M12 14v3',
  doorOpen:'M3 3h18v18H3ZM7 4v16m10-16v16M10 10v4m4-4v4',
  gearUp:'M3 4h18M5 4l4 6h6l4-6M6 10h12M9 20l3-4 3 4',
  lampOff:'M10 5q12-3 12 7t-12 7ZM3 10l4 4m0-4-4 4',
  unlinked:'M9 7l3-3a5 5 0 0 1 7 7l-2 2M7 11l-2 2a5 5 0 0 0 7 7l3-3M4 4l16 16',
  tower:'M9 21l3-12 3 12M10 17h4M8 4a5 5 0 0 0 0 8m8-8a5 5 0 0 1 0 8M5 2a9 9 0 0 0 0 12m14-12a9 9 0 0 1 0 12M12 7v1',
  swap:'M3 8h17l-5-5m6 13H4l5 5',switch:'M3 12a9 9 0 1 0 3-7L3 8m0-6v6h6M12 8v8m-4-4h8',
  lamp:'M10 5q12-3 12 7t-12 7ZM2 8l5-2m-5 6l5-2m-5 6l5-2m-5 6l5-2',
  lock:'M4 10h16v11H4ZM7 10V7a5 5 0 0 1 10 0v3M12 14v3',
  deckDoor:'M3 3h18v18H3ZM12 3v18M9 10v4m6-4v4',
  map:'M2 6l7-3 6 3 7-3v15l-7 3-6-3-7 3ZM9 3v15m6-12v15',
  eject:'M12 14V2L6 8m6-6 6 6M3 13l4 8h10l4-8M7 13l2 4h6l2-4',
  blast:'M12 1l2.7 6.7L22 5l-4.4 6L23 16l-7.6.2L15 23l-4.5-5.1L4 21l2-7-5-3 7-1Z',
  exit:'M11 3H4v18h7m-1-9h12l-5-5m5 5-5 5',
  cargo:'M3 7l9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5M12 12v10M7 5l10 5',
  plus:'M4 12h16M12 4v16',minus:'M4 12h16',
  watch:'M7 6l2-5h6l2 5m0 12-2 5H9l-2-5M5 6h14v12H5Zm4 4h6m-6 4h3',
  helmet:'M3 12a9 9 0 0 1 18 0v6l-5 3H8l-5-3ZM5 11h14l-3 5H8Z',
  grid:'M3 3h7v7H3ZM14 3h7v7h-7ZM3 14h7v7H3ZM14 14h7v7h-7Z',
  tool:'M15 3l-3 5 4 4 5-3q1 7-7 6l-6 6a3 3 0 0 1-5-4l7-6Q8 3 15 3Z',
  hand:'M7 12V5q2-4 4 0v5-7q2-3 4 0v8-6q2-2 3 0v7-4q2-2 3 0v8l-4 6H9L2 12q1-3 5 0Z',
  deckEdit:'M4 5h8M18 5h2M4 12h2M12 12h8M4 19h9M19 19h1M13 3h4v4h-4zM7 10h4v4H7zM14 17h4v4h-4z',
  deckSearch:'M18 10A7 7 0 1 1 4 10a7 7 0 0 1 14 0ZM16 15l5 6',
  deckAdd:'M5 12h14M12 5v14'
 });
 $('deckEdit').insertAdjacentHTML('afterbegin',ico('deckEdit'));
 const groupIcon={'常用':'grid','飞行':'hull','能源':'power','战术':'hit','通讯':'tower','人物':'helmet','作业':'tool','社交':'hand','应急':'alert'};
 function icon(k,flag=''){
  const other=Object.keys(catalog?.groups||{}).find(n=>catalog.groups[n].includes(k));
  const alt=flag==='off'?{gear:'gearUp',lights:'lampOff',doors_lock:'unlocked',ifcs_coupled:'unlinked'}[k]:flag==='on'&&k==='doors_open'?'doorOpen':null;
  const svg=!alt&&Object.hasOwn(sketches,k)?'<svg aria-hidden="true" class="ico" viewBox="0 0 24 24"><path d="'+sketches[k]+'"/></svg>':
   ico(alt||glyph[k]||groupIcon[other]||'grid');
  return flag==='off'&&!alt&&k!=='doors_open'?svg.replace('</svg>','<path d="M3 3l18 18" stroke-width="2.1"/></svg>'):svg
 }
 const flightSwitches={ifcs_coupled:'矢量耦合',pwr_all:'总电源',pwr_engines:'引擎供电',pwr_shields:'护盾供电',pwr_weapons:'武器供电'};
 const salvoLabels={salvo_less:'齐射 −1',salvo_more:'齐射 +1',salvo_reset:'重置齐射'};
 // Keep previously saved custom bindings readable, but retire the unavailable controls from the picker.
 const retired=new Set(['ifcs_cruise','ifcs_speed_limiter','v_ifcs_speed_limiter_down','v_ifcs_speed_limiter_up']);
 const switchChecks=new Map();
 // Flight page choices use the two independent enums returned by the SDK.
 const modeKeys={
  mode_nav:['NAV','master',1],mode_scm:['SCM','master',2],
  mode_flight:['正常飞行','op',2],mode_quantum:['量子','op',8],
  mode_scan:['扫描','op',6],mode_guns:['机炮','op',3],mode_missile:['导弹','op',5]
 };
 const modeTitle=m=>{
  const master=['','NAV','SCM','隐身'][m?.master];
  const op=({1:'待机',2:'飞行',3:'机炮',4:'炮塔',5:'导弹',6:'扫描',7:'采矿',8:'量子',9:'加油',11:'回收'})[m?.op];
  return [master,op].filter(Boolean).join(' · ')||'飞行模式'
 };
 let demoModes={master:2,op:3,ready:true};
 function demoSelect(k){
  const [label,field,target]=modeKeys[k];
  if(field==='master'&&demoModes.master!==target)demoModes.op=target===1?2:3;
  demoModes[field]=target;
  say('演示 · '+label+'，未发送')
 }
 const pendingMode=()=>Array.from(switchChecks.keys()).find(k=>modeKeys[k]);
 const switchPair=k=>k==='pwr_all'?['已关','已启动','待机']:k==='ifcs_coupled'?pairs[3]:
   k==='doors_lock'?pairs[1]:['gear','vtol','transformation'].includes(k)?pairs[2]:
   (flightSwitches[k]||catalog?.widgets?.[k]?.includes('switch'))?pairs[0]:[];
 const operation=(k,before)=>k==='ifcs_coupled'?(before==='已耦合'?'解除耦合':'恢复耦合'):flightSwitches[k]||catalog?.labels[k];
 let messageId=0;
 function say(t,ms=2000){
  const id=++messageId;
  receiptUntil=Date.now()+ms;put('receipt',t);
  // A change of throttle can dismiss its previous zero receipt only.
  return ()=>{if(messageId===id){receiptUntil=0;paint()}}
 }
 function checkSwitches(data){
  for(const [k,test] of switchChecks){
   const value=data.keys[k]?.[1],name=modeKeys[k]?.[0]||operation(k,test.before);
   let result;
   if(!data.access||data.scope!==test.scope||data.status!=='可操作')result=name+' · 状态已变，未确认';
   else if(modeKeys[k]){
    const [,field,target]=modeKeys[k],m=data.modes;
    if(field==='op'&&m?.master!==test.master)result=name+' · 主模式已变，未确认';
    else if(m?.ready&&m[field]===target)result='当前模式 · '+modeTitle(m);
    else if(k==='mode_missile'&&m?.ready&&m.op&&m.op!==test.before)result='未进入导弹 · '+modeTitle(m);
    else if(performance.now()>=test.until)result=name+'未确认 · '+modeTitle(m);
    else continue
   }
   else if(['收起中','放下中'].includes(value)&&performance.now()<test.until)continue;
   else if(!switchPair(k).includes(value))result=name+' · 状态未回传';
   else if(test.expected.includes(value))result=(flightSwitches[k]||name)+' · '+value;
   else if(performance.now()>=test.until)result=name+'未确认 · 游戏仍显示'+value;
   else continue;
   switchChecks.delete(k);
   // Never overwrite a more recent command, disconnection or safety message.
   if(test.id===messageId&&!arm)say(result,3400)
  }
 }
 function stopArm(){
  arm=null;press=null;receiptUntil=0;abortAction.hidden=true
 }
 function resetView(){
  switchChecks.clear();instruments.reset();awaiting=false;
  const prior=screen;screen=uid();version++;busy=false;refreshing=false;clearTimeout(timer);stopArm();seen=0;
  if(state)request('cancel',{},prior).catch(()=>{});
  state=null
 }
 async function request(op,extra={},which=screen){
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),op==='tap'?4200:op==='axis'&&extra['X-Axis-Op']==='set'?950:2000);
  try{
   const res=await fetch('/deck/'+op,{method:'POST',cache:'no-store',signal:controller.signal,
     keepalive:op==='cancel'||extra['X-Axis-Op']==='release',headers:{'X-Bridge':key,'X-Screen':which,...extra}});
   if(!res.ok)throw Error();
   return await res.json()
  }finally{clearTimeout(timeout)}
 }
 function menu(){
  for(const name of Object.keys(catalog.groups)){
   // Flight remains a source in the layout editor, not a second navigation target.
   if(name==='飞行')continue;
   const b=smallBtn('','',()=>go(name,0));b.removeAttribute('id');b.dataset.bank=name;
   b.innerHTML=ico(groupIcon[name])+'<span></span>';b.lastChild.textContent=name;banks.append(b)
  }
 }
 function toggleDeck(){
  if(!ui.hidden&&!instruments.active()){close();return}
  if(pane==='flight'||pane==='task')choose(pane==='task'&&taskReturn!=='flight'?taskReturn:'status');
  open(false)
 }
 // Both pages share one action session. Only the header owns flight navigation.
 function navigate(next){
  if(next==='flight'&&!ui.hidden&&instruments.active())return;
  close();
  if(next==='flight')open(true)
 }
 function open(flying){
  previousDemo=demo;ui.hidden=false;$('console').classList.add('inDeck');
  ui.setAttribute('aria-label',flying?'飞行仪表与操控':'中文虚拟驾驶舱');
  banks.hidden=flying;
  openBtn.setAttribute('aria-pressed',String(!flying));
  for(const item of document.querySelectorAll('[data-pane]'))item.setAttribute('aria-pressed',String(flying&&item.dataset.pane==='flight'));
  resetView();instruments.showMode(flying);draw();update()
 }
 function close(){
  if(ui.hidden)return;
  if(editor.open)editor.close();
  ui.hidden=true;$('console').classList.remove('inDeck');openBtn.setAttribute('aria-pressed','false');
  for(const item of document.querySelectorAll('[data-pane]'))item.setAttribute('aria-pressed',String(item.dataset.pane===pane));
  resetView();instruments.showMode(false);grid.replaceChildren();
  if(active==='应急'){active='常用';page=0}
 }
 function go(group,p){
  if(ui.hidden||instruments.active())return;
  active=group;page=p;resetView();draw();update()
 }
 $('bankPrev').onclick=()=>go(active,(page+choices.length-1)%choices.length);
 $('bankNext').onclick=()=>go(active,(page+1)%choices.length);
 // A layout change on the instrument page never reopens or reclaims the axis.
 const portrait=matchMedia('(max-aspect-ratio:11/10), (max-width:565px) and (min-height:440px)');
 portrait.addEventListener('change',()=>{if(!ui.hidden&&!instruments.active())go(active,0)});
 const visibleLayout=()=>demo&&demoLayout?demoLayout:layout;
 function modeChanged(){
  previousDemo=demo;demoLayout=null;instruments.onDemoChange();
  stamps.clear();demoModes={master:2,op:3,ready:true};
  Object.assign(demoValues,initialValues);
  if(editor.open)editor.close();
  if(!ui.hidden){page=0;stopArm();draw()}
 }
 window.addEventListener('mfd-pairing-locked',modeChanged);
 function draw(){
  grid.replaceChildren();
  if(instruments.active()){
   ui.classList.remove('emergency','paged');
   for(const id of ['deckEdit','bankPrev','bankNext','deckPage'])$(id).hidden=true;
   put('bankTitle','飞行');put('deckCount','');
   paint();return
  }
  if(!catalog){
   for(const id of ['deckEdit','bankPrev','bankNext','deckPage'])$(id).hidden=true;
   put('deckMode','读取面板…');put('receipt','正在同步按键与权限');
   return
  }
  for(const b of banks.children)b.setAttribute('aria-pressed',String(b.dataset.bank===active));
  const slots=(active==='常用'?visibleLayout():catalog.groups[active].map(k=>[k,1])).filter(([k])=>!retired.has(k));
  const columns=portrait.matches?3:5;
  choices=[[]];let count=0;
  for(const [k,span,style] of slots){
   if(count%columns+span>columns)count+=columns-count%columns;
   if(count+span>15){choices.push([]);count=0}
   choices[choices.length-1].push([k,span,style]);count+=span
  }
  if(page>=choices.length)page=0;
  ui.classList.toggle('paged',choices.length>1);
  put('bankTitle',active==='应急'?'应急操作':active+'面板');
  put('deckCount',slots.length+' 项');
  ui.classList.toggle('emergency',active==='应急');
  put('deckPage',(page+1)+' / '+choices.length);
  for(const id of ['bankPrev','bankNext','deckPage'])$(id).hidden=choices.length===1;
  $('deckEdit').hidden=active!=='常用';
  grid.classList.toggle('critical',active==='应急');grid.scrollTop=0;
  for(const [k,wide,style] of choices[page]){
   if(style==='dial'||style==='slide'){
    const w=instruments.widget(k,style);w.classList.toggle('wide',wide===2);grid.append(w);continue
   }
   const b=document.createElement('button');
   b.type='button';b.dataset.key=k;b.className='pad'+(isDanger(k)?' danger':'')+(wide===2?' wide':'');
   b.innerHTML=icon(k)+'<strong></strong><span class="readout"></span>';
   b.querySelector('strong').textContent=catalog.labels[k];
   if(style==='switch'){
    b.classList.add('rocker');instruments.wireSwitch(b,k);grid.append(b);continue
   }
   b.addEventListener('pointerdown',e=>{
    if(e.isPrimary&&e.button===0&&!press){
     press={b,when:performance.now(),x:e.clientX,y:e.clientY,id:e.pointerId,nonce:state?.nonce,demo};
     b.setPointerCapture(e.pointerId)
    }
   });
   b.onpointercancel=b.onlostpointercapture=e=>{if(e.pointerId===press?.id)press=null};
   b.onpointermove=e=>{if(press?.id===e.pointerId&&Math.hypot(press.x-e.clientX,press.y-e.clientY)>20)press=null};
   b.onpointerup=e=>{
    if(e.pointerId!==press?.id)return;
    const a=press;press=null;
    if(!a||a.id!==e.pointerId||a.b!==b||a.demo!==demo||a.nonce!==state?.nonce||Math.hypot(a.x-e.clientX,a.y-e.clientY)>20||document.elementFromPoint(e.clientX,e.clientY)?.closest('button')!==b)return;
    tap(k,Math.round(performance.now()-a.when))
   };
   b.onclick=e=>{if(e.isTrusted&&e.detail===0&&!e.pointerType)tap(k,0)};
   grid.append(b)
  }
  paint()
 }
 const isDanger=k=>catalog.danger.includes(k);
 const demoValues={gear:'已收起',lights:'已开',doors_open:'已关',doors_lock:'已锁',ifcs_coupled:'已耦合','master-mode':'战斗','operator-mode':'飞行','quantum-drive':'待机',pwr_all:'已启动',pwr_engines:'已开',pwr_shields:'已开',pwr_weapons:'已开'};
 Object.assign(demoValues,{ifcs_cruise:'已关',ifcs_speed_limiter:'已开',vtol:'已收起',transformation:'已收起',
  ifcs_esp:'已开',ifcs_g_safe:'已开',ifcs_gravity_comp:'已开',ifcs_prox_assist:'已关',
  ifcs_stability:'已开',ifcs_wind_comp:'已开',ifcs_command_behaviour:'已关',ifcs_core:'已开'});
 const initialValues={...demoValues};
 const pairs=[['已关','已开'],['未锁','已锁'],['已收起','已放下'],['已解耦','已耦合']];
 // A stored preference is not evidence that its subsystem is powered.
 function panelValue(k,raw){
  if(!raw||(!k.startsWith('ifcs_')&&!k.startsWith('wpn_')))return raw;
  const read=key=>demo?demoValues[key]:state?.keys?.[key]?.[1];
  const supply=read(k.startsWith('wpn_')?'pwr_weapons':'pwr_engines');
  if(read('pwr_all')==='已启动'&&supply==='已开')return raw;
  return ({'已开':'预设开','已关':'预设关','已耦合':'预设耦合','已解耦':'预设解耦'})[raw]||raw
 }
 function signalFor(k,val){
  if(k==='pwr_all'&&val==='待机')return 'standby';
  if(k==='pwr_all'&&val==='已启动')return 'on';
  const pair=pairs.find(a=>a.includes(val));
  if(pair)return val===pair[1]?'on':'off';
  if(['放下中','收起中'].includes(val))return 'moving';
  return val?.startsWith('预设')?'preset':''
 }
 function indicator(b,k,val){
  const flag=signalFor(k,val);
  if((b.dataset.signal||'')===flag)return;
  if(flag)b.dataset.signal=flag;else delete b.dataset.signal;
  if(flag==='on'||flag==='off')b.setAttribute('aria-pressed',String(flag==='on'));else b.removeAttribute('aria-pressed');
  const svg=b.querySelector('.ico');
  if(svg)svg.outerHTML=icon(k,flag)
 }
 function paint(){
  if(ui.hidden)return;
  if(!catalog){
   if(instruments.active()){
    put('deckMode','等待面板');put('receipt','仅读取飞行数据，正在同步操作权限');
    instruments.report()
   }
   return
  }
  if(arm&&arm.end<=Date.now())stopArm();
  const fresh=state&&performance.now()-seen<1900;
  const available=fresh&&state.access&&state.status==='可操作';
  const mode=demo?'演示 · 不发送':state&&!fresh?'遥测过期':state?.status||'正在同步';
  put('deckMode',mode);$('deckMode').className=demo?'warn':available?'enabled':'';
  abortAction.hidden=!arm;
  $('deckBar').classList.toggle('isArmed',!!arm);
  if(Date.now()>=receiptUntil)put('receipt',arm?'再次点选「'+catalog.labels[arm.key]+'」确认':demo?'演示中，触摸不会操作游戏':!state?'正在同步…':!state.access?'只读 · 请在电脑的「手机 / 平板」允许操作':state.status==='游戏未开放动作'?'请在游戏设置开启 Game Telemetry Actions':!available?'等待游戏遥测':active==='应急'?'同一键再次确认，4 秒后取消':'点按操作 · 长按键在松开后发送');
  instruments.report();
  if(instruments.active()&&available&&!demo&&Date.now()>=receiptUntil){
   const hint=state.axis?.options?.sense?.startsWith('center')?'半程 · 杆底归零 · 慢推吸附，快推跨挡':'中位归零 · 每 25% 一挡 · 慢推吸附，快推跨挡';
   put('receipt',state.axis?.mine&&state.axis.keyOverride?'键盘优先 · 松开 W / S 后恢复油门':state.axis?.mine&&state.axis.value&&state.axis.keyReturn?'W / S 临时加减速 · 松开恢复油门':state.axis?.configured?hint:state.axis?.occupied?'油门已在其他屏幕接管':'接入油门轴后可使用推杆 · 电源与飞行按键可单独操作')
  }
  const data=demo?sample:last;
  const info=$('deckInfo'),prefix=data?.ship?shipCaption(data.ship,data.maker)+'　'+(instruments.active()?'':fix(data.speed,0,' m/s')+'　')+'护盾 ':'';
  if(!prefix){if(info.firstChild)info.replaceChildren()}
  else{
   if(!info.lastElementChild)info.replaceChildren(document.createTextNode(''),document.createElement('span'));
   if(info.firstChild.nodeValue!==prefix)info.firstChild.nodeValue=prefix;
   const reading=info.lastElementChild;
   if(reading.textContent!==pct(data.shield))reading.textContent=pct(data.shield);
   reading.style.color=vitalColor(data.shield)
  }
  let allTap=grid.childElementCount>0;
  for(const b of grid.children){
   if(b.classList.contains('fcMini')){instruments.paintWidget(b);allTap=false;continue}
   const k=b.dataset.key,[can,v,hold]=state?.keys?.[k]||[];
   const isArmed=k===arm?.key;
   const val=panelValue(k,demo?demoValues[k]:fresh?v:null);
   b.classList.toggle('armed',isArmed);
   indicator(b,k,val);
   b.setAttribute('aria-disabled',String(!demo&&(!available||!can)));
   let text=isArmed?'再按确认 · '+Math.ceil((arm.end-Date.now())/1000)+'s':(val||(!demo&&!state?.access?'只读':isDanger(k)?'二次确认':demo?'演示':!available?'—':hold?'可长按':'点按'));
   if(switchChecks.has(k))text='确认中';
   if(text!=='点按')allTap=false;
   if(b.querySelector('.readout').textContent!==text)b.querySelector('.readout').textContent=text
  }
  grid.classList.toggle('tapOnly',allTap)
 }
 async function update(){
  // Keep renewing an actual owner's lease while a native action is in flight.
  // A read started before the action cannot replace the post-action nonce.
  if(ui.hidden||document.hidden||refreshing||busy&&!instruments.token()||blocked())return;
  clearTimeout(timer);
  const v=version,tx=transaction;refreshing=true;
  try{
   const token=instruments.token();
   const data=await request('state',{'X-Catalog':catalog?'0':'1','X-Flight':instruments.active()?'1':'0',
    ...(token?{'X-Axis-Token':token}:{})});
   if(v!==version||token!==instruments.token())return;
   if(!data.keys){switchChecks.clear();state=null;awaiting=false;instruments.onDisconnect();say(data.feedback||'等待操控台状态');return}
   instruments.watchResponse(data,token);
   if(tx!==transaction||busy)return;
   if(!catalog){
    catalog={groups:data.groups,labels:data.labels,danger:data.danger,widgets:data.widgets||{},adjustments:data.adjustments||{},modePanels:data.modePanels||{}};
    layout=catalog.groups['常用'].map(k=>[k,1]);
    try{const arr=JSON.parse(localStorage.getItem(layoutKey));if(Array.isArray(arr)&&arr.length&&arr.length<=45&&arr.every(x=>Array.isArray(x)&&typeof x[0]==='string'&&Object.hasOwn(catalog.labels,x[0])&&[1,2].includes(x[1])&&(x.length===2||x.length===3&&catalog.widgets[x[0]]?.includes(x[2])))&&new Set(arr.map(x=>x[0])).size===arr.length)layout=arr}catch(_){}
    if(!lanMode&&data.layout)layout=data.layout;
    instruments.loadPins(data.pins);
    menu();draw()
   }
   if(state?.access&&!data.access){stopArm();say('电脑已撤销操作权限')}
   else if(state&&!state.access&&data.access&&!demo)say('电脑已允许操作',1400);
   if(!demo&&state&&arm&&data.nonce!==state.nonce&&arm.bound)stopArm();
   if(arm)arm.bound=true;
   if(!demo&&data.status!=='可操作')arm=null;
   state=data;seen=performance.now();awaiting=false;checkSwitches(data)
  }catch(_){
   if(v===version){
    switchChecks.clear();stopArm();state=null;awaiting=false;say('连接中断，操作已暂停');instruments.onDisconnect();
    if(!catalog){
     put('deckMode','等待连接');
     put('receipt','操控台暂不可用，正在重试。')
    }
   }
  }
  finally{if(v===version){refreshing=false;paint();timer=setTimeout(update,450)}}
 }
 async function tap(k,ms){
  // Server confirmation accepts a separate press only after 450 ms.
  const salvo=salvoLabels[k],cooldown=salvo?250:arm?.key===k?460:360;
  if(document.hidden||blocked()||ui.hidden||!catalog||instruments.editingPins())return;
  const mode=modeKeys[k],priorKey=mode?pendingMode():k,pending=switchChecks.get(priorKey);
  if(salvo){
   const m=demo?demoModes:state?.modes;
   if(!instruments.active()||pendingMode()||m?.master!==2||!m.ready||m.op!==modeKeys.mode_missile[2])return
  }
  if(mode&&mode[1]==='op'){
   const m=demo?demoModes:state?.modes;
   if(!m?.ready||!catalog.modePanels[m.master]?.includes(k))return
  }
  if(pending){say((modeKeys[priorKey]?.[0]||operation(k,pending.before))+' · 等待游戏确认',2500);pending.id=messageId;return}
  if(busy||!demo&&awaiting){say('正在确认上一操作，请稍候',700);return}
  if(performance.now()-(stamps.get(k)??-500)<cooldown){say('操作间隔过短',470);return}
  stamps.set(k,performance.now());
  if(arm&&arm.end<=Date.now())stopArm();
  const previous=arm;arm=null;
  const label=salvo||mode?.[0]||flightSwitches[k]||catalog.labels[k];
  if(demo){
   if(salvo)say('演示 · '+label+'，未发送');
   else if(k==='pwr_all'){const value=demoValues[k]==='已启动'?'已关':'已启动';demoValues[k]=value;
    for(const child of ['pwr_engines','pwr_shields','pwr_weapons'])demoValues[child]=value==='已启动'?'已开':'已关';
    say('演示 · '+label+'，未发送')
   }
   else if(mode)demoSelect(k);
   else if(isDanger(k)&&previous?.key!==k){arm={key:k,end:Date.now()+4000};receiptUntil=0}
   else{const pair=pairs.find(a=>a.includes(demoValues[k]));if(pair)demoValues[k]=pair[1-pair.indexOf(demoValues[k])];say('演示 · '+label+'，未发送')}
   paint();return
  }
  if(!state?.access||state.status!=='可操作'||!state.keys?.[k]?.[0]||performance.now()-seen>=1900){
    if(flightSwitches[k]&&state?.access&&performance.now()-seen<1900){
     const reason=state.status==='游戏未开放动作'?'请开启 Game Telemetry Actions':state.status!=='可操作'?state.status:
       state.keys[k]?.[1]==='未登舰'?'请先登舰':state.keys[k]?.[1]==='不可用'?'当前飞行状态不可用，游戏未开放切换':switchPair(k).includes(state.keys[k]?.[1])?'游戏未开放此操作':'当前不可用';
     say((k==='ifcs_coupled'&&switchPair(k).includes(state.keys[k]?.[1])?operation(k,state.keys[k][1]):label)+' · '+reason,3100);paint();return
    }
    say(!state?'连接中断':!state.access?'请在电脑上允许此设备操作':performance.now()-seen>1900?'遥测过期，已取消':pairs.some(a=>a.includes(state.keys[k]?.[1]))?'当前不可操作':state.keys[k]?.[1]||'当前不可用');paint();return
  }
  const before=mode?state.modes?.[mode[1]]:state.keys[k][1],scope=state.scope,master=state.modes?.master;
  const v=version;transaction++;busy=true;awaiting=true;clearTimeout(timer);
  if(instruments.token())timer=setTimeout(update,400);
  const h={'X-Button':k,'X-Nonce':state.nonce,'X-Hold':String(Math.min(ms,10000))};
  if(salvo&&instruments.token())h['X-Axis-Token']=instruments.token();
  if(previous?.key===k&&previous.proof)h['X-Confirm']=previous.proof;
  say(label+' · 等待回执…');paint();
  try{
   const ans=await request('tap',h);if(v!==version)return;
   if(ans.confirm){arm={key:k,end:Date.now()+4000,proof:ans.confirm};receiptUntil=0}
   else if(mode&&ans.feedback==='已发送'){
    const wait=mode[1]==='master'?12000:3500;
    say(label+' · 等待游戏确认',wait+600);
    switchChecks.set(k,{before,scope,master,id:messageId,until:performance.now()+wait})
   }
   else if(ans.feedback==='已发送'&&switchPair(k).includes(before)){
    const wait=['gear','vtol','transformation','doors_open'].includes(k)?6000:3000;
    const expected=k==='pwr_all'?(before==='已启动'?['已关','待机']:['已启动']):switchPair(k).filter(v=>v!==before);
    say(operation(k,before)+' · 等待游戏确认',wait+500);
    switchChecks.set(k,{before,expected,scope,id:messageId,until:performance.now()+wait})
   }
   else say(label+' · '+(ans.feedback||'未确认'))
  }catch(_){if(v===version)say('未收到回执，请先核对游戏状态')}
  finally{if(v===version){transaction++;busy=false;paint();update()}}
 }
 function suspend(){
  if(!ui.hidden){resetView();paint();if(!document.hidden&&!editor.open)update()}
 }
 document.addEventListener('visibilitychange',suspend);
 // Opening a modal must invalidate a pending first receipt, not just the visible warning.
 const blocked=()=>!!document.querySelector('dialog[open]');
 new MutationObserver(records=>{
  if(ui.hidden||!records.some(r=>r.target.tagName==='DIALOG'&&r.target!==editor))return;
  if(records.some(r=>r.oldValue===null)){resetView();paint()}
  if(!blocked()&&!document.hidden)update()
 }).observe(document.body,{subtree:true,attributes:true,attributeFilter:['open'],attributeOldValue:true});
 window.addEventListener('blur',()=>{press=null;if(arm||busy||instruments.interacting())suspend()});
 window.addEventListener('pagehide',()=>{if(!ui.hidden)resetView()});
 window.addEventListener('pageshow',e=>{if(e.persisted&&!ui.hidden)suspend()});
 document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!ui.hidden&&!document.querySelector('dialog[open]')){
   if(instruments.editingPins()){instruments.cancelPins();return}
   if(arm)abortAction.click();else if(instruments.active())choose('status');else close()
  }
 });
 for(const id of ['demo','scene','share'])if($(id))$(id).addEventListener('click',suspend);
 setInterval(()=>{if(!ui.hidden){if(previousDemo!==demo){previousDemo=demo;suspend()}paint()}},200);
 const editor=document.createElement('dialog');editor.id='layoutEditor';document.body.append(editor);
 editor.setAttribute('aria-labelledby','layoutTitle');
 editor.innerHTML='<div class="xqWindowHead">'+ico('deckEdit')+'<strong id="layoutTitle">编辑常用面板</strong><button id="editClose">取消</button></div>'+
  '<div id="editWork"><section><h3>我的按键 <small id="slotCount" role="status"></small></h3>'+
  '<div id="slots" role="group" aria-label="常用按键，选择后可移动或更改宽度"></div>'+
  '<div class="edActions"><button id="leftSlot">前移</button><button id="rightSlot">后移</button><button id="resizeSlot">加宽</button><button id="removeSlot">移除</button></div></section>'+
  '<section><h3>添加按键</h3><label class="edSearch">'+ico('deckSearch')+'<input id="editFilter" type="search" aria-label="搜索全部按键" placeholder="搜索全部按键" maxlength="36" autocomplete="off"></label>'+
  '<select id="sourceGroup" aria-label="选择来源分组"></select><div id="sourceKeys" role="group" aria-label="可添加的按键"></div></section></div>'+
  '<div class="edActions edSave"><button id="defaults">恢复初始布局</button><small>编辑时不会向游戏发送指令</small><button id="saveLayout">保存布局</button></div>';
 const instruments=createFlightDeck({request,dispatch:tap,notice:say,repaint:paint,icon,modeKeys,modeTitle,salvoLabels,panelValue,signalFor,retired,lanMode,current:()=>{
  const fresh=!!state&&performance.now()-seen<1900;
  return {group:active,screen,catalog,state,demo,values:demoValues,pending:switchChecks,fresh,data:demo?sample:last,busy:busy||awaiting&&!demo,
    modes:demo?demoModes:fresh?state?.modes:null,modePending:pendingMode(),
    visible:!ui.hidden&&!document.hidden,blocked:blocked(),ready:fresh&&state.access&&state.status==='可操作'}
 }});
 let draft=[],selected=0;
 const styleNames={key:'按键',switch:'拨杆',dial:'旋钮',slide:'滑块'};
 const styles=document.createElement('select');styles.id='slotStyle';styles.setAttribute('aria-label','控件样式');
 $('resizeSlot').after(styles);
 styles.onchange=()=>{const t=draft[selected];if(!t)return;t.length=2;if(styles.value!=='key')t.push(styles.value);edit(true)};
 function sources(){
  const query=$('editFilter').value.trim().toLowerCase();
  $('sourceGroup').hidden=!!query;
  const source=query?Object.keys(catalog.labels).filter(k=>catalog.labels[k].toLowerCase().includes(query)):catalog.groups[$('sourceGroup').value];
  const keys=source.filter(k=>!retired.has(k));
  const current=document.activeElement?.dataset.addKey;
  const list=$('sourceKeys');
  list.replaceChildren(...keys.map(k=>{
   const b=smallBtn('',catalog.labels[k],()=>{draft.push([k,1]);selected=draft.length-1;edit(true)});
   b.removeAttribute('id');b.dataset.addKey=k;
   if(isDanger(k))b.classList.add('danger');
   const added=draft.some(a=>a[0]===k);
   b.insertAdjacentHTML('afterbegin',ico(added?'grid':'deckAdd'));
   b.disabled=added||draft.length>=45;
   if(b.disabled)b.title=added?'已添加':'最多添加 45 个按键';
   return b
  }));
  if(!keys.length)list.textContent='没有符合的按键';
  if(current){
   const options=[...list.children],i=options.findIndex(b=>b.dataset.addKey===current);
   const next=options.slice(i).concat(options.slice(0,i)).find(b=>!b.disabled);
   (next||$('editFilter')).focus({preventScroll:true})
  }
 }
 function edit(reveal=false){
  put('slotCount',draft.length+' / 45');
  const inSlots=$('slots').contains(document.activeElement);
  $('slots').replaceChildren(...draft.map(([k,n,style],i)=>{
   const label=style?(catalog.adjustments[k]?.[1]||catalog.labels[k])+' · '+styleNames[style]:catalog.labels[k];
   const b=smallBtn('',label,()=>{selected=i;edit()});
   b.removeAttribute('id');b.setAttribute('aria-pressed',String(i===selected));b.classList.toggle('wide',n===2);
   if(isDanger(k))b.classList.add('danger');
   b.insertAdjacentHTML('afterbegin',icon(k));
   if(n===2)b.setAttribute('aria-label',label+'，双倍宽度');
   return b
  }));
  const slot=$('slots').children[selected];
  const row=draft[selected],options=row?catalog.widgets[row[0]]||[]:[];
  styles.replaceChildren(...['key',...options].map(mode=>new Option(styleNames[mode],mode)));
  styles.value=row?.[2]||'key';styles.disabled=!options.length;
  styles.title=options.length?'选择控件样式':'此动作只支持按键';
  if(inSlots)slot?.focus({preventScroll:true});
  if(slot&&reveal)slot.scrollIntoView({block:'nearest'});
  $('leftSlot').disabled=!selected;$('rightSlot').disabled=selected>=draft.length-1;
  $('resizeSlot').disabled=$('removeSlot').disabled=!draft.length;
  $('saveLayout').disabled=!draft.length;put('resizeSlot',draft[selected]?.[1]===2?'标准宽':'加宽');
  sources()
 }
 $('deckEdit').onclick=()=>{
  if(!catalog)return;
  put('saveLayout',demo?'应用到演示':'保存布局');
  editor.querySelector('.edSave small').textContent=demo?'仅本次演示生效，返回实时后还原':'编辑时不会向游戏发送指令';
  editor.showModal();suspend();draft=visibleLayout().map(a=>a.slice());selected=0;
  $('editFilter').value='';$('editWork').scrollTop=0;$('slots').scrollTop=0;$('sourceKeys').scrollTop=0;
  $('sourceGroup').replaceChildren(...Object.keys(catalog.groups).map(n=>new Option(n,n)));
  $('sourceGroup').value=Object.keys(catalog.groups).find(n=>catalog.groups[n].some(k=>!retired.has(k)&&!draft.some(([x])=>x===k)))||'常用';
  edit()
 };
 $('sourceGroup').onchange=$('editFilter').oninput=()=>{$('sourceKeys').scrollTop=0;sources()};
 $('editClose').onclick=()=>editor.close();
 editor.onclose=()=>{if(!ui.hidden)suspend()};
 $('defaults').onclick=()=>{draft=catalog.groups['常用'].map(k=>[k,1]);selected=0;edit()};
 for(const [id,d] of [['leftSlot',-1],['rightSlot',1]])$(id).onclick=()=>{const [slot]=draft.splice(selected,1);selected+=d;draft.splice(selected,0,slot);edit(true)};
 $('removeSlot').onclick=()=>{draft.splice(selected,1);selected=Math.max(0,selected-1);edit(true)};
 $('resizeSlot').onclick=()=>{draft[selected][1]=3-draft[selected][1];edit(true)};
 $('saveLayout').onclick=()=>{
  if(demo){demoLayout=draft;page=0;draw();editor.close();say('仅本次演示生效，返回实时后还原');return}
  layout=draft;page=0;draw();editor.close();
  const serial=JSON.stringify(layout);
  try{localStorage.setItem(layoutKey,serial)}catch(_){if(lanMode)say('当前页面已应用，浏览器未允许保存')}
  if(!lanMode)request('layout',{'X-Layout':serial}).then(r=>say(r.saved?'本机布局已保存':'仅当前窗口已应用')).catch(()=>say('本机布局未能保存'))
 };
 async function openRequestedFlight(){
  if(lanMode||document.hidden||blocked()||instruments.active())return;
  const gen=version;
  try{
   const r=await request('launch');
   if(!r.flight||gen!==version||document.hidden||blocked()||instruments.active()||busy||arm||press)return;
   choose('flight')
  }catch(_){/* The panel remains available from the regular menu. */}
 }
 if(!lanMode){
  window.addEventListener('load',openRequestedFlight,{once:true});
  window.addEventListener('focus',openRequestedFlight)
 }
 return {navigate,modeChanged,refreshFlight:instruments.refreshFlight,
  // Other dialogs suspend the active page. Unpairing also hides the console.
  close:()=>instruments.active()&&!$('console').hidden?suspend():close()}
})();
