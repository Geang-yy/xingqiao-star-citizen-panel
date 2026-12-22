'use strict';
// Compact local 3-D instrument meshes. Rasterize once per class on the map,
// then only on pointer movement in the detail viewer. No GPU or polling loop.
const ordnance=(()=>{
 const jobs=new Map(),thumbs=new Map();
 const model=s=>String(s||'').toLowerCase().replace(/^entityclassdefinition\./,'').replace(/_\d{8,}$/,'');
 const known=s=>Object.hasOwn(gunIndex,model(s));
 function decode(buffer){
  const v=new DataView(buffer),n=v.getUint16(0,true),m=v.getUint16(2,true);
  if(!n||n>6500||!m||m>7000||4+n*3+m*6!==buffer.byteLength)throw Error();
  const p=new Float32Array(n*3),t=new Uint16Array(m*3);
  for(let i=0;i<p.length;i++)p[i]=(v.getUint8(4+i)-128)/248;
  for(let i=0;i<t.length;i++)if((t[i]=v.getUint16(4+p.length+i*2,true))>=n)throw Error();
  return {p,t}
 }
 function load(name){
  const id=gunIndex[name],session=key;
  if(!session||!id)return Promise.resolve(null);
  if(!jobs.has(id)){
   const job=fetch('/ordnance/'+id+'.bin',{headers:{'X-Bridge':session},signal:AbortSignal.timeout(8500)})
    .then(r=>{if(!r.ok)throw Error();return r.arrayBuffer()})
    .then(buffer=>{if(session!==key)throw Error();return decode(buffer)})
    .catch(()=>{jobs.delete(id);return null});
   jobs.set(id,job)
  }
  return jobs.get(id)
 }
 function draw(canvas,{p,t},yaw,pitch){
  const ctx=canvas.getContext('2d'),w=canvas.width,h=canvas.height;
  const verts=new Float32Array(p.length),zbuf=new Float32Array(w*h).fill(-Infinity);
  const pixels=ctx.createImageData(w,h),rgba=pixels.data;
  const c=Math.cos(yaw),s=Math.sin(yaw),a=Math.cos(pitch),b=Math.sin(pitch);
  let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity;
  for(let i=0;i<p.length;i+=3){
   const x=p[i]*c-p[i+2]*s,y=p[i+2]*c+p[i]*s,sy=y*a+p[i+1]*b;
   verts[i]=x;verts[i+1]=sy;verts[i+2]=p[i+1]*a-y*b;
   minX=Math.min(minX,x);maxX=Math.max(maxX,x);minY=Math.min(minY,sy);maxY=Math.max(maxY,sy)
  }
  const scale=Math.min(w/(maxX-minX+.001),h/(maxY-minY+.001),1.28*Math.max(w,h))*.94;
  for(let i=0;i<p.length;i+=3){
   verts[i]=(verts[i]-(minX+maxX)/2)*scale+w/2;
   verts[i+1]=(verts[i+1]-(minY+maxY)/2)*scale+h/2;
   verts[i+2]*=scale
  }
  for(let i=0;i<t.length;i+=3){
   const l=t[i]*3,r=t[i+1]*3,j=t[i+2]*3;
   const x=verts[l],y=verts[l+1],z=verts[l+2];
   const dx=verts[r]-x,dy=verts[r+1]-y,dz=verts[r+2]-z;
   const ex=verts[j]-x,ey=verts[j+1]-y,ez=verts[j+2]-z;
   const nx=dy*ez-dz*ey,ny=dz*ex-dx*ez,det=dx*ey-dy*ex;
   if(Math.abs(det)<.001)continue;
   const light=Math.sign(det)*(-nx*.34-ny*.68+det*.64)/Math.hypot(nx,ny,det);
   const value=85+light*115+Math.min(45,Math.abs(z/scale)*70);
   const x0=Math.max(0,Math.floor(x+Math.min(0,dx,ex))),x1=Math.min(w-1,Math.ceil(x+Math.max(0,dx,ex)));
   const y0=Math.max(0,Math.floor(y+Math.min(0,dy,ey))),y1=Math.min(h-1,Math.ceil(y+Math.max(0,dy,ey)));
   for(let py=y0;py<=y1;py++){
    const ry=py-y+.5;
    for(let px=x0;px<=x1;px++){
     const rx=px-x+.5,u=(rx*ey-ry*ex)/det,v=(ry*dx-rx*dy)/det;
     if(u<0||v<0||u+v>1)continue;
     const depth=z+u*dz+v*ez,k=py*w+px;
     if(depth<=zbuf[k])continue;
     zbuf[k]=depth;
     rgba[4*k]=value*.94;rgba[4*k+1]=value+32;rgba[4*k+2]=value+74;rgba[4*k+3]=255
    }
   }
  }
  ctx.putImageData(pixels,0,0)
 }
 async function pin(node,names){
  const models=await Promise.all(names.map(load));
  if(!node.isConnected||models.some(x=>!x))return;
  models.forEach((mesh,i)=>{
   const name=names[i];
   if(!thumbs.has(name)){
    const surface=document.createElement('canvas');surface.width=60;surface.height=136;
    draw(surface,mesh,0,0);thumbs.set(name,surface)
   }
   const c=document.createElement('canvas');c.width=60;c.height=136;
   c.getContext('2d').drawImage(thumbs.get(name),0,0);
   node.append(c)
  });
  node.classList.add('drawn')
 }
 async function preview(box,names,reference){
  const meshes=await Promise.all([...new Set(names)].map(load));
  if(!box.isConnected||!meshes.length)return;
  if(meshes.some(x=>!x)){
   box.hidden=false;box.textContent='模型暂不可用';return
  }
  box.hidden=false;
  box.innerHTML='<div></div><small>'+(reference==='log'?'改装记录 · 未确认实装':reference?'原厂参考 · 未确认实装':'武器模型')+'　拖动旋转 · 双击复位</small>';
  for(const [index,mesh] of meshes.entries()){
   const canvas=document.createElement('canvas');canvas.width=620;canvas.height=224;
   canvas.tabIndex=0;
   canvas.setAttribute('aria-label','武器模型 '+(index+1)+'，方向键旋转，Home 复位');
   box.firstChild.append(canvas);
   let yaw=1.32,pitch=.65,drag=null,frame=0;
   const render=()=>{frame=0;if(canvas.isConnected)draw(canvas,mesh,yaw,pitch)};
   canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,yaw,pitch]};
   canvas.onpointermove=e=>{
    if(!drag||!canvas.hasPointerCapture(e.pointerId))return;
    yaw=drag[2]+(e.clientX-drag[0])*.016;pitch=drag[3]-(e.clientY-drag[1])*.016;
    if(!frame)frame=requestAnimationFrame(render)
   };
   canvas.onlostpointercapture=()=>{drag=null};
   const reset=()=>{yaw=1.32;pitch=.65;render()};
   canvas.ondblclick=reset;
   canvas.onkeydown=e=>{
    if(e.altKey||e.ctrlKey||e.metaKey)return;
    if(e.key==='Home'){e.preventDefault();reset();return}
    const direction={ArrowRight:[1,0],ArrowLeft:[-1,0],ArrowUp:[0,1],ArrowDown:[0,-1]}[e.key];
    if(!direction)return;
    e.preventDefault();yaw+=direction[0]*.16;pitch+=direction[1]*.16;
    if(!frame)frame=requestAnimationFrame(render)
   };
   render()
  }
 }
 return {model,known,pin,preview}
})();
const gunIndex={"behr_ballisticcannon_s7_idris":"behr_ballisticcannon_s7_idris","amrs_lasercannon_s1":"amrs_lasercannon_s1","amrs_lasercannon_s2":"amrs_lasercannon_s2","amrs_lasercannon_s3":"amrs_lasercannon_s3","amrs_lasercannon_s4":"amrs_lasercannon_s4","amrs_lasercannon_s5":"amrs_lasercannon_s5","amrs_scattergun_s3":"amrs_scattergun_s3","apar_ballisticgatling_s4":"apar_ballisticgatling_s4","apar_ballisticscattergun_s1":"apar_ballisticscattergun_s1","apar_ballisticscattergun_s2":"apar_ballisticscattergun_s2","asad_distortionrepeater_s1":"asad_distortionrepeater_s1","asad_distortionrepeater_s3":"asad_distortionrepeater_s3","banu_energyrepeater_s2":"banu_energyrepeater_s2","banu_tachyoncannon_s3":"banu_tachyoncannon_s3","behr_ballisticcannon_s4":"behr_ballisticcannon_s4","behr_ballisticcannon_s7_tiburon":"behr_ballisticcannon_s7_tiburon","behr_ballisticcannon_vng_s2":"behr_ballisticcannon_vng_s2","behr_ballisticgatling_hornet_bespoke":"behr_ballisticgatling_hornet_bespoke","behr_ballisticgatling_pdc_s1":"behr_ballisticgatling_pdc_s1","behr_ballisticgatling_s4":"behr_ballisticgatling_s4","behr_ballisticgatling_s5":"behr_ballisticgatling_s5","behr_ballisticgatling_s7":"behr_ballisticgatling_s7","behr_ballisticgatling_s7_collector":"behr_ballisticgatling_s7_collector","behr_ballisticrepeater_s3":"behr_ballisticrepeater_s3","behr_ballisticrepeater_vng_s2":"behr_ballisticrepeater_vng_s2","behr_distortionrepeater_vng_s2":"behr_distortionrepeater_vng_s2","behr_lasercannon_s1":"behr_lasercannon_s1","behr_lasercannon_s3":"behr_lasercannon_s3","behr_lasercannon_s4":"behr_lasercannon_s4","behr_lasercannon_s5":"behr_lasercannon_s5","behr_lasercannon_s7":"behr_lasercannon_s7","behr_lasercannon_s7_turret":"behr_lasercannon_s7_turret","behr_lasercannon_sf7e_s7":"behr_lasercannon_sf7e_s7","behr_lasercannon_sf7e_s7_collector":"behr_lasercannon_sf7e_s7_collector","behr_lasercannon_vng_s2":"behr_lasercannon_vng_s2","behr_laserrepeater_pdc_s1":"behr_laserrepeater_pdc_s1","espr_ballisticcannon_s3":"espr_ballisticcannon_s3","espr_ballisticcannon_s5":"espr_ballisticcannon_s5","espr_lasercannon_s2":"espr_lasercannon_s2","espr_lasercannon_s3":"espr_lasercannon_s3","espr_lasercannon_s4":"espr_lasercannon_s4","gats_ballisticcannon_s2":"gats_ballisticcannon_s2","gats_ballisticcannon_s3":"gats_ballisticcannon_s3","gats_ballisticgatling_mounted_s1_drak_cutlass_steel":"gats_ballisticgatling_mounted_s1_drak_cutlass_steel","gats_ballisticgatling_s1":"gats_ballisticgatling_s1","gats_ballisticgatling_s2":"gats_ballisticgatling_s2","gats_ballisticgatling_s3":"gats_ballisticgatling_s3","glsn_ballisticgatling_s2":"glsn_ballisticgatling_s2","glsn_ballisticgatling_s4":"glsn_ballisticgatling_s4","glsn_laserrepeater_s2":"glsn_laserrepeater_s2","glsn_laserrepeater_s3":"glsn_laserrepeater_s3","hrst_laserbeam_tiburon":"hrst_laserbeam_tiburon","hrst_laserrepeater_s3":"hrst_laserrepeater_s3","hrst_laserrepeater_s4":"hrst_laserrepeater_s4","hrst_laserrepeater_s5":"hrst_laserrepeater_s5","hrst_laserscattergun_s1":"hrst_laserscattergun_s1","hrst_nova_ballisticcannon_s5":"hrst_nova_ballisticcannon_s5","hrst_storm_laserrepeater_s3":"hrst_storm_laserrepeater_s3","jokr_distortioncannon_s1":"jokr_distortioncannon_s1","jokr_distortioncannon_s3":"jokr_distortioncannon_s3","kbar_ballisticcannon_s1":"kbar_ballisticcannon_s1","kbar_ballisticcannon_s3":"kbar_ballisticcannon_s3","klwe_laserrepeater_s1":"klwe_laserrepeater_s1","klwe_laserrepeater_s2":"klwe_laserrepeater_s2","klwe_laserrepeater_s3":"klwe_laserrepeater_s3","klwe_laserrepeater_s4":"klwe_laserrepeater_s4","klwe_laserrepeater_s5":"klwe_laserrepeater_s5","klwe_laserrepeater_s5_turret":"klwe_laserrepeater_s5_turret","klwe_massdriver_s10":"klwe_massdriver_s10","klwe_massdriver_s2":"klwe_massdriver_s2","krig_ballisticgatling_bespoke_s4":"krig_ballisticgatling_bespoke_s4","krig_ballisticgatling_s2":"krig_ballisticgatling_s2","krig_lasercannon_s3":"krig_lasercannon_s3","krig_laserrepeater_bespoke_s2":"krig_laserrepeater_bespoke_s2","krig_laserrepeater_bespoke_s4":"krig_laserrepeater_bespoke_s4","kron_lasercannon_s1":"kron_lasercannon_s1","kron_lasercannon_s3":"kron_lasercannon_s3","mxox_neutroncannon_s1":"mxox_neutroncannon_s1","mxox_neutronrepeater_s1":"mxox_neutronrepeater_s1","mxox_neutronrepeater_s2":"mxox_neutronrepeater_s2","mxox_neutronrepeater_s3":"mxox_neutronrepeater_s3","none_laserrepeater_s2":"none_laserrepeater_s2","rsi_ballisticcannon_s5_meteor_bespoke":"rsi_ballisticcannon_s5_meteor_bespoke","rsi_bespoke_ballisticcannon_a":"rsi_bespoke_ballisticcannon_a","rsi_meteor_laserrepeater_s5":"rsi_meteor_laserrepeater_s5","rsi_perseus_ballisticcannon_b_s8":"rsi_perseus_ballisticcannon_b_s8","toag_lasergatling_s2":"toag_lasergatling_s2","toag_laserrepeater_s3":"toag_laserrepeater_s3","vncl_gen2_laserbeam_s9":"vncl_gen2_laserbeam_s9","vncl_gen2_laserrepeater_s6":"vncl_gen2_laserrepeater_s6","vncl_gen2_plasmacannon_s2":"vncl_gen2_plasmacannon_s2","vncl_gen2_plasmacannon_s4":"vncl_gen2_plasmacannon_s4","vncl_gen2_plasmacannon_s5":"vncl_gen2_plasmacannon_s5","vncl_gen2_plasmacannon_s8":"vncl_gen2_plasmacannon_s8","vncl_gen2_tachyonbeam_s10":"vncl_gen2_tachyonbeam_s10","vncl_gen2_tachyoncannon_s7":"vncl_gen2_tachyoncannon_s7","vncl_lasercannon_s1":"vncl_lasercannon_s1","vncl_neutroncannon_s5":"vncl_neutroncannon_s5","vncl_plasmacannon_s2":"vncl_plasmacannon_s2","vncl_plasmacannon_s3":"vncl_plasmacannon_s3","vncl_plasmacannon_s5":"vncl_plasmacannon_s5"};
