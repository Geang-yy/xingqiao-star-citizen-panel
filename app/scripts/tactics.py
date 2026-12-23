"""Ground sorties, player-scoped equipment events and quantum navigation. Local only."""
import json
import os
import re
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

from connection_code import USER_DIR
from outfit import Outfit, describe, PORTS
from pack_log import PackLog
from equip_log import InjuryLog, SupplyLog, SURGERY

FILE=Path(USER_DIR)/'sorties-v1.json'
OPTIONS={'groundVitals':'生命、氧气与心率','groundDown':'倒地与死亡','qtReady':'量子准备与倒计时'}
EV=re.compile(rb'^<([0-9T:.\-]{19,30}Z)> \[Notice\] <(AccountLoginCharacterStatus_Character|AttachmentReceived|Inventory Mgmt Request Queued|Player Inventory Request Complete|EquipItem|SHUDEvent_OnNotification|MED BED HEAL|Calculate Route|Quantum Drive Arrived - Arrived at Final Destination|QT Replica Abort In Flight|Player Selected Quantum Target - Local|CMapDisplayStarMap::CancelQuantumRoute)> (.+)')
ITEM=re.compile(r'Player\[([^\]]+)\] Attachment\[([^,]+), (\w{1,100}), (\d+)\] Status\[\w+\] Port\[(\w+)\]',re.ASCII)
SHIP=re.compile(r'\| ([A-Za-z0-9_]{2,110})_(\d{8,21})\[(\d+)\]\|')
SLOTS={'module_attach':'模块','magazine_attach':'弹匣','underbarrel_attach':'下挂','optics_attach':'瞄具','barrel_attach':'枪口','muzzle_attach':'枪口'}
def clock(t):
    return time.strftime('%H:%M:%S',time.localtime(t))
def show_item(code):
    title=describe(code)
    if title:return title['zh']
    c=code.lower()
    if c.startswith('crlf_medgun'):return '医疗枪药剂' if 'vial' in c else '医疗枪'
    for name,cn in [('volt_rifle_energy_01','VOLT 能量步枪'),('behr_rifle_ballistic_02','BEHR 实弹步枪')]:
        if c.startswith(name):return cn+('弹匣' if '_mag' in c else '')
    if c.startswith('drink_can_fizzz'):return 'Fizzz 饮料'
    if '_optics_' in c:
        x=re.search(r'_(\d+)_(\d+)x_',c)
        if x:return x[1]+'.'+x[2]+'× 瞄准镜'
    if '_lasr_' in c:return '激光指示器'
    if '_barrel_supp_' in c:return '消音器'
    return re.sub(r'_\d{8,}$','',code)[:60]

def hand_detail(code):
    obj=describe(code,True)
    if obj.get('zh')==code.replace('_',' '):
        label=show_item(code)
        if label!=code:obj['zh']=label
    return obj

def age_ok(ts,now,limit=14):
    return -3<=now-ts<=limit

class FieldLog:
    def __init__(self):
        self.kit=Outfit()
        self.name=self.pid=''
        self.held=None
        self.pack=PackLog()
        self.injury=InjuryLog()
        self.supplies=SupplyLog()
        self.session_start=0.0
        self.history=deque(maxlen=300)
        self.missions={}
        self.completed=deque(maxlen=12)
        self.route={}
        self.notices=deque(maxlen=12)
        self.moves=deque(maxlen=12)
        self.nav=deque(maxlen=12)

    def event(self,ts,kind,text):
        item=[int(ts),kind,text]
        if not self.history or self.history[-1]!=item:self.history.append(item)

    def mission(self,when,mid,kind,text):
        ts=int(when.timestamp())
        self.event(ts,kind,text)
        if kind=='接取合约':
            if len(self.missions)>=64:self.missions.pop(next(iter(self.missions)))
            self.missions[mid]=(ts,text)
        elif kind in ('合约完成','合约失败','合约放弃') and mid in self.missions:
            begin,title=self.missions.pop(mid)
            if ts>=begin:
                events=[e for e in self.history if begin<=e[0]<=ts]
                self.completed.appendleft(dict(start=begin,end=ts,reason=kind,title=title,events=events[-100:],logOnly=True))

    def feed(self,row,live):
        if len(row)>8192:return
        m=EV.match(row)
        if not m:return
        stamp,tag,s=(x.decode('utf8','replace') for x in m.groups())
        try:ts=datetime.fromisoformat(stamp).timestamp()
        except (ValueError,OSError,OverflowError):return
        if tag=='AccountLoginCharacterStatus_Character':
            x=re.search(r'\bgeid (\d+) .*? - name (.+?) - state STATE_CURRENT\b',s)
            if x:
                new=(x.group(1),x.group(2))
                if self.pid and (self.pid,self.name)!=new:
                    self.__init__()
                elif self.pid:
                    # The same character logging in again is a new session;
                    # never carry the previous session's injury/supplies into it.
                    self.injury.reset('new_session')
                    self.supplies.reset('new_session')
                    self.kit=Outfit()
                    self.pack.reset_body()
                    self.held=None
                    self.history.clear()
                self.pid,self.name=new
                self.session_start=ts
            return
        if tag=='AttachmentReceived':
            a=ITEM.match(s)
            if not a or not self.name or a[1]!=self.name:return
            _,obj,code,entity,port=a.groups()
            # Drag previews precede the server acknowledgement and can be cancelled.
            if obj=='Inventory_LocalAttach_Item' or code=='Default' or 'Status[local]' in s or 'Status[persistent]' not in s:return
            self.supplies.attach(ts,self.name,code,entity,port.lower())
            self.pack.attach(self,ts,obj,entity,code,port.lower())
            self.kit.observe(port,obj,code,ts)
            port=port.lower()
            if port=='body_itemport':self.held=None
            if port in ('weapon_attach_hand_right','weapon_attach_hand_left'):
                if not self.held or self.held['obj']!=obj:
                    self.event(ts,'手持',show_item(code))
                self.held=dict(obj=obj,code=code,name=show_item(code),time=ts,parts={},codes={},accept=True)
            elif self.held and self.held['obj']==obj:
                self.held=None
            elif self.held and port in PORTS:
                self.held['accept']=False
            elif self.held and self.held['accept'] and 0<=ts-self.held['time']<.25 and port in SLOTS:
                self.held['parts'][SLOTS[port]]=show_item(code)
                self.held['codes'][SLOTS[port]]=code
            return
        if tag=='SHUDEvent_OnNotification':
            if not self.name or ts<self.session_start:return
            notice=re.match(r'^Added notification "([^"\r\n]{1,240})" \[(\d+)\] to queue\.',s)
            if notice:
                self.injury.on_notification(ts,notice.group(1),notice.group(2))
            return
        if tag=='MED BED HEAL':
            if not self.name:return
            surgery=SURGERY.match(s)
            if not surgery:return
            flags={k:surgery.group(k).lower()=='true' for k in ('head','torso','leftArm','rightArm','leftLeg','rightLeg')}
            self.injury.on_surgery(ts,surgery.group('actor').strip(),surgery.group('client').strip(),
                                   surgery.group('result'),flags,self.name)
            return
        if tag=='Inventory Mgmt Request Queued':
            if self.name:self.supplies.inventory_queued(ts,self.name,s)
            self.pack.queue(self.pid,ts,s)
            return
        if tag=='Player Inventory Request Complete':
            if self.name:self.supplies.inventory_done(ts,self.name,s)
            self.pack.finish(self,ts,s)
            return
        if tag=='CMapDisplayStarMap::CancelQuantumRoute':
            self.route={}
            return
        if tag=='QT Replica Abort In Flight':
            match=re.search(r'\bVehicle: (\d+)',s)
            if not match or 'QTStarted: 1' not in s:return
            vessel=match[1]
            model=''
            what='航行中断'
        else:
            ref=SHIP.search(s)
            if not ref:return
            model,vessel,_=ref.groups()
            if tag=='Calculate Route':
                x=re.search(r'Successfully calculated route to (\d+) fuel estimate ([\d.]+)',s)
                if x and re.fullmatch(r'\d{1,12}(?:\.\d{1,12})?',x[2]):
                    self.route=dict(model=model,vessel=vessel,point=x[1],fuel=float(x[2]),ts=ts)
                return
            if tag=='Player Selected Quantum Target - Local':
                what='已选目标'
                self.route={}
            else:what='抵达终点'
        if not model and self.route.get('vessel')==vessel:model=self.route['model']
        self.nav.appendleft([int(ts),what,model])
        if live and what!='已选目标':self.notices.append((ts,what,model,vessel))

    def public(self):
        held=self.held
        return dict(gear=self.kit.public(),pack=self.pack.summary(),
                    injury=self.injury.public(),supplies=self.supplies.public(),
                    hand=dict(name=held['name'],time=int(held['time']),parts=held['parts'].copy(),
                              item=hand_detail(held['code']),
                              addons={k:hand_detail(code) for k,code in held['codes'].items()}) if held else None,
                    moves=list(self.moves)[:4],nav=list(self.nav)[:4])

    def reset_after_respawn(self,reason='重生'):
        self.held=None
        self.kit=Outfit()
        self.pack.reset_body()
        self.injury.reset(reason)
        self.supplies.reset(reason)

class Recorder:
    def __init__(self,path=FILE):
        self.path=path
        self.lock=threading.RLock()
        self.buffer=deque(maxlen=128)
        self.speech=deque(maxlen=12)
        self.cool={}
        self.current=None
        self.past=[]
        self.logs=[]
        self.cutoff=0
        self.dead=False
        self.enabled=True
        self.issue=''
        self.public={}
        self.log=FieldLog()
        self.prev=None
        self.last_ok=self.last_save=self.last_point=0
        self.qt={}
        self.finish=None
        self.last_episode=None
        self.last_alarm={}
        self.dirty=False
        if path.is_file():
            try:
                if path.stat().st_size>9*1024**2:raise ValueError()
                data=json.loads(path.read_bytes())
                if not isinstance(data.get('enabled'),bool):raise ValueError()
                self.enabled=data['enabled']
                self.past=data['past']
                self.cutoff=int(data.get('cutoff',0))
                self.logs=data.get('logs',[])
                if not isinstance(self.logs,list) or any(not isinstance(e,dict) for e in self.logs):raise ValueError()
                if not isinstance(self.past,list) or any(not isinstance(e,dict) for e in self.past):raise ValueError()
                if data.get('current'):
                    e=data['current']
                    e['reason']='上次记录结束'
                    self.past.insert(0,e)
                    self.past=self.past[:24]
            except (ValueError,AttributeError,KeyError,OSError,TypeError):
                self.issue='复盘文件异常，已保留原文件'
                self.past=[]
                self.logs=[]

    def save(self):
        if self.issue or not self.dirty:return
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            temp=self.path.with_suffix('.tmp')
            payload=json.dumps(dict(enabled=self.enabled,current=self.current,past=self.past,logs=self.logs,cutoff=self.cutoff),ensure_ascii=False,allow_nan=False).encode()
            if len(payload)>9*1024**2 or temp.is_symlink():raise OSError()
            temp.write_bytes(payload)
            os.replace(temp,self.path)
            self.last_save=time.monotonic()
            self.dirty=False
        except (ValueError,OSError):
            self.issue='记录写入失败，仅保留在内存中'

    def close(self,reason):
        if self.current:
            self.current['reason']=reason
            self.past.insert(0,self.current)
            self.past=self.past[:24]
            self.current=None
            self.dirty=True
            self.last_save=0

    def reset_log(self):
        with self.lock:
            self.close('日志切换')
            self.dead=False
            self.last_episode=None
            self.last_alarm.clear()
            self.log=FieldLog()
            self.finish=None
            self.prev=None
            self.qt={}
            self.public={}

    def pack_view(self):
        with self.lock:
            return json.dumps(self.log.pack.view(),ensure_ascii=False,allow_nan=False).encode()

    def panel(self,op):
        with self.lock:
            if op in ('pause','resume','split','clear'):
                if op=='clear':
                    self.current=None
                    self.past=[]
                    self.logs=[]
                    self.cutoff=int(time.time())
                    self.log.completed.clear()
                    self.log.history.clear()
                elif op=='split':self.close('手动结束')
                elif op=='pause':
                    self.close('已暂停')
                    self.enabled=False
                    self.cutoff=int(time.time())
                elif not self.enabled:
                    self.enabled=True
                    self.cutoff=int(time.time())
                self.dirty=True
                self.save()
            elif op!='view':raise ValueError()
            return json.dumps(dict(error=self.issue,enabled=self.enabled,current=self.current,
                        past=self.past,logs=self.logs),ensure_ascii=False,allow_nan=False).encode()

    def add(self,ts,kind,msg):
        rec=self.current
        if not rec:return
        event=[int(ts),kind,msg]
        if event not in rec['events'][-3:]:
            rec['events'].append(event)
            rec['events']=rec['events'][-120:]
            self.dirty=True

    def feed(self,row,live):
        with self.lock:
            last=self.log.history[-1] if self.log.history else None
            self.log.feed(row,live)
            if live and self.log.history and self.log.history[-1] is not last:
                self.add(*self.log.history[-1])

    def mission(self,when,mid,kind,text,live):
        with self.lock:
            previous=self.log.completed[0] if self.log.completed else None
            self.log.mission(when,mid,kind,text)
            if self.enabled and self.log.completed and self.log.completed[0] is not previous:
                item=self.log.completed[0]
                if item['start']>self.cutoff and item not in self.logs:
                    self.logs=sorted([item,*self.logs],key=lambda e:e.get('end',0),reverse=True)[:12]
                    self.dirty=True
            if live:
                self.add(when.timestamp(),kind,text)
                if self.current and kind.startswith('合约') and self.current['title'] in ('',text):
                    self.current['title']=text
                    self.close(kind)

    def event_frame(self,r,now):
        # The telemetry loop must never wait for disk I/O or history rendering.
        for e in r.events.events:
            if e.type in (2,5,6):
                self.buffer.append((now,e.type))

    def say(self,key,msg,now,delay=0):
        if now<self.cool.get(msg,0):return
        self.cool[msg]=now+delay
        self.speech.append((now,key,msg))

    def next_voice(self,enabled,now,since):
        with self.lock:
            while self.speech:
                t,k,s=self.speech.popleft()
                if t>=since and now-t<7 and k in enabled:return s
        return ''

    def point(self,now,ts,d):
        c=d.get('crew') or {}
        hp,o2,*_=c['vitals']
        hr=c.get('heart')
        hp=round(100*hp,1) if hp is not None else None
        o2=round(100*o2,1) if o2 is not None else None
        hr=round(hr,1) if hr is not None else None
        title=(c.get('task') or {}).get('title','')[:110]
        if self.enabled and not self.current:
            self.current=dict(start=int(ts),end=int(ts),title=title,place=d.get('place','')[:110],
                  events=[],points=[],low=None,peak=None,oxygen=None,losses=0,downs=0,reason='记录中')
            self.last_point=0
            self.prev=None
        rec=self.current
        if rec:
            rec['end']=int(ts)
            if title and not rec['title']:rec['title']=title
            if not rec['place']:rec['place']=d.get('place','')[:110]
            for k,val,fn in [('low',hp,min),('oxygen',o2,min),('peak',hr,max)]:
                if val is not None:rec[k]=val if rec[k] is None else fn(val,rec[k])
            if now-self.last_point>=1 or not rec['points']:
                rec['points'].append([int(ts)-rec['start'],hp,hr,o2])
                if len(rec['points'])>1800:rec['points']=rec['points'][::2]
                self.last_point=now
                self.dirty=True
        if self.prev is not None and hp is not None and self.prev-hp>=1:
            self.add(ts,'生命下降',f'{self.prev:g}% → {hp:g}%')
            if rec:rec['losses']+=1
            self.say('groundVitals','生命值下降',now,15)
        self.prev=hp
        alerts=[]
        for val,threshold,clear,label in [(hp,30,40,'生命危急'),(o2,20,30,'氧气过低'),(hr,160,145,'心率过高')]:
            if val is None:continue
            limit=clear if self.last_alarm.get(label) else threshold
            active=val>=limit if label=='心率过高' else val<=limit
            if active:
                alerts.append(label)
                if not self.last_alarm.get(label):
                    self.say('groundVitals',label,now,30)
                    self.add(ts,'提醒',label)
            self.last_alarm[label]=active
        return alerts


    def navigation(self,d,now,ts,vessel):
        model=d.get('model') or ''
        mode=d.get('quantum')
        if not self.qt or self.qt['model']!=model or (vessel and self.qt.get('vessel') and self.qt['vessel']!=vessel):
            self.qt=dict(model=model,mode=None,ready=False,count=False,start=None,result='',expires=0)
            self.finish=None
        q=self.qt
        if vessel:q['vessel']=vessel
        if not model or mode not in (1,2,3,4,5):return {}
        if mode==4 and q['mode']!=4:
            q.update(start=now,count=False,result='',eta=None,distance=None)
            self.finish=None
        if q['mode']==4 and mode!=4:
            self.finish=now
        if mode==3 and min(d.get('spool') or 0,d.get('cal') or 0)>=.999:
            if not q['ready']:self.say('qtReady','量子引擎已准备就绪',now,12)
            q['ready']=True
        if mode!=3:q['ready']=False
        eta=d.get('eta')
        if mode==4 and eta is not None and eta>=0:
            if not q['count'] and 0<eta<=30 and (q.get('eta') or 0)>30:
                self.say('qtReady','预计还有'+str(max(1,round(eta)))+'秒抵达目的地',now)
                q['count']=True
            q['eta']=eta
        else:q['eta']=None
        if mode==4 and (d.get('dist') or 0)>0:
            q['distance']=max(q.get('distance') or 0,d['dist'])
        elif mode!=4:q['distance']=None
        q['mode']=mode
        while self.log.notices:
            stamp,kind,ship,entity=self.log.notices.popleft()
            if not age_ok(stamp,ts,8) or (ship and ship.lower()!=model.lower()):continue
            if vessel and vessel!=entity:continue
            if not ship and not vessel:continue
            if q['result']:continue
            if mode==4 or self.finish is not None:
                q['result']=kind
                q['expires']=now+12
                self.finish=None
                self.say('qt','已抵达目的地' if kind=='抵达终点' else '量子航行中断',now,8)
        if self.finish is not None and now-self.finish>3:
            if not q['result']:
                self.say('qt','量子航行结束',now,5)
                q.update(result='航行结束 · 未确认抵达',expires=now+10)
            self.finish=None
        route=self.log.route
        out=dict(result=q['result'] if now<q['expires'] else '',distance=q.get('distance'),
                 elapsed=int(now-q['start']) if mode==4 and q['start'] is not None else None)
        if (route and route['model'].lower()==model.lower() and age_ok(route['ts'],ts,1200)
                and (not vessel or vessel==route['vessel'])):
            out['fuel']=route['fuel']
            out['at']=clock(route['ts'])
        return out

    def sample(self,snap,now,vessel=''):
        import mfd
        ts=time.time()
        with self.lock:
            if (snap.get('status')!='CONNECTED' or not snap['fresh'] or now-snap.get('last_progress',now)>2.5 or
                    snap['latest'] is None or snap['latest'].game.state!=3):
                self.prev=None
                self.finish=None
                self.qt={}
                self.public={}
                if now-self.last_ok>12:self.close('遥测断开')
                if self.dirty:self.save()
                return
            self.last_ok=now
            d=mfd.encode(snap,None)
            c=d.get('crew') or {}
            field=not d.get('ship') and c.get('movement') in (1,2)
            notices=[]
            if self.dead and field and (c['vitals'][0] or 0)>0 and now-self.last_episode[1]>3:
                self.dead=False
            if field and not self.dead:
                notices=self.point(now,ts,d)
            else:
                self.prev=None
                self.last_alarm.clear()
            while self.buffer:
                tick,event=self.buffer.popleft()
                if now-tick>4:continue
                text={6:'已倒地',2:'角色死亡',5:'重新部署'}[event]
                if self.last_episode and self.last_episode[0]==event and tick-self.last_episode[1]<3:continue
                self.last_episode=(event,tick)
                self.add(ts,'人员',text)
                if event==6 and self.current:self.current['downs']+=1
                self.say('groundDown',text,now,5)
                if event in (2,5):
                    self.dead=event==2
                    if self.dead:
                        self.log.held=None
                        self.log.kit=Outfit()
                        self.log.pack.reset_body()
                    self.log.injury.reset('重生')
                    self.log.supplies.reset('重生')
                    self.close(text)
            if not field and (d.get('ship') or c.get('movement')==3):self.close('已入座')
            if self.current and ts-self.current['start']>=7200:self.close('两小时分段')
            if self.last_episode and now-self.last_episode[1]<6:
                notices.append({6:'已倒地',2:'角色死亡',5:'重新部署'}[self.last_episode[0]])
            data=self.log.public()
            title=(c.get('task') or {}).get('title')
            matches=[start for start,name in self.log.missions.values() if name==title or not title]
            if len(matches)==1 and 0<=ts-matches[0]<=86400:data['missionSeconds']=int(ts-matches[0])
            data.update(navdata=self.navigation(d,now,ts,vessel),alerts=notices,enabled=self.enabled,
                        error=bool(self.issue),active=bool(self.current))
            if self.current:
                rec=self.current
                data.update(seconds=max(0,rec['end']-rec['start']),points=rec['points'][-60:],
                            low=rec['low'],peak=rec['peak'],downs=rec['downs'])
            self.public=data
            if self.dirty and (not self.last_save or now-self.last_save>=10):self.save()
