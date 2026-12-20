"""Local flight events and incremental input to the private ship book."""
import ctypes
import re
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from connection_code import USER_DIR
from tactics import Recorder, OPTIONS

PREF = Path(USER_DIR) / 'game-log-path.txt'
TAGS = re.compile(rb'^<([0-9T:.\-]+Z)> \[Notice\] <(AccountLoginCharacterStatus_Character|Vehicle Destroyed|SHUDEvent_OnNotification|MissionEnded|EndMission|ObjectiveUpserted)> (.+)')
VEHICLE = re.compile(
    r"Vehicle '[^']+' \[(\d+)\] class '([A-Za-z0-9_]{1,120})' \(owner player \[(\d+)\], driver \[(\d+)\]\) "
    r"destroyed: reason \[(\w+)\] level \[\d+\] -> \[2\] flags \[\d+\] killer '[^']*' \[(\d+)\]")
NOTICE = re.compile(r'Added notification "([^"\r\n]{1,220})" \[\d+\] to queue\..*?MissionId: \[([\da-fA-F-]{1,40})\], ObjectiveId: \[([\da-fA-F-]{0,40})\]')
REWARD = re.compile(r'Added notification "(?:您已获得|你已获得)[：:]\s*(\d{1,6})\s*个?奖励(?:\s*["：:]|$)')
SHIPS = {'MISC_Razor_EX':'剃刀 EX', 'ANVL_Hornet_F7C':'大黄蜂 F7C',
         'CNOU_Mustang_Gamma':'野马 Gamma','CNOU_Mustang_Delta':'野马 Delta',
         'ANVL_Arrow':'箭矢','AEGS_Gladius':'短剑','ANVL_Lightning_F8C_Exec':'闪电 F8C 行政版'}
RESULT = {'COMPLETED':'合约完成','FAILED':'合约失败','ABANDONED':'合约放弃',
          'Complete':'合约完成','Abandon':'合约放弃','Fail':'合约失败'}
LABELS = {'missionLog':'合约和目标更新','combatLog':'飞船摧毁记录','rewardLog':'任务奖励通知','weaponCheck':'装船武器不符'}


def local_log(path):
    p = Path(path)
    if (not re.fullmatch('[A-Za-z]:', p.drive) or not p.is_absolute()
            or p.name.lower() != 'game.log' or p.parent.name.lower() != 'live'
            or ctypes.windll.kernel32.GetDriveTypeW(str(p.anchor)) != 3):
        raise ValueError('请在本机固定磁盘中选择 LIVE 下的 Game.log')
    if not p.is_file() or p.is_symlink():
        raise ValueError('找不到游戏日志')
    return p


def locate():
    if PREF.is_file():
        choice = PREF.read_text('utf-8').strip()
        if choice == 'off':
            return None
        if choice:
            return local_log(choice)
    found = []
    for drive in 'CDEFGHIJKLMNOPQRSTUVWXYZAB':
        root = drive + ':\\'
        if ctypes.windll.kernel32.GetDriveTypeW(root) != 3:
            continue
        for folder in ('Roberts Space Industries','Program Files/Roberts Space Industries'):
            p = Path(root) / folder / 'StarCitizen/LIVE/Game.log'
            if p.is_file() and not p.is_symlink():
                found.append(p)
    return max(found, key=lambda p:p.stat().st_mtime, default=None)


def safe_text(value):
    text = ' '.join(value.strip(' :：').split())
    if re.search(r'(?i)https?://|www\.|[<>@\\]|(?:\d+\.){3}\d+|\d{9,}|[\da-f]{8}-|(?:token|password|passphrase|sessionid)\b|%[0-9$]*l?[sdiu]',text):
        return ''
    return text[:112]


class Journal:
    def __init__(self,rec=None):
        self.rec=rec
        self.pilot = None
        self.pending = None
        self.tasks = {}
        self.events = deque(maxlen=24)
        self.battles = deque(maxlen=32)
        self.seen = deque(maxlen=2048)
        self.speech = deque(maxlen=12)
        self.total = self.mine = self.crashes = 0

    def feed(self, raw, live=False):
        raw=raw.rstrip(b'\r')
        if self.pending:
            header, start, was_live=self.pending
            self.pending=None
            if start.startswith(header+b'[Notice] <SHUDEvent_OnNotification> Added notification "') and raw.startswith(header+b'[') and b': " [' in raw:
                raw=start+b': " ['+raw.split(b': " [',1)[1]
                live=was_live
            elif raw.startswith(header+b': " ['):
                raw=start+b' '+raw[len(header):]
                live=was_live
        if len(raw)>8192:
            return
        m = TAGS.match(raw)
        if not m:
            return
        stamp, tag, body = (s.decode('utf8','replace') for s in m.groups())
        try:
            date = datetime.fromisoformat(stamp)
            clock = date.astimezone().strftime('%H:%M:%S')
        except (ValueError,OverflowError,OSError):
            return
        if tag=='SHUDEvent_OnNotification' and body.startswith(('Added notification "任务完成','Added notification "已接受合约')) and body.count('"')==1:
            self.pending=(b'<'+m[1]+b'> ', raw, live)
            return
        if tag == 'AccountLoginCharacterStatus_Character':
            player = re.search(r'\bgeid ([1-9]\d+) .*? - state STATE_CURRENT\b',body)
            if player:
                if self.pilot and self.pilot != player[1]:
                    self.__init__(self.rec)
                self.pilot = player[1]
            return

        def first(key):
            if key in self.seen:
                return False
            self.seen.append(key)
            return True

        def say(group, phrase):
            if live and -3 <= time.time()-date.timestamp() <= 12:
                self.speech.append((time.monotonic(),group,phrase))

        if tag == 'Vehicle Destroyed':
            hit = VEHICLE.match(body)
            if not hit or re.search(r'\d{9,}',hit[2]):
                return
            entity, model, owner, driver, cause, killer = hit.groups()
            if not first(('ship',entity if int(entity) else stamp+model)):
                return
            model = re.sub(r'_(?:PU_)?AI(?:_.*)?$','',model)
            ship = SHIPS.get(model,model.replace('_',' ')[:60])
            ours = self.pilot in (owner,driver)
            mine = cause=='Combat' and self.pilot==killer and not ours
            reason = {'Combat':'战斗','Collision':'碰撞','SelfDestruct':'自毁'}.get(cause,'其他')
            self.total += 1
            self.mine += int(mine)
            self.crashes += int(cause=='Collision')
            self.battles.appendleft([clock,ship,reason,'本人击毁' if mine else '己方载具' if ours else ''])
            say('combatLog', '己方载具已被摧毁' if ours else '确认击毁，'+ship if mine else
                '有飞船碰撞损毁' if cause=='Collision' else '记录到飞船摧毁')
            return

        def record(kind, text, group='missionLog'):
            self.events.appendleft([clock,kind,text])
            say(group, kind+'，'+text[:32])

        if tag == 'SHUDEvent_OnNotification':
            reward = REWARD.match(body)
            if reward:
                if first(('reward',stamp,reward[1])):
                    record('获得奖励',reward[1]+' 份','rewardLog')
                return
            notice = NOTICE.match(body)
            if not notice:
                return
            message, mid, oid = notice.groups()
            parts = re.match(r'(已接受合约|新的?任务|任务完成|合约完成|合约失败|合约放弃)[：:]\s*(.+)',message)
            if not parts:
                return
            kind = {'已接受合约':'接取合约','新任务':'新目标','新的任务':'新目标','任务完成':'目标完成'}.get(parts[1],parts[1])
            text = safe_text(parts[2])
            if not text or not first((mid,oid,kind,text)):
                return
        elif tag=='ObjectiveUpserted':
            update = re.search(r'mission_id ([\da-fA-F-]+) - objective_id ([\da-fA-F-]+) - state MISSION_OBJECTIVE_STATE_COMPLETED\b',body)
            if not update or update[1] not in self.tasks:
                return
            mid, oid = update.groups()
            task = self.tasks[mid]
            if task['oid'] != oid or not task['goal']:
                return
            kind, text = '目标完成',task['goal']
        else:
            result = (re.search(r'mission_id ([\da-fA-F-]+) - mission_state MISSION_STATE_([A-Z]+)',body) if tag=='MissionEnded'
                      else re.search(r'MissionId\[([\da-fA-F-]+)\].*?CompletionType\[(\w+)\]',body))
            if not result or result[2] not in RESULT:
                return
            mid, kind, text = result[1], RESULT[result[2]], ''
        if mid not in self.tasks:
            if len(self.tasks)>=64:
                del self.tasks[next(iter(self.tasks))]
            self.tasks[mid] = dict(title='',goal='',oid='',ended=False)
        task = self.tasks[mid]
        if task['ended']:
            return
        if kind=='接取合约':
            task['title']=text
        elif kind=='新目标':
            task.update(goal=text,oid=oid)
        elif kind=='目标完成':
            if not first(('done',mid,oid or text)):
                return
            if task['oid']==oid or task['goal']==text:
                task['goal']=''
        else:
            text = task['title'] or text or '已结束的合约'
            task['ended']=True
        record(kind,text)
        if self.rec:self.rec.mission(date,mid,kind,text,live)

    def public(self):
        return dict(state='已连接',events=list(self.events),battles=list(self.battles),
                    total=self.total,mine=self.mine,crashes=self.crashes,identified=bool(self.pilot),
                    active=[[t['title'],t['goal']] for t in self.tasks.values() if not t['ended'] and t['title']][-12:])


class LogReader:
    """One bounded reader per desktop hub. No file handles retained between polls."""
    def __init__(self,snapshot=None):
        from ship_book import ShipBook
        self.book = ShipBook()
        self.rec=Recorder()
        self.snapshot = snapshot
        self.path = None
        self.key = self.anchor = None
        self.view = dict(state='等待游戏日志')
        self.journal = Journal(self.rec)
        self.lock = threading.Lock()
        self.refresh = threading.Event()
        self.stop = threading.Event()
        self.selected = 0
        self.pos = 0

    def select(self, value):
        if value not in ('','off'):
            value = str(local_log(value))
        PREF.parent.mkdir(parents=True,exist_ok=True)
        PREF.write_text(value,encoding='utf8')
        self.refresh.set()

    def start(self):
        threading.Thread(target=self.run,name='game-log',daemon=True).start()

    def run(self):
        while not self.stop.wait(.45):
            try:
                if self.refresh.is_set() or time.monotonic() >= self.selected:
                    self.refresh.clear()
                    self.selected = time.monotonic()+12
                    self.path = locate()
                    if not self.path:
                        self.reset('已关闭' if PREF.is_file() and PREF.read_text('utf8')=='off' else '未找到日志')
                if self.path:
                    self.poll(self.path)
                if self.snapshot and (not self.path or self.pos>=getattr(self,'silent_until',0)):
                    snap=self.snapshot()
                    now=time.monotonic()
                    self.book.sample(snap,now)
                    self.rec.sample(snap,now,self.book.stream.spawn.decode() if self.book.stream.spawn else '')
                self.book.flush()
            except (OSError,ValueError,OverflowError):
                self.path = None
                self.reset('暂时无法读取')

    def reset(self, state):
        if self.key is not None or self.view.get('state')!=state:
            self.book.reset()
            self.rec.reset_log()
        self.key = None
        with self.lock:
            self.journal = Journal(self.rec)
            self.view = dict(state=state)

    def poll(self, path):
        if path.is_symlink():
            raise ValueError('日志路径已更改')
        from outfit import load_names
        load_names(path)
        st = path.stat()
        key = (path,st.st_ino,st.st_birthtime_ns)
        with path.open('rb') as f:
            header = f.read(128)
            if self.key!=key or st.st_size<self.pos or not header.startswith(self.anchor):
                self.reset('正在同步')
                self.key, self.anchor = key, header
                self.pos = 0
                self.silent_until = st.st_size
                self.tail = b''
            if len(self.anchor)<128:
                self.anchor=header
            if st.st_size==self.pos:
                if self.pos==0:
                    self.view=dict(state='等待游戏写入')
                return
            f.seek(self.pos)
            block = f.read(1024*1024)
        if not block:
            return
        rows = (self.tail+block).split(b'\n')
        offset = self.pos-len(self.tail)
        self.pos+=len(block)
        self.tail=rows.pop()
        if len(self.tail)>8192:
            self.tail=b'!'
        for row in rows:
            self.book.read(row,live=offset>=self.silent_until)
            self.rec.feed(row,offset>=self.silent_until)
            self.journal.feed(row, offset>=self.silent_until)
            offset+=len(row)+1
        self.view=self.journal.public()
        if self.pos<self.silent_until:
            self.view['state']='正在同步'

    def next_voice(self, enabled, now, since):
        warning=self.rec.next_voice(enabled,now,since) or self.book.next_voice(enabled,now,since)
        if warning:return warning
        with self.lock:
            pending=self.journal.speech
            while pending:
                stamp, group, text=pending.popleft()
                if stamp>=since and now-stamp<10 and group in enabled:
                    return text
        return ''
