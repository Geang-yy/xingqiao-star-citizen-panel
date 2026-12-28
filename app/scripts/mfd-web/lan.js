'use strict';
const lanMode=document.documentElement.dataset.lan==='true';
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
 key=value||'';
 try{if(key)sessionStorage.setItem('mfd',key);else sessionStorage.removeItem('mfd')}catch(_){}
}
function lockView(text,retry=false){
 linkSerial++;
 clearTimeout(pollTimer);misses=0;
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
 $('feedback').textContent=text;$('retry').hidden=!retryKey;
 $('connect').disabled=$('retry').disabled=false;
 $(retryKey?'retry':'digitsInput').focus()
}
let navLoading;
async function loadNavigation(token){
 const r=await fetch('/navigation/scripts',{headers:{'X-Bridge':token},signal:AbortSignal.timeout(6000)});
 if(!r.ok)throw Error('pair');
 const {ticket}=await r.json();
 if(!/^[a-zA-Z0-9_-]{32}$/.test(ticket))throw Error('ticket');
 // Download in parallel, preserving the script order from index.html.
 await Promise.all(Array.from(document.querySelectorAll('script[data-nav]'),el=>new Promise((ok,fail)=>{
  const script=document.createElement('script');script.async=false;
  script.src='/navfiles/'+ticket+'/'+el.dataset.nav;
  script.onload=ok;script.onerror=fail;document.body.append(script)
 })))
}
async function enter(token,serial=++linkSerial){
 if(serial!==linkSerial||!token)return;
 if(lanMode){
  $('connect').disabled=$('retry').disabled=true;
  if(token===retryKey){
   // Keep the gate in front while checking a saved session after a timeout.
   try{
    const r=await fetch('/frame',{headers:{'X-Bridge':token},cache:'no-store',signal:AbortSignal.timeout(3000)});
    if(serial!==linkSerial)return;
    if(r.status===403)return lockView('此设备已断开，请在电脑上重新配对。');
    if(!r.ok)throw Error()
   }catch{
    if(serial===linkSerial)lockView('电脑暂不可达，请检查共享与无线网络。',true);
    return
   }
  }
  try{await (navLoading??=loadNavigation(token))}
  catch(e){
   if(serial!==linkSerial)return;
   if(e.message==='pair'){navLoading=null;lockView('请重新配对。')}
   else lockView('导航资源未加载完成，请刷新页面再连接。');
   return
  }
  if(serial!==linkSerial)return;
  $('connect').disabled=$('retry').disabled=false;
  retryKey='';$('retry').hidden=true
 }
 store(token);$('digitsInput').value='';$('console').hidden=false;$('gate').hidden=true;
 $('feedback').textContent='';misses=0;clearTimeout(pollTimer);poll()
}
async function pair(ticket){
 if($('connect').disabled)return;
 const serial=++linkSerial;
 $('connect').disabled=$('retry').disabled=true;$('feedback').textContent='正在连接…';
 const ctl=new AbortController(),timeout=setTimeout(()=>ctl.abort(),6000);
 try{
  const res=await fetch('/pair',{method:'POST',headers:{'X-Pair':ticket},signal:ctl.signal});
  if(serial!==linkSerial)return;
  if(!res.ok){
   $('feedback').textContent=({410:'配对码已用过或已过期，请在电脑上生成新码。',429:'尝试次数过多，请在电脑上生成新码。',409:'连接已满，请在电脑端断开一台设备。'})[res.status]||'配对码不正确，请核对后重试。';
   return
  }
  const data=await res.json();if(!data.token)throw Error();await enter(data.token,serial)
 }catch(_){if(serial===linkSerial)$('feedback').textContent='连接失败。请确认电脑仍在共享、设备在同一局域网。'}
 finally{clearTimeout(timeout);if(serial===linkSerial)$('connect').disabled=$('retry').disabled=false}
}
async function leave(){
 const prev=key;lockView('已退出仪表。');
 try{await fetch('/leave',{method:'POST',headers:{'X-Bridge':prev}})}catch(_){}
}
function drawQr(lines){
 const canvas=$('qr');canvas.hidden=!lines?.length;
 if(canvas.hidden){canvas.width=0;qrStamp='';return}
 const sig=lines.join('');if(qrStamp===sig)return;qrStamp=sig;
 const n=lines.length,ctx=canvas.getContext('2d');
 canvas.width=canvas.height=(n+8)*9;ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);
 ctx.fillStyle='#03151b';lines.forEach((line,y)=>[...line].forEach((bit,x)=>{if(bit==='1')ctx.fillRect((x+4)*9,(y+4)*9,9,9)}))
}
function stateUI(s){
 $('setup').hidden=s.active;$('running').hidden=!s.active;
 if(!s.active){
  drawQr([]);put('digits','');
  $('interface').replaceChildren(...s.options.map(opt=>new Option(opt.ip+(opt.public?'　·　Windows 公用网络':'　·　局域网'),opt.ip)));
  $('enable').disabled=!s.options.length;
  if(!s.options.length)$('notice').textContent='未找到有网关的内网网卡。请连接家里的路由器后重试。';
  return
 }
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
 const buttons=['enable','disable','renew'];if(op!=='status')buttons.forEach(x=>$(x).disabled=true);
 try{
  const res=await fetch('/lan/'+op,{method:'POST',headers:{'X-Bridge':key,'X-Option':arg}});
  if(!res.ok)throw Error();const s=await res.json();if(requestSeq!==id)return;
  $('disable').disabled=false;stateUI(s)
 }catch(_){
  if(requestSeq!==id)return;
  $('notice').textContent='无法更新共享。请检查网卡、星桥及 TCP 29640 是否被占用。';
  buttons.forEach(x=>$(x).disabled=false)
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
   $('interface').replaceChildren();dlg.showModal();manage('info')
  });pairing.dataset.symbol='devices';pairing.title='手机 / 平板';pairing.setAttribute('aria-label',pairing.title);header.insertBefore(pairing,$('scene'));
  $('dismiss').onclick=()=>dlg.close();
  dlg.onclose=()=>{requestSeq++;clearTimeout(sharingTimer);drawQr([]);put('digits','')};
  $('enable').onclick=()=>manage('open',$('interface').value);
  $('renew').onclick=()=>manage('new');$('disable').onclick=()=>manage('stop');
  poll();return
 }
 $('demo').hidden=true;$('scene').hidden=true;
 header.append(smallBtn('leave','断开',leave));
 const retry=smallBtn('retry','重试连接',()=>enter(retryKey));$('login').append(retry);retry.hidden=true;
 $('codeForm').onsubmit=e=>{e.preventDefault();let code=$('digitsInput').value.trim();if(/^\d{6}$/.test(code))pair(code);else put('feedback','请输入六位数字')};
 const invite=/^join=[a-zA-Z0-9_-]{27}$/.test(fragment);
 $('console').hidden=true;$('gate').hidden=false;
 if(saved&&!invite){retryKey=saved;enter(saved);return}
 if(invite)pair(fragment.slice(5))
}
