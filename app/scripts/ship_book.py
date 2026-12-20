"""Private, per-entity loadout notes. Only telemetry weapon names can be compared."""
import hashlib
import equipment_cover as cover
import json
import os
import re
import secrets
import threading
import time
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path

from connection_code import USER_DIR

BOOK = Path(USER_DIR) / 'ship-book-v1.json'
STAMP = rb'^<([0-9T:.\-]{19,30}Z)>'
SAVE = re.compile(STAMP+rb' \[Notice\] <Loadout Save Entries> The loadout save of entity (\d{1,21}) in inventory [^ ]+ has (\d{1,4}) attach entries and (\d{1,4}) detach entries')
PART = re.compile(STAMP+rb'\s+(Attach|Detach) EntityId\[(\d{1,21})\], EntityClass\[([a-zA-Z0-9_-]{1,134})\], Parent\[(\d{1,21})\], Port\[([a-zA-Z0-9_-]{1,96})\]')
SPAWN = re.compile(STAMP+rb' \[Notice\] <CEntityComponentShipListProvider::SetVehicleSpawn(?:ing|ed)Informations> [^:]+: \[(\d{1,21})\]')
MODEL = re.compile(rb'\b([A-Z0-9]{3,6}_[a-zA-Z0-9_]{1,90}?)_(\d{8,21})\b')
SLOT = re.compile(r'^hardpoint_(?:class_\d+|pdc_\d{1,3}|weapon.*|gun.*|missile.*|turret.*|cooler.*|shield.*|quantum.*|jump.*|power.*|radar.*|paint.*|gimbal.*|utility.*|computer.*|life_support.*|battery.*|countermeasure.*|tractor.*|mining.*|salvage.*)$')
def token(s):
    return hashlib.sha256(b'xingqiao/ship/'+s).hexdigest()[:20]

INSTANCE = re.compile(r'^([A-Za-z0-9]{2,10}_[A-Za-z0-9_]+)_[0-9]{8,21}$')
GUN = re.compile(r'^[a-z0-9]{2,10}_[a-z0-9_]*(?:cannon|repeater|gatling|scattergun|railgun|autocannon)[a-z0-9_]*_s[0-9]{1,2}$',re.I)

def weapon_name(s):
    # Game instances get a new numeric suffix after retrieval. Preserve the class and size.
    return INSTANCE.sub(r'\1',unicodedata.normalize('NFKC',s).strip())

def names(items):
    return sorted(weapon_name(n) for n in items)

def reference(p,actual):
    if p.get('saved') or p.get('expected'):
        return p.get('expected',[]),''
    if not actual or not all(GUN.fullmatch(n) for n in actual):return [],''
    for event in p.get('history',[]):
        guns=[(a,b) for slot,a,b,_ in event['parts'] if slot.startswith(
            ('hardpoint_weapon','hardpoint_gun','hardpoint_class_','hardpoint_turret','hardpoint_gimbal'))]
        if not guns:continue
        # Partial changes, empty ports and mixed turret requests cannot establish a full baseline.
        if len(guns)!=len(actual) or not all(GUN.fullmatch(a) and GUN.fullmatch(b) for a,b in guns):
            return [],''
        return names([b for _,b in guns]),event['time']
    return [],''

def counts(items):
    return Counter(n.casefold() for n in names(items))

def valid(items):
    return isinstance(items,list) and 1<=len(items)<=48 and all(
        isinstance(n,str) and 0<len(n.strip())<=90 and n.isprintable() for n in items)

def localtime(stamp):
    return datetime.fromisoformat(stamp).astimezone().strftime('%Y-%m-%d %H:%M:%S')

class Trace:
    """One log stream. Only publish a complete save request, never the occupancy echo."""
    def __init__(self):
        self.pending = None
        self.spawn = self.active = self.when = ''
        self.models = {}
        self.snapshots=cover.Snapshots()

    def feed(self,row,record,live=False):
        if len(row)>8192:
            self.pending=None
            return
        if self.pending:
            part=PART.match(row)
            if part:
                stamp,root,a,d,entries=self.pending
                _,op,entity,code,parent,port=part.groups()
                entries.append((op==b'Attach',token(parent),port.decode(),code.decode(),token(entity)))
                if len(entries)==a+d:
                    self.pending=None
                    if sum(e[0] for e in entries)==a:
                        record(root,stamp,entries=entries,live=live)
                return
            self.pending=None
        if b'TakeSnapshot' in row:
            self.snapshots.feed(row,token,record,live)
        elif b'<Loadout Save Entries>' in row:
            m=SAVE.match(row)
            if m:
                stamp,root,a,d=m.groups()
                if 0<int(a)+int(d)<=256 and int(root):
                    self.pending=(stamp.decode(),token(root),int(a),int(d),[])
        elif b'SetVehicleSpawn' in row:
            m=SPAWN.match(row)
            if m and int(m[2]):
                self.spawn=m[2]
                self.active=token(self.spawn)
                self.when=m[1].decode()
                record(self.active,self.when,model=self.models.get(self.active,''),spawn=True)
        elif b'AccountLoginCharacterStatus_Character' in row:
            self.spawn=self.active=self.when=''
            self.snapshots=cover.Snapshots()
        elif b'_' in row and (b'|' in row or b'Vehicle' in row or b'entity attachment' in row):
            for cls,entity in MODEL.findall(row):
                if not (entity==self.spawn or b'Vehicle Control Flow' in row):
                    continue
                k=token(entity)
                if self.models.get(k)!=cls:
                    self.models[k]=cls
                    record(k,'',model=cls)

def changes(entries,root):
    groups={}
    # Match child cannons to the actual turret. A detached turret can receive
    # its stock gun in the very same save and must not count as a new cannon.
    turrets={eid:(port,attach) for attach,parent,port,code,eid in entries
             if parent==root and re.fullmatch(r'hardpoint_pdc_\d{1,3}',port)}
    for attach,parent,port,code,eid in entries:
        if parent in turrets and port.startswith('hardpoint_turret_weapon'):
            slot,installed=turrets[parent]
            if installed==attach:
                groups.setdefault((root,slot+'_gun'),[[],[]])[attach].append(code)
            continue
        if SLOT.fullmatch(port):
            groups.setdefault((parent,port),[[],[]])[attach].append(code)
    result=[]
    for (parent,port),(old,new) in groups.items():
        for i in range(max(len(old),len(new))):
            before=old[i] if i<len(old) else ''
            after=new[i] if i<len(new) else ''
            if before!=after:
                result.append([port,before,after,'主舰' if parent==root else parent[:5].upper()])
    return sorted(result,key=lambda row:row[0]) if turrets else result

# Only a complete save request can supply a historical reference, never a live status.
CANNON=re.compile(r'[a-z0-9]{2,10}_[a-z0-9_]*(?:cannon|repeater|gatling|scattergun|railgun|massdriver|laserbeam|tachyonbeam)[a-z0-9_]{0,65}',re.I)
def requested_mounts(entries,root):
    links={eid:(add,parent,port) for add,parent,port,_,eid in entries}
    direct={}
    swaps={}
    for add,parent,port,code,eid in entries:
        if not CANNON.fullmatch(code) or re.search(r'ammobox|barrel|firingmechanism|ventilation|powerarray',code,re.I):continue
        if parent!=root and parent not in links:
            swaps.setdefault((parent,port),[[],[]])[add].append(code.lower())
            continue
        if not add:continue
        # Traverse only attached parents. The same request may put stock guns back
        # on a turret that was removed from the ship.
        for _ in range(8):
            if parent==root:
                if re.fullmatch('hardpoint_[a-z0-9_]{1,78}',port):
                    direct.setdefault(port,[]).append(code.lower())
                break
            edge=links.get(parent)
            if not edge or not edge[0]:break
            _,parent,port=edge
    changes=Counter((old[0],new[0]) for old,new in swaps.values()
                    if len(old)==len(new)==1 and old!=new)
    return {'direct':direct,'swaps':[[a,b,n] for (a,b),n in changes.items()]} if direct or changes else None

class ShipBook:
    def __init__(self,path=BOOK):
        self.path=path
        self.lock=threading.RLock()
        self.profiles={}
        self.mount_notes={}
        self.error=''
        self.dirty=False
        self.importing=False
        self.report=''
        self.summary={}
        self.stream=Trace()
        self.reminders=cover.Reminders()
        self.seat=None
        self.manual=''
        self.model=self.selected=self.ship=''
        self.actual=[]
        self.pending=None
        self.change=None
        self.warned=None
        self.since=0
        self.context=''
        self.rev=0
        if path.exists():
            try:
                if path.stat().st_size>12*1024**2:raise ValueError()
                db=json.loads(path.read_bytes())
                if not isinstance(db,dict) or len(db)>96:raise ValueError()
                for k,v in db.items():
                    if not re.fullmatch('[0-9a-f]{20}',k) or not isinstance(v,dict):raise ValueError()
                    if not all(isinstance(v.get(a),str) for a in ('model','alias','spawn','seen','saved')):raise ValueError()
                    if v.get('expected')!=[] and not valid(v.get('expected')):raise ValueError()
                    if v.get('observed',[])!=[] and not valid(v['observed']):raise ValueError()
                    if not isinstance(v.get('observedAt',''),str):raise ValueError()
                    if not isinstance(v.get('history'),list):raise ValueError()
                    for name in ('modified','insuredAt','receipt','attempt'):
                        if name in v:localtime(v[name])
                    if v.get('result','') not in ('','pending','failed','ok'):raise ValueError()
                    for e in v['history']:
                        if not isinstance(e['time'],str) or not isinstance(e['id'],str) or not isinstance(e['parts'],list):raise ValueError()
                        localtime(e['time'])
                        for row in e['parts']:
                            if not isinstance(row,list) or len(row)!=4 or not all(isinstance(s,str) for s in row):raise ValueError()
                    for name in ('expected','observed'):
                        if v.get(name) and v[name]!=names(v[name]):
                            v[name]=names(v[name])
                            self.dirty=True
                self.profiles=db
            except (ValueError,TypeError,KeyError,OSError,OverflowError):
                self.error='档案文件异常，已停止写入并保留原文件'

    def flush(self):
        with self.lock:
            if not self.dirty or self.error:return
            try:
                self.path.parent.mkdir(parents=True,exist_ok=True)
                tmp=self.path.with_suffix('.tmp-'+secrets.token_hex(6))
                data=json.dumps(self.profiles,ensure_ascii=False,separators=(',',':')).encode()
                if len(data)>12*1024**2:raise OSError()
                with tmp.open('xb') as f:f.write(data)
                os.replace(tmp,self.path)
                self.dirty=False
            except OSError:
                self.error='档案写入失败，本次变更仅在内存中'

    def record(self,k,stamp,model=b'',spawn=False,entries=None,snapshot=None,live=False):
        with self.lock:
            if stamp:
                try:localtime(stamp)
                except (ValueError,OverflowError,OSError):return
            parts=changes(entries,k) if entries else []
            if k not in self.profiles:
                if not stamp:return
                if len(self.profiles)>=96:
                    self.report='档案已满，请先删除不用的档案'
                    return
                self.profiles[k]=dict(model='',alias='',spawn='',seen='',expected=[],saved='',history=[])
            p=self.profiles[k]
            changed=notify=False
            if model and not p['model']:
                p['model']=model.decode()
                changed=True
            if spawn and stamp>p['spawn']:
                p['spawn']=stamp
                changed=True
            if snapshot:
                start,result=snapshot
                if cover.apply(p,start,stamp,result):
                    changed=True
                    notify=p.get('attempt')==start and cover.status(p)['state']!='check'
            if entries:
                if stamp>=self.mount_notes.get(k,('',None))[0]:
                    self.mount_notes[k]=(stamp,requested_mounts(entries,k))
                last=p.get('modified') or next((e['time'] for e in p['history']), '')
                if cover.moment(stamp)>cover.moment(last):
                    p['modified']=stamp
                    changed=notify=True
            if parts:
                key=token((stamp+repr(parts)).encode())
                if not any(e['id']==key for e in p['history']):
                    if any(r[0].startswith('hardpoint_pdc_') for r in parts):
                        # Supersede the partial child-only record from older versions.
                        p['history']=[e for e in p['history'] if e['time']!=stamp or any(
                            r[0].startswith('hardpoint_pdc_') for r in e['parts'])]
                    p['history'].append(dict(time=stamp,id=key,parts=parts))
                    p['history'].sort(key=lambda e:e['time'],reverse=True)
                    del p['history'][32:]
                    changed=True
            if changed:
                if live and notify:self.reminders.push(k,p,stamp)
                self.dirty=True
                p['seen']=max(stamp,p['seen'])
                self.rev+=1

    def reset(self):
        with self.lock:
            self.stream=Trace()
            self.mount_notes.clear()
            self.reminders=cover.Reminders()
            self.seat=None
            self.summary={}
            self.pending=None
            self.model=self.ship=self.selected=self.manual=''
            self.actual=[]
            self.role=0

    def read(self,row,live=False):
        with self.lock:self.stream.feed(row,self.record,live)

    def history_import(self,path):
        # Only on explicit local request. Match the current build, ignore other clients.
        with path.open('rb') as f:m=re.search(rb'BackupNameAttachment=" Build\((\d+)\)',f.read(4096))
        if not m:raise ValueError('无法匹配当前游戏版本')
        folder=path.parent/'logbackups'
        if not folder.is_dir() or folder.is_symlink() or folder.is_junction():raise ValueError('没有可用的历史日志')
        files=sorted((f for f in folder.glob('Game Build('+m[1].decode()+') *.log')
            if f.is_file() and not f.is_symlink()),key=lambda f:f.stat().st_mtime,reverse=True)[:8]
        used=n=0
        for f in reversed(files):
            size=f.stat().st_size
            if size>24*1024**2 or used+size>72*1024**2:continue
            with f.open('rb') as fp:raw=fp.read(size)
            used+=size
            tr=Trace()
            for row in raw.splitlines():tr.feed(row,self.record)
            n+=1
        self.flush()
        self.report='已核对同版本历史日志 '+str(n)+' 份，重复记录已跳过'

    def begin_import(self,path):
        if self.importing or not path:raise ValueError('请先启用游戏日志')
        def load():
            try:self.history_import(path)
            except (OSError,ValueError):self.report='未找到可读的同版本历史日志'
            finally:self.importing=False
        self.importing=True
        threading.Thread(target=load,daemon=True,name='fit-history').start()


    def sample(self,snap,now):
        r=snap.get('latest')
        ok=(snap.get('fresh') and r is not None and r.game.state==3 and
            now-snap.get('last_progress',now)<2.5 and r.vehicle.state.class_name)
        self.update(r.vehicle.state.class_name if ok else '',r.vehicle.state.name if ok else '',
                    r.actor.state.crew_role if ok else 0,[w.name for w in r.weapons.weapons] if ok else [],
                    now,snap.get('generation',0))

    def update(self,model,ship,role,items,now,generation=0):
        with self.lock:
            candidate=self.stream.active
            seat=(candidate,self.stream.when,model,role,generation)
            if self.seat!=seat:
                self.manual=''
                self.seat=seat
                self.change=self.warned=self.pending=None
                self.context=secrets.token_hex(8)
            self.model=model
            self.ship=ship[:140]
            self.actual=names(items) if valid(items) else []
            found=self.profiles.get(candidate)
            auto=bool(model and found and found['model'].casefold()==model.casefold())
            self.selected=self.manual or (candidate if auto else '')
            expected,request=reference(self.profiles.get(self.selected,{}),self.actual)
            state='等待驾驶'
            if model:
                if role!=1:state='等待驾驶员席位'
                elif not self.selected:state='请选择档案'
                elif not expected:state='未设预期'
                elif not self.actual:state='武器清单不完整'
                else:state='核对中'
            key=(self.selected,counts(expected),counts(self.actual),state)
            if self.change!=key:
                if self.change and self.change[0]!=self.selected:self.warned=None
                self.change=key
                self.since=now
                self.pending=None
            # A stable pilot observation is a reference only. Never replace the chosen target.
            if role==1 and self.selected and self.actual and now-self.since>=5:
                p=self.profiles[self.selected]
                if p.get('observed')!=self.actual:
                    p.update(observed=self.actual,observedAt=time.strftime('%Y-%m-%d %H:%M:%S'))
                    self.dirty=True
            if state=='核对中' and now-self.since>=5:
                if counts(expected)==counts(self.actual):
                    state='与请求一致' if request else '武器一致'
                    self.warned=None
                else:
                    state='与请求有差异' if request else '武器不符'
                    if not self.warned:
                        self.pending=now
                        self.warned=True
            self.summary=dict(state=state,alert=state in ('武器不符','与请求有差异'),pilot=role==1,
                              cover=cover.status(self.profiles.get(self.selected,{})),fromRequest=bool(request),
                              source='手动选用' if self.manual else '叫船记录匹配' if self.selected else '')
            self.role=role
            self.generation=generation

    def mount_note(self,model):
        with self.lock:
            p=self.profiles.get(self.selected)
            if not p or self.model!=model or self.error or p.get('model','').casefold()!=model.casefold():return
            stamp,note=self.mount_notes.get(self.selected,('',None))
            if note and p.get('modified')==stamp:
                return dict(note,time=localtime(stamp))

    def next_voice(self,enabled,now,since):
        with self.lock:
            when,self.pending=self.pending,None
            if (when is not None and when>=since and now-when<10 and
                    'weaponCheck' in enabled and self.summary.get('alert')):
                if self.summary.get('fromRequest'):
                    return '舰长，武器和改装请求有差异，请检查配置。'
                return '舰长，当前武器与预期不符，请核对档案和改装保存状态。'
            return self.reminders.next(self.profiles,enabled,now,since)

    def view(self,k='',remote=False):
        with self.lock:
            result=dict(self.summary,ship=self.ship,model=self.model,actual=self.actual)
            result['target'],_=reference(self.profiles.get(self.selected,{}),self.actual)
            if remote:return result
            order=sorted(self.profiles,key=lambda i:(i==self.selected,i==self.stream.active,self.profiles[i]['seen']),reverse=True)
            if k not in self.profiles:k=next(iter(order),'')
            cards=[dict(id=i,called=i==self.stream.active,model=self.profiles[i]['model'],alias=self.profiles[i]['alias'],
                        cover=cover.status(self.profiles[i]),total=len(self.profiles[i]['history'])) for i in order]
            p=self.profiles.get(k,{})
            result.update(archiveCover=cover.detail(p),cards=cards,selected=self.selected,id=k,session=self.context,rev=self.rev,
                          expected=p.get('expected',[]),saved=p.get('saved',''),
                          observed=p.get('observed',[]),observedAt=p.get('observedAt',''),
                          spawn=localtime(p['spawn']) if p.get('spawn') else '',
                          history=[dict(time=localtime(e['time']),parts=e['parts']) for e in p.get('history',[])],
                          info=self.error or ('正在核对历史日志' if self.importing else self.report))
            return result

    def action(self,request,path):
        with self.lock:
            k=request.get('id','')
            op=request.get('op','view')
            if not isinstance(k,str):raise ValueError('档案编号无效')
            if op=='view':return self.view(k)
            if self.error:raise ValueError(self.error)
            if self.importing:raise ValueError('导入中，请稍后重试')
            if op=='import':
                self.begin_import(path)
                return self.view(k)
            if op not in ('create','use','edit','delete'):raise ValueError('未知操作')
            if op!='create' and k not in self.profiles:raise ValueError('档案已更新，请重新选择')
            if request.get('rev')!=self.rev:raise ValueError('档案已更新，请刷新后重试')
            if op in ('create','use'):
                if not self.model or getattr(self,'role',0)!=1 or request.get('session')!=self.context:
                    raise ValueError('请在驾驶员座位确认飞船后重试')
                if op=='create':
                    k=secrets.token_hex(10)
                    self.record(k,datetime.now().astimezone().isoformat(),self.model.encode())
                    if k not in self.profiles:raise ValueError('档案已满')
                    self.profiles[k]['alias']='自定义 '+k[:5].upper()
                p=self.profiles[k]
                if p['model'] and p['model'].casefold()!=self.model.casefold():
                    raise ValueError('船型不同，请另选档案')
                if not p['model']:
                    p['model']=self.model
                    self.dirty=True
                self.manual=k
            elif op=='edit':
                alias=request.get('alias','')
                items=request.get('expected')
                if not isinstance(alias,str) or len(alias)>32 or not alias.isprintable():
                    raise ValueError('名称限 32 个可显示字符')
                if items!=[] and not valid(items):raise ValueError('请检查武器清单，最多 48 件')
                if k==self.selected and counts(items)!=counts(self.profiles[k]['expected']):
                    self.warned=None
                self.profiles[k].update(alias=alias.strip(),expected=names(items),saved=time.strftime('%Y-%m-%d %H:%M:%S'))
                self.dirty=True
            elif op=='delete':
                del self.profiles[k]
                if self.manual==k:self.manual=''
                k=''
                self.dirty=True
            self.rev+=1
            if self.seat is not None:
                self.update(self.model,self.ship,self.role,self.actual,time.monotonic(),self.generation)
            self.flush()
            return self.view(k)
