"""Correlate ASOP equipment snapshots. No assumption about current policies."""
import re
import time
from datetime import datetime

STAMP=rb'^<([0-9T:.\-]{19,30}Z)> \[Notice\] '
REQUEST=re.compile(STAMP+rb'<TakeSnapshot request sent> Sending take snapshot request \[([0-9a-fA-F-]{1,64})\] to server for vehicle \[(\d{1,21})\]\.')
REPLY=re.compile(STAMP+rb'<RmTokenResponseTakeSnapshot> Received take snapshot response \[([0-9a-fA-F-]{1,64})\] from server, result: ([A-Za-z0-9_-]{1,60})(?:[ .\r]|$)')
LABELS={'unknown':'暂无记录','pending':'等待回执','failed':'快照请求失败','check':'改装后待核对',
        'recorded':'改装后有成功回执','snapshot':'有快照回执','timeout':'未收到回执'}
def moment(s):
    return datetime.fromisoformat(s).timestamp() if s else 0

def local(s):
    return datetime.fromisoformat(s).astimezone().strftime('%m-%d %H:%M:%S') if s else ''

class Snapshots:
    def __init__(self):
        self.queue={}
    def feed(self,row,token,record,live):
        m=REQUEST.match(row)
        if m and int(m[3]):
            stamp=m[1].decode()
            try:moment(stamp)
            except (ValueError,OverflowError,OSError):return
            key=m[2].lower()
            if key in self.queue:
                if self.queue[key]!=(token(m[3]),stamp):self.queue[key]=None
                return
            if len(self.queue)>=64:self.queue.pop(next(iter(self.queue)))
            root=token(m[3])
            self.queue[key]=(root,stamp)
            record(root,stamp,snapshot=(stamp,'pending'),live=live)
            return
        m=REPLY.match(row)
        if not m:return
        pair=self.queue.pop(m[2].lower(),None)
        if not pair:return
        root,start=pair
        end=m[1].decode()
        try:gap=moment(end)-moment(start)
        except (ValueError,OverflowError,OSError):return
        if 0<=gap<=120:
            record(root,end,snapshot=(start,'ok' if m[3]==b'Success' else 'failed'),live=live)

def apply(p,start,stamp,result):
    # Anchor coverage to request time, so later changes during the round trip stay unverified.
    changed=False
    if result=='ok' and moment(start)>moment(p.get('insuredAt')):
        p.update(insuredAt=start,receipt=stamp)
        changed=True
    latest=moment(p.get('attempt'))
    if moment(start)>latest or (moment(start)==latest and p.get('result')=='pending' and result!='pending'):
        p.update(attempt=start,result=result)
        changed=True
    return changed

def status(p):
    modified=p.get('modified') or next((e['time'] for e in p.get('history',[])), '')
    insured=p.get('insuredAt','')
    request=p.get('attempt','')
    covered=bool(insured and moment(insured)>moment(modified))
    if request and moment(request)>max(moment(modified),moment(insured)) and p.get('result') in ('failed','pending'):
        state=p['result']
        if state=='pending' and time.time()-moment(request)>120:state='timeout'
    elif covered:
        state='recorded' if modified else 'snapshot'
    else:state='check' if modified else 'unknown'
    return dict(state=state,label=LABELS[state],check=state in ('failed','check','timeout'))

def detail(p):
    return dict(status(p),modified=local(p.get('modified') or next((e['time'] for e in p.get('history',[])),'')),
                receipt=local(p.get('receipt')),requested=local(p.get('attempt')),result=p.get('result',''))

class Reminders:
    def __init__(self):
        self.waiting={}
    def push(self,k,p,stamp):
        if not -3<=time.time()-moment(stamp)<=30:return
        if len(self.waiting)>=48:self.waiting.pop(next(iter(self.waiting)))
        self.waiting[k]=(time.monotonic(),status(p)['state'])
    def next(self,profiles,enabled,now,since):
        for k,(start,kind) in list(self.waiting.items()):
            p=profiles.get(k)
            if not p or start<since or 'loadoutCover' not in enabled:
                del self.waiting[k]
                continue
            state=status(p)['state']
            if kind=='pending' and state=='pending' and now-start<125:continue
            if state=='timeout' and kind=='pending':
                self.waiting[k]=(now,state)
                start=now
            if now-start>22 or (state!=kind and state!='timeout'):
                del self.waiting[k]
                continue
            if now-start<(5 if state=='check' else .35):continue
            del self.waiting[k]
            msg={'recorded':'已收到改装后的装备保险成功回执。','snapshot':'已收到装备保险成功回执。',
                 'check':'收到改装保存请求，请核对装备保险。','failed':'装备保险快照请求失败，请检查终端。',
                 'timeout':'未收到装备保险回执，请核对终端。'}.get(state)
            if msg:
                ship={'AEGS_Idris_P':'伊德里斯','ANVL_Hornet_F7A_Mk2':'大黄蜂','ORIG_m80':'起源八零',
                      'RSI_Galaxy':'银河'}.get(p.get('model'),'')
                return (ship+'，' if ship else '')+msg
        return ''
