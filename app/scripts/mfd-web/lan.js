'use strict';
const lanMode=document.documentElement.dataset.lan==='true';
if(lanMode)document.getElementById('bootRetry').onclick=e=>{e.preventDefault();location.reload()};
let key='',pollTimer,misses=0,sharingTimer,requestSeq=0,qrStamp='',currentArt='',lastClients='';
let linkSerial=0,retryKey='';
const smallBtn=(id,title,click)=>{const e=document.createElement('button');e.type='button';e.textContent=title;e.id=id;e.onclick=click;return e};
function clearArt(){if(currentArt){URL.revokeObjectURL(currentArt);currentArt=''}}
async function loadArt(path,img){
 const session=key,serial=linkSerial;
 try{
  const res=await fetch('/'+path,{headers:{'X-Bridge':session},cache:'no-store'});
  if(!res.ok)throw Error();
  const b=await res.blob();
  if(serial!==linkSerial||path!==shownArt||key!==session)return;
  clearArt();currentArt=URL.createObjectURL(b);img.src=currentArt;
 }catch(e){if(serial===linkSerial&&path===shownArt&&session===key){img.hidden=true;$('unmapped').hidden=false;shownArt=''}}
}
function store(value){
 key=value||'';remember(key)
}
function lockView(text,retry=false){
 linkSerial++;
 stopFrames();clearTimeout(navTimer);misses=0;
 if(!retry)retryStep=lostAt=0;
 // Modal layers live outside #console. Close nested dialogs first so a
 // disconnected device can never cover the pairing gate with the old chart.
 $('console').hidden=true;
 for(const dialog of [...document.querySelectorAll('dialog[open]')].reverse())dialog.close();
 kit.clear();
 $('ops').replaceChildren();$('ops')._html='';
 if(typeof cockpitUI!=='undefined')cockpitUI.close();
 retryKey=retry?(key||retryKey):'';
 if(retryKey)key='';else store('');
 demo=false;connected=false;last={status:'OFFLINE'};
 window.dispatchEvent(new Event('mfd-pairing-locked'));
 events.length=0;liveArchive=[];currentWarnings.clear();series.length=0;pane=taskReturn='status';taskFromDeck=false;tab=0;
 show(last);clearArt();
 for(const id of ['alternate','mission','outside','portable']){$(id).replaceChildren();$(id)._value=null}
 lastGraphic='';recordKey='';
 $('digitsInput').value='';$('gate').hidden=false;
 $('feedback').textContent=text;
 $('codeForm').hidden=!!retryKey;
 $('login').classList.toggle('resuming',!!retryKey);
 $('retry').hidden=$('forgetLink').hidden=!retryKey;
 $('connect').disabled=$('retry').disabled=false;
 if(retryKey)scheduleRetry();else $('digitsInput').focus()
}
// Sessions belong to this tab. Never retry a PIN, a control action or a denied session.
// The protected views use the same timeout API as newer browsers.
if(typeof AbortSignal!=='undefined'&&typeof AbortSignal.timeout!=='function'&&typeof AbortController==='function'){
 try{Object.defineProperty(AbortSignal,'timeout',{configurable:true,writable:true,value:function(ms){
  const controller=new AbortController();
  setTimeout(()=>controller.abort(),ms);
  return controller.signal
 }})}catch(_){}
}
let frameEpoch=0,frameRequest=null,retryTimer,retryStep=0,lostAt=0,suspended=false;
function remember(token){
 try{if(token)sessionStorage.setItem('mfd',token);else sessionStorage.removeItem('mfd')}catch(_){}
}
function stopFrames(){
 ++frameEpoch;clearTimeout(pollTimer);clearTimeout(retryTimer);
 if(frameRequest)frameRequest.abort();frameRequest=null;
 $('linkNote').hidden=true
}
function inactive(){return lanMode&&(suspended||document.hidden)}
async function timedJson(url,options,ms,ctl=new AbortController()){
 // Older iPads lack AbortSignal.timeout. A hung response body must time out too.
 let timer;
 const timeout=new Promise((_,reject)=>{timer=setTimeout(()=>{reject(Error('timeout'));ctl.abort()},ms)});
 const task=async()=>{
  const response=await fetch(url,{...options,cache:'no-store',signal:ctl.signal});
  if(!response.ok)throw Object.assign(Error('http'),{status:response.status});
  return response.json()
 };
 try{return await Promise.race([task(),timeout])}finally{clearTimeout(timer)}
}
function scheduleRetry(){
 if(!retryKey||inactive())return;
 if(!lostAt)lostAt=Date.now();
 if(Date.now()-lostAt>=600000){
  $('feedback').textContent='连接已中断较久。可重试或在电脑上生成新配对码。';return
 }
 const delay=[1800,3000,5000,10000][Math.min(retryStep++,3)];
 clearTimeout(retryTimer);
 retryTimer=setTimeout(()=>{if(retryKey&&!inactive())enter(retryKey)},delay)
}
// Navigation may take longer than telemetry. Run each script at most once,
// in dependency order. After a network error, continue at the first missing script.
let navNext=0,navTask=null,navReady=false,navTimer,navTries=0,navStuck=false;
const navTitle=title=>{put('navOpen',title);$('navOpen').title=title};
async function loadNavigation(token){
 if(document.readyState==='loading')await new Promise(done=>document.addEventListener('DOMContentLoaded',done,{once:true}));
 const scripts=document.querySelectorAll('script[data-nav]');
 if(!scripts.length)throw Error('empty navigation');
 let ticket,expires=0;
 while(navNext<scripts.length){
  if(key!==token||inactive())return;
  if(Date.now()>=expires){
   const data=await timedJson('/navigation/scripts',{headers:{'X-Bridge':token}},6000);
   if(!/^[a-zA-Z0-9_-]{32}$/.test(data.ticket))throw Error('ticket');
   if(key!==token||inactive())return;
   ticket=data.ticket;expires=Date.now()+24000
  }
  const file=scripts[navNext].dataset.nav;
  if(file==='squad.js'&&!document.getElementById('sqSkin')){
   await new Promise((ok,fail)=>{
    const el=document.createElement('link');
    el.id='sqSkin';el.rel='stylesheet';el.href='/navfiles/'+ticket+'/squad.css';
    const stop=setTimeout(()=>el.onerror?.(),8500);
    el.onload=()=>{clearTimeout(stop);el.onload=el.onerror=null;ok()};
    el.onerror=()=>{clearTimeout(stop);el.onload=el.onerror=null;el.remove();fail(Error('squad skin'))};
    document.head.append(el)
   });
   if(key!==token||inactive())return
  }
  await new Promise((resolve,reject)=>{
   const script=document.createElement('script');
   // Removing a running <script> does not cancel execution in all engines.
   // Give the user a reload action, never append a second copy on timeout.
   const slow=setTimeout(()=>{navStuck=true;navTitle('重载导航')},10000);
   function finish(){clearTimeout(slow);navStuck=false;script.onload=script.onerror=null}
   script.async=false;script.src='/navfiles/'+ticket+'/'+file;
   script.onload=()=>{finish();resolve()};
   script.onerror=()=>{finish();script.remove();reject(Error('download'))};
   document.body.append(script)
  });
  ++navNext
 }
 if(typeof $('navOpen').onclick!=='function'){navStuck=true;throw Error('navigation unavailable')}
 navReady=true;navTitle('导航')
}
function prepareNavigation(){
 if(!lanMode||navReady||navTask||navStuck||!key||inactive())return;
 clearTimeout(navTimer);navTitle('导航…');
 const token=key;
 navTask=loadNavigation(token).catch(err=>{
  if(token!==key)return;
  if(err.status===403){lockView('此设备已断开，请在电脑上重新配对。');return}
  navTitle(navStuck?'重载导航':'重试导航');
  if(!navStuck&&navTries<3)navTimer=setTimeout(prepareNavigation,[900,2500,6000][navTries++])
 }).finally(()=>{
  navTask=null;
  if(!navReady&&key&&key!==token)prepareNavigation()
 })
}
function watchLink(){
 $('navOpen').addEventListener('click',e=>{
  if(navReady)return;
  e.preventDefault();e.stopImmediatePropagation();
  if(navStuck){location.reload();return}
  navTries=0;prepareNavigation()
 },true);
 function pause(){
  suspended=true;stopFrames();clearTimeout(navTimer);
  // A pending session check will be restarted in the foreground.
  if(retryKey)++linkSerial
 }
 function resume(){
  if(document.hidden)return;
  suspended=false;
  if(key){stopFrames();misses=0;poll();navTries=0;prepareNavigation()}
  else if(retryKey)enter(retryKey)
 }
 document.addEventListener('visibilitychange',()=>{if(document.hidden)pause();else resume()});
 window.addEventListener('pagehide',pause);
 window.addEventListener('pageshow',e=>{if(e.persisted||suspended)resume()});
 window.addEventListener('online',resume)
}
async function enter(token,serial=++linkSerial,paired=false){
 if(serial!==linkSerial||!token)return;
 stopFrames();
 $('connect').disabled=$('retry').disabled=true;
 $('login').classList.add('resuming');
 $('retry').hidden=$('codeForm').hidden=true;
 $('forgetLink').hidden=false;
 $('feedback').textContent=paired?'配对成功，正在打开仪表…':'正在验证上一次配对…';
 retryKey=token;remember(token);
 if(inactive())return;
 if(!paired){
  try{
   const data=await timedJson('/frame',{headers:{'X-Bridge':token}},3500);
   if(typeof data?.status!=='string')throw Error('frame')
  }catch(err){
   if(serial!==linkSerial)return;
   if(err.status===403)return lockView('此设备已断开或配对已过期，请在电脑上重新配对。');
   lockView('暂时连不上电脑，正在自动重试。请检查共享和无线网络。',true);
   return
  }
 }
 if(serial!==linkSerial)return;
 $('connect').disabled=$('retry').disabled=false;
 retryKey='';retryStep=lostAt=misses=navTries=0;
 $('retry').hidden=$('forgetLink').hidden=true;
 store(token);$('digitsInput').value='';$('console').hidden=false;$('gate').hidden=true;
 $('feedback').textContent='';
 poll();prepareNavigation()
}
async function pair(ticket){
 if($('connect').disabled||retryKey||key)return;
 const serial=++linkSerial;
 $('connect').disabled=$('retry').disabled=true;$('feedback').textContent='正在连接…';
 try{
  const data=await timedJson('/pair',{method:'POST',headers:{'X-Pair':ticket}},7000);
  if(serial!==linkSerial)return;
  if(!data.token)throw Error('pair');
  await enter(data.token,serial,true)
 }catch(err){
  if(serial!==linkSerial)return;
  $('feedback').textContent=({403:'配对码不正确，请核对后重试。',410:'配对码已用过或已过期，请在电脑上生成新码。',429:'尝试次数过多，请在电脑上生成新码。',409:'连接已满，请在电脑端断开一台设备。'})[err.status]||'连接失败。请确认电脑仍在共享、设备在同一局域网。'
 }finally{if(serial===linkSerial)$('connect').disabled=$('retry').disabled=false}
}
async function leave(){
 const prev=key||retryKey;lockView('已断开，可输入新的配对码。');
 if(prev)try{await fetch('/leave',{method:'POST',headers:{'X-Bridge':prev}})}catch(_){}
}
function drawQr(lines){
 const canvas=$('qr');canvas.hidden=!lines?.length;
 if(canvas.hidden){canvas.width=0;qrStamp='';return}
 const sig=lines.join('');if(qrStamp===sig)return;qrStamp=sig;
 const n=lines.length,ctx=canvas.getContext('2d');
 canvas.width=canvas.height=(n+8)*9;ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);
 ctx.fillStyle='#03151b';lines.forEach((line,y)=>[...line].forEach((bit,x)=>{if(bit==='1')ctx.fillRect((x+4)*9,(y+4)*9,9,9)}))
}
function setManualMode(on){
 const view=$('manualIp');
 view.hidden=!on;
 $('interface').hidden=on;
 $('manualToggle').textContent=on?'选网卡':'手填 IP';
 $('refreshNetworks').disabled=on;
 $('enable').disabled=on?!view.value.trim():!$('interface').options.length;
 if(on){
  $('notice').textContent='请输入这台电脑的内网 IPv4 地址，不带端口。';
  view.focus();view.select()
 }else{
  $('notice').textContent=$('interface').options.length?'':$('interface').dataset.note||'';
  view.value=''
 }
}
function stateUI(s){
 $('notice').textContent='';
 $('setup').hidden=s.active;$('running').hidden=!s.active;
 if(!s.active){
  drawQr([]);put('digits','');
  const choices=JSON.stringify(s.options);
  if($('interface').dataset.choices!==choices||!$('interface').options.length){
   const prior=$('interface').value;
   $('interface').replaceChildren(...s.options.map(opt=>{
    const choice=new Option(opt.label,opt.ip);
    choice.dataset.caution=opt.caution;
    return choice
   }));
   if(s.options.some(o=>o.ip===prior))$('interface').value=prior;
   $('interface').dataset.choices=choices
  }
  $('interface').dataset.note=s.networkNote||'';
  $('enable').disabled=!s.options.length;
  if(!s.options.length)$('notice').textContent=s.networkNote||'未找到可用的局域网 IPv4 地址。请连接 Wi-Fi 或网线后刷新。';
  if($('sharing').open)sharingTimer=setTimeout(()=>manage('status'),1200);
  return
 }
 if(!$('manualIp').hidden)setManualMode(false);
 drawQr(s.qr);
 $('invite').hidden=!s.pin;
 $('invite').querySelector('h3').textContent=s.qr.length?'用相机扫码连接':'手动连接';
 put('address',s.address);put('digits',s.pin);put('expiry',s.seconds+' 秒内有效 · 仅限一台');
 put('renew',s.pin?'换一个配对码':'再配一台');$('renew').disabled=s.devices.length>=6;
 const stamp=JSON.stringify(s.devices);
 if(stamp!==lastClients){
  lastClients=stamp;const list=$('clients');list.replaceChildren();
  const summary=document.createElement('strong');summary.textContent=s.devices.length?'已配对　'+s.devices.length+' / 6':'暂未配对设备';list.append(summary);
  for(const c of s.devices){
   const row=document.createElement('div');row.textContent=c.ip+(c.online?'　在线':'　未活跃')+(c.control?' · 可操作':' · 只读');
   row.append(smallBtn('grant-'+c.id,c.control?'撤销操作':'允许操作',()=>manage(c.control?'revoke':'grant',c.id)));
   row.append(smallBtn('remove-'+c.id,'断开',()=>manage('drop',c.id)));list.append(row)
  }
 }
 if(!s.pin&&!s.devices.length)$('notice').textContent='配对码已过期或已使用，请生成新码。';
 if($('sharing').open)sharingTimer=setTimeout(()=>manage('status'),1200)
}
async function manage(op,arg=''){
 const id=++requestSeq;clearTimeout(sharingTimer);
 $('notice').textContent=op==='info'?'正在读取网卡…':op==='open'?'正在开启共享…':'';
 const buttons=['enable','disable','renew','refreshNetworks','manualToggle'];if(op!=='status')buttons.forEach(x=>$(x).disabled=true);
 try{
  const res=await fetch('/lan/'+op,{method:'POST',headers:{'X-Bridge':key,'X-Option':arg}});
  if(!res.ok)throw Error();const s=await res.json();if(requestSeq!==id)return;
  $('manualToggle').disabled=$('disable').disabled=$('refreshNetworks').disabled=false;stateUI(s)
 }catch(_){
  if(requestSeq!==id)return;
  $('notice').textContent=op==='info'?'读取网卡失败，请检查网络连接并刷新。':'无法更新共享。请刷新网卡，检查 TCP 29640 是否被占用。';
  buttons.forEach(x=>$(x).disabled=false);
  if(op==='manual'){
   $('notice').textContent='请核对本机内网 IPv4，并检查 TCP 29640 端口是否已被占用。';
   $('refreshNetworks').disabled=true
  }
  if(op==='info'||op==='open'){
   $('interface').replaceChildren();
   $('enable').disabled=true
  }
 }
}
function startView(){
 const fragment=location.hash.slice(1);
 if(fragment)history.replaceState(null,'','/');
 let saved='';try{saved=sessionStorage.getItem('mfd')||''}catch(_){}
 const header=$('bridgeActions');
 if(!lanMode){
  store(fragment||saved);
  const dlg=$('sharing');
  const pairing=smallBtn('share','手机 / 平板',()=>{
   $('setup').hidden=false;$('running').hidden=true;$('enable').disabled=true;
   setManualMode(false);$('interface').replaceChildren();dlg.showModal();manage('info')
  });pairing.dataset.symbol='devices';pairing.title='手机 / 平板';pairing.setAttribute('aria-label',pairing.title);header.insertBefore(pairing,$('scene'));
  $('dismiss').onclick=()=>dlg.close();
  dlg.onclose=()=>{requestSeq++;clearTimeout(sharingTimer);drawQr([]);put('digits','')};
  const networkRow=document.createElement('div'), refresh=smallBtn('refreshNetworks','刷新',()=>manage('info'));
  networkRow.className='actions';
  refresh.style.flex='none';
  refresh.setAttribute('aria-label','刷新网卡');
  $('interface').style.margin='0';
  $('interface').before(networkRow);
  const manual=document.createElement('input');
  manual.id='manualIp';manual.placeholder='本机 IPv4 地址';manual.hidden=true;
  manual.maxLength=15;manual.autocomplete='off';manual.spellcheck=false;
  manual.setAttribute('aria-label','手动填写电脑 IPv4 地址');
  manual.style.cssText='flex:1;min-width:0;color:var(--txt);background:#0b162a;padding:0 12px;border-radius:8px;border:1px solid #41628e;height:44px;font-size:15px';
  manual.oninput=()=>{$('notice').textContent='请输入这台电脑的内网 IPv4 地址，不带端口。';$('enable').disabled=!manual.value.trim()||toggle.disabled};
  const toggle=smallBtn('manualToggle','手填 IP',()=>{
   clearTimeout(sharingTimer);requestSeq++;
   const entering=manual.hidden;
   setManualMode(entering);
   if(!entering)manage('info')
  });
  toggle.style.flex='none';
  $('interface').style.minWidth='0';
  networkRow.append($('interface'),manual,refresh,toggle);
  $('enable').onclick=()=>{
   if(!manual.hidden){
    const value=manual.value.trim();
    if(!/^[0-9]{1,3}(?:[.][0-9]{1,3}){3}$/.test(value)||value.split('.').some(n=>Number(n)>255||String(Number(n))!==n)){
     $('notice').textContent='请填写电脑的 IPv4 地址，不含端口或网址。';return
    }
    if(window.confirm('只在 '+value+' 开启共享。请确认这是本机可信内网地址。共享内容未加密，是否继续？'))manage('manual',value);
    return
   }
   const opt=$('interface').selectedOptions[0];
   if(!opt)return;
   if(opt.dataset.caution&&!window.confirm(opt.dataset.caution+'共享内容未加密，确认信任并开启共享？'))return;
   manage('open',opt.value)
  };
  $('renew').onclick=()=>manage('new');$('disable').onclick=()=>manage('stop');
  poll();return
 }
 $('demo').hidden=true;$('scene').hidden=true;
 header.append(smallBtn('leave','断开',leave));
 const retry=smallBtn('retry','重试连接',()=>enter(retryKey));$('login').append(retry);retry.hidden=true;
 const forget=smallBtn('forgetLink','重新配对',leave);$('login').append(forget);forget.hidden=true;
 watchLink();
 $('codeForm').onsubmit=e=>{e.preventDefault();let code=$('digitsInput').value.trim();if(/^\d{6}$/.test(code))pair(code);else put('feedback','请输入六位数字')};
 const invite=/^join=[a-zA-Z0-9_-]{27}$/.test(fragment);
 $('console').hidden=true;$('gate').hidden=false;
 if(saved&&!invite){enter(saved);return}
 if(invite){remember('');pair(fragment.slice(5))}
}
