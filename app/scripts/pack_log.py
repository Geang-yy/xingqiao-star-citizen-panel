"""Reconstruct observed backpack changes from the current player's log only."""
import re
from collections import deque
from outfit import CODE, PORTS, describe

QUEUED = re.compile(r"Queued Request\[(\d+)\] Type\[(Store|Move|Interaction)\] for '.*?' \[(\d+)\] ")
DONE = re.compile(r"Request\[(\d+)\] for '.*?' \[(\d+)\] Type\[(Store|Move|Interaction)\] Result\[(\w+)\](?: Item\[(\d+)\])?")
CONTAINER = re.compile(r'(\d+):Container:\d+')
ENTITY = re.compile(r'([a-zA-Z0-9_]{1,134})_(\d{1,22})')
LABEL = {'helmet':'头盔','arms':'臂甲','core':'胸甲','legs':'腿甲','pack':'背包','suit':'基底服',
         'w1':'武器 1','w2':'武器 2','w3':'武器 3','side':'副手','tool':'工具 1','tool2':'工具 2'}
HANDS = ('weapon_attach_hand_right','weapon_attach_hand_left')

def value(s, tag):
    return s.partition(tag+'[')[2].partition(']')[0]

def container(s):
    ref=CONTAINER.fullmatch(s)
    return ref[1] if ref else ''

def name(code):
    return describe(code) or {'zh':code.replace('_',' ')}

class PackLog:
    def __init__(self):
        self.history=deque(maxlen=80)
        self.pending={}
        self.bags={}
        self.active=''
        self.removed={}
        self.attaching={}
        self.stored={}
        self.revision=0

    def reset_body(self):
        self.active=''
        self.removed.clear()
        self.attaching.clear()
        self.pending.clear()
        self.revision+=1

    def note(self,field,ts,action,code,amount,place):
        self.history.appendleft((int(ts),action,code,amount,place))
        self.revision+=1
        label=name(code)['zh']+(' × '+str(amount) if amount>1 else '')
        field.event(ts,'转移' if place in ('背包内','背包间','背包 → 其他库存','其他库存 → 背包') else action,
                    label+(' · '+place if place else ''))

    def attach(self,field,ts,obj,entity,code,port):
        if port=='body_itemport':
            self.reset_body()
            return
        slot=PORTS.get(port)
        if not slot and port not in HANDS:return
        if slot:self.removed.pop(slot,None)
        if slot=='pack':
            self.active=entity
            if entity not in self.bags:
                if len(self.bags)>=16:
                    old=next(iter(self.bags))
                    del self.bags[old]
                    self.stored={k:v for k,v in self.stored.items() if v[0]!=old}
                self.bags[entity]={}
            self.revision+=1
        # A successful interaction can assign a new entity; never match a similar name alone.
        ack=self.attaching.pop(entity,None)
        if ack and ack[0]==code and 0<=ts-ack[1]<=15:
            if slot:
                self.note(field,ts,'穿戴' if slot in ('suit','helmet','legs','core','arms','pack') else '挂载',
                          code,1,LABEL[slot])
            return
        old=self.stored.get(obj)
        if old and old[1]==code and old[0] in self.bags:
            self.adjust(old[0],code,-1,ts,obj)
            self.note(field,ts,'取出',code,1,'背包 → '+LABEL.get(slot,'手持'))

    def adjust(self,bag,code,delta,ts,exact=None):
        items=self.bags.get(bag)
        if items is None:return
        count=items.get(code,(0,0))[0]+delta
        if count>0:
            if code not in items and len(items)>=240:
                discard=min(items,key=lambda k:items[k][1])
                del items[discard]
                self.stored={k:v for k,v in self.stored.items() if v!=(bag,discard)}
            items[code]=(count,int(ts))
        else:items.pop(code,None)
        if delta<0:
            # A stack withdrawal has no stable old entity ID.
            if exact:self.stored.pop(exact,None)
            else:
                for obj in [k for k,v in self.stored.items() if v==(bag,code)][:-delta]:
                    del self.stored[obj]
        self.revision+=1

    def queue(self,pid,ts,s):
        m=QUEUED.match(s)
        if not m or m[3]!=pid:return
        num,kind,_=m.groups()
        self.pending.pop(num,None)
        src=container(value(s,'Source Inventory'))
        dst=container(value(s,'Target Inventory'))
        obj=value(s,'Item')
        if kind=='Store':
            match=ENTITY.fullmatch(obj)
            if not match or value(s,'Target Inventory') in ('','INVALID'):return
            code,qty=match[1],1
        else:
            code=value(s,'Source')
            count=value(s,'amount')
            if not CODE.fullmatch(code) or code=='NULL' or not re.fullmatch(r'[0-9]{1,6}',count):return
            qty=int(count)
            if not qty:return
        if len(self.pending)>=96:del self.pending[next(iter(self.pending))]
        self.pending[num]=(ts,kind,src,dst,code,qty,obj)

    def finish(self,field,ts,s):
        m=DONE.match(s)
        if not m or m[2]!=field.pid:return
        num,_,kind,result,entity=m.groups()
        row=self.pending.get(num)
        if not row or kind!=row[1]:return
        del self.pending[num]
        start,_,src,dst,code,qty,obj=row
        if result.lower()!='succeed' or not 0<=ts-start<=90:return
        source=src in self.bags
        target=dst in self.bags
        place=''
        if kind=='Store':
            if obj in self.stored:return
            for slot,(ref,actual,when) in list(field.kit.slots.items()):
                if ref!=obj or actual!=code or when>int(start):continue
                del field.kit.slots[slot]
                field.kit.changed=ts
                self.removed[slot]=int(ts)
                if slot=='pack':self.active=''
                place=LABEL[slot]
            if field.held and field.held['obj']==obj and field.held['time']<=start:
                field.held=None
                place='手持'
            if target:
                if len(self.stored)>=512:del self.stored[next(iter(self.stored))]
                self.stored[obj]=(dst,code)
                self.adjust(dst,code,1,ts)
            dest='背包' if target else '其他库存'
            self.note(field,ts,'卸下' if place and place!='手持' else '存入',code,1,
                      (place+' → ' if place else '')+dest)
            return
        if kind=='Interaction':
            if entity and entity!='0':
                if len(self.attaching)>=64:del self.attaching[next(iter(self.attaching))]
                self.attaching[entity]=(code,ts)
            if source:
                self.adjust(src,code,-qty,ts)
                self.note(field,ts,'取出',code,qty,'背包')
            return
        if src!=dst:
            if source:self.adjust(src,code,-qty,ts)
            if target:self.adjust(dst,code,qty,ts)
        text=name(code)['zh']+' × '+str(qty)
        field.moves.appendleft([int(ts),text])
        if source and target:action,place='转移','背包内' if src==dst else '背包间'
        elif source:action,place='取出','背包 → 其他库存'
        elif target:action,place='存入','其他库存 → 背包'
        else:action,place='转移','其他库存'
        self.note(field,ts,action,code,qty,place)

    def summary(self):
        items=self.bags.get(self.active,{})
        return dict(removed=self.removed.copy(),count=sum(n for n,_ in items.values()),
                    linked=bool(self.active),rev=self.revision,
                    latest=self.describe_event(self.history[0]) if self.history else None)

    @staticmethod
    def describe_event(event):
        ts,action,code,qty,place=event
        return dict(time=ts,action=action,item=name(code),qty=qty,place=place)

    def view(self):
        items=self.bags.get(self.active,{})
        return dict(linked=bool(self.active),
                    items=[dict(item=name(code),qty=count,time=ts) for code,(count,ts)
                           in sorted(items.items(),key=lambda e:-e[1][1])],
                    history=[self.describe_event(e) for e in self.history])
