"""Local command vocabulary, telemetry checks and alert edges. No keyboard injection."""
import re
import time
from dataclasses import dataclass

import cockpit
import mfd

DANGER = cockpit.M.DANGEROUS_ACTIONS
@dataclass(frozen=True)
class Intent:
    key: str
    target: str = ''
    kind: str = 'action'

COMMANDS = {}
def add(intent, *phrases):
    for word in phrases:
        if word in COMMANDS: raise ValueError(word)
        COMMANDS[word] = intent

for key, name in cockpit.NAMES.items():
    label = name.translate(str.maketrans('123','一二三'))
    if key in DANGER:
        add(Intent(key), '准备'+label, '启动'+label)
        add(Intent(key,kind='confirm'), '确认'+label)
    elif key.startswith('emote_'):
        add(Intent(key), '表情'+label)
    else:
        prefix = '切换' if cockpit.CELLS[key].get('kind')!='trigger' else '执行'
        add(Intent(key),prefix+label)
for key, on, off, a, b in [
        ('gear','放下起落架','收起起落架','已放下','已收起'),
        ('lights','打开外灯','关闭外灯','已开','已关'),
        ('doors_open','打开舱门','关闭舱门','已开','已关'),
        ('doors_lock','锁定舱门','解锁舱门','已锁','未锁'),
        ('ifcs_coupled','开启耦合','关闭耦合','已耦合','已解耦'),
        ('ifcs_cruise','开启巡航','关闭巡航','已开','已关'),
        ('master-mode','切换战斗模式','切换导航模式','战斗','导航')]:
    add(Intent(key,a),on)
    add(Intent(key,b),off)
for key,words in {
        'v_atc_request':('申请降落','申请起飞','呼叫空管'),
        'v_invoke_ping':('发射扫描脉冲','主动扫描'),
        'v_scanning_trigger_scan':('扫描目标',),
        'v_target_hail':('呼叫目标',),'v_flightready':('飞行准备',),
        'v_starmap':('切换星图',),'visor_wipe':('擦拭面罩',),
        'v_self_destruct':('启动自毁程序',),
        'v_emergency_exit':('紧急撤离',)
        }.items(): add(Intent(key),*words)
for word in ('汇报舰况','汇报燃料','汇报飞行状态','汇报反制措施','汇报护盾','汇报起落架'):
    add(Intent(word,kind='report'),word)
add(Intent('取消',kind='cancel'),'取消','取消操作','取消确认')

def vocabulary(aliases):
    result=COMMANDS.copy()
    for key,word in aliases.items():
        if key not in COMMANDS or COMMANDS[key].kind!='action' or COMMANDS[key].key in DANGER:
            raise ValueError('仅普通操作可添加别名')
        if not re.fullmatch('[一-龥]{3,12}',word) or word in result or word.startswith(('确认','取消','准备')):
            raise ValueError('别名须为不重复的三至十二个汉字，不能以确认、准备或取消开头')
        result[word]=COMMANDS[key]
    return result

def fmt(n,unit=''):
    if n is None:return '未知'
    return ('百分之'+str(round(n*100))) if unit=='%' else str(round(n))+unit

def report(word,d):
    if not d.get('ship'):return '未登舰'
    def value(k,u='%'):return fmt(d.get(k),u)
    if word=='汇报燃料':return '氢燃料'+value('h2')+'，量子燃料'+value('qf')
    if word=='汇报飞行状态':return '速度每秒'+value('speed','米')+'，离地高度'+value('radar','米')
    if word=='汇报反制措施':return '诱饵'+value('decoy','枚')+'，噪声弹'+value('noise','枚')
    if word=='汇报起落架':return '起落架'+(cockpit.M.GEAR_CN.get(d.get('gear')) if d.get('gear') in (1,2,3,4) else '状态未知')
    if word=='汇报护盾':return '护盾'+value('shield')
    return '船体'+value('hp')+'，护盾'+value('shield')+'，氢燃料'+value('h2')

def desired(intent,d):
    """Never blindly toggle to implement an explicit set request."""
    if not intent.target:return ''
    k=intent.key
    if k=='master-mode':
        current=cockpit.M.MASTER_CN.get(d.get('mode'))
        if current=='隐身' and intent.target=='战斗':return '当前模式不能直接切换到战斗'
        if not d.get('spooled'):return '模式尚未就绪'
    elif k=='gear':
        if d.get('gear') in (2,4):return '起落架正在动作'
        current=cockpit.M.GEAR_CN.get(d.get('gear'))
    elif k=='doors_lock':current={1:'未锁',2:'已锁'}.get(d.get('lock'))
    elif k=='doors_open':current={1:'已开',2:'已关'}.get(d.get('door'))
    else:
        f={'lights':'lights','ifcs_coupled':'coupled','ifcs_cruise':'cruise'}[k]
        flag=d.get(f)
        if flag is None:return '状态未知'
        current=('已耦合' if flag else '已解耦') if f=='coupled' else ('已开' if flag else '已关')
    if current in (None,'—'):return '状态未知'
    return '已经是目标状态' if current==intent.target else ''

class Pilot:
    def __init__(self, hub):
        self.hub=hub
        self.deck=cockpit.Cockpit(hub)
        self.pending=None
        self.last={}
        self.context=None
    def sample(self,now):
        snap,scene,msg=self.deck.sample(now,'voice')
        if scene!=self.context:
            self.context=scene
            self.pending=None
            self.last.clear()
        if self.pending and now>self.pending[2]:self.pending=None
        return snap,scene,msg
    def run(self,intent,live,now=None,cancelled=lambda:False):
        now=time.monotonic() if now is None else now
        pending,self.pending=self.pending,None
        if intent.kind=='cancel':return '已取消'
        snap,scene,msg=self.sample(now)
        key=intent.key
        if intent.kind=='report':
            return report(key,mfd.encode(snap,0)) if scene else msg
        if not live:return '演练，未发送。'+cockpit.NAMES[key]
        if not scene:return msg
        if not snap['actions']:return '游戏未开放动作'
        action,value=cockpit.resolve(key,snap)
        if not action:return '无法操作，'+value
        if intent.target:
            note=desired(intent,mfd.encode(snap,0))
            if note:return note
        if action in DANGER:
            if intent.kind=='confirm':
                if not pending or pending[:2]!=(action,scene) or not .6<=now-pending[3]<=9:
                    return '没有匹配的应急确认'
            else:
                self.pending=(action,scene,now+9,now)
                return '请确认'+cockpit.NAMES[key]
        elif intent.kind=='confirm':return '已取消'
        if now-self.last.get(action,-100)<1.4:return '重复指令，已忽略'
        fresh,scene2,_=self.sample(now)
        if scene2!=scene or cockpit.resolve(key,fresh)!=(action,value):return '状态改变，已取消'
        if intent.target and desired(intent,mfd.encode(fresh,0)):return '状态改变，已取消'
        if cancelled():return '已取消'
        self.last[action]=now
        _,feedback,_=self.hub.send_action(action,None,fresh['generation'])
        return cockpit.NAMES[key]+'，'+feedback

ALERTS={'missile':'导弹来袭','hit':'船体受击','near':'接近警报','gear':'着陆前检查起落架',
        'hp':'船体受损','shield':'护盾过低','h2':'氢燃料不足','qf':'量子燃料不足',
        'decoy':'诱饵不足','noise':'噪声弹不足','qt':'量子航行结束','land':'已着陆'}
class Alerts:
    def __init__(self):
        self.reset()
    def reset(self):
        self.active=set()
        self.cool={}
        self.prev={}
        self.waiting={}
    def tick(self,d,enabled,now,deliver=True):
        if not d.get('ship'):
            self.reset()
            return None
        flags=d.get('systems') or []
        checks={key:len(flags)>i and flags[i] in (3,4,5,6)
                for key,i in [('missile',8),('hit',7),('near',9)]}
        checks['gear']=(d.get('gear')==1 and d.get('landed') is False and
            d.get('radar') is not None and 0<d['radar']<80 and
            d.get('vs') is not None and d['vs']<-.5 and d.get('speed') is not None and d['speed']<65)
        for key,low,clear in [('hp',.4,.5),('shield',.2,.3),('h2',.15,.2),('qf',.15,.2),
                              ('decoy',3,5),('noise',1,3)]:
            v=d.get(key)
            if v is None:continue
            if key=='shield' and (d.get('mode')==1 or any(x is False for x in (d.get('power') or [])[7:])):
                checks[key]=False
            else:checks[key]=v<clear if key in self.active else v<=low
        checks['qt']=self.prev.get('quantum')==4 and d.get('quantum') in (1,2,5)
        checks['land']=self.prev.get('landed') is False and d.get('landed') is True
        self.prev=d
        for key,on in checks.items():
            if on and key not in self.active and now>=self.cool.get(key,0):
                self.waiting[key]=now+4
            if on:self.active.add(key)
            else:self.active.discard(key)
        for key in list(self.waiting):
            if (key not in enabled or now>self.waiting[key] or
                (key not in ('land','qt','hit','missile','near') and not checks.get(key))):
                self.waiting.pop(key)
        if not deliver:return None
        for key in ALERTS:
            if key in self.waiting:
                self.waiting.pop(key)
                self.cool[key]=now+(10 if key in ('missile','hit','near') else 30)
                return ALERTS[key]
