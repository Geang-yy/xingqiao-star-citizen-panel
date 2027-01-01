"""Explicit opt-in; no I/O before create/join. Only wire.State crosses the network."""
from __future__ import annotations
import asyncio
import contextlib
from dataclasses import dataclass, replace
import json
import os
import ssl
import threading
import time
from urllib.parse import urlsplit

import squad_ws
from squad_wire import (CAPACITY, CODE, LOST, NICK, NO_HEADING, NO_Z, RESUME_BYTES, SIZE,
                        SPACE, SURFACE, State, members, DETAIL_SIZE, VITAL_SIZE, NO_BPM, ZONES, UNSEEN)

HOST = 'sc.aogeang.com.cn'
ERRORS = {
    'code': '小队码无效或已过期，请向队友确认。',
    'expired': '已自动退出，10 分钟没有收到游戏状态。',
    'gone': '小队已结束或重连超时，请重新加入。',
    'full': '小队已满，最多 8 人。',
    'limit': '操作太频繁，请稍后再试。',
    'busy': '小队服务已满，请稍后再试。',
    'name': '这个呼号已经有人使用，请换一个。',
    'bad': '小队协议不匹配，请使用相同版本的星桥。',
    'tls': '无法验证小队服务器证书，已停止连接。',
    'offline': '暂时连不上小队服务，请检查网络后重试。',
}


@dataclass(frozen=True, slots=True)
class Person:
    slot: int
    name: str
    online: bool
    state: State = State()
    received: float = 0


@dataclass(frozen=True, slots=True)
class View:
    phase: str = 'idle'
    message: str = ''
    code: str = ''
    slot: int = 0
    people: tuple[Person,...] = ()
    seconds: int = 600


def coordinates(host, now):
    """Read existing local, validated navigation samples only. Never start a capture."""
    if host is None:
        return {}
    for name, lifetime in [('nav_fix', 2.25), ('planet_fix', 1.6), ('space_fix', 1.65)]:
        try:
            stamp, buf, *_ = getattr(host, name)
            if not 0 <= now - stamp < lifetime or not isinstance(buf, bytes) or len(buf) > 128:
                continue
            row = json.loads(buf)
            if not isinstance(row, list) or any(type(v) is not int for v in row):
                continue
            if name == 'nav_fix' and len(row) in (6,7) and 7 <= row[0] < SURFACE and row[4] in (0,1,2):
                # Skip manually calibrated and stale positions. The heading may be uncalibrated.
                result = dict(area=row[0], xyz=(row[1], row[2], row[6] if len(row)==7 else NO_Z),
                              heading=row[3] if row[4]==0 else NO_HEADING)
            elif name == 'planet_fix' and len(row)==3 and 0 <= row[0] < 32:
                result = dict(area=SURFACE+row[0], xyz=(row[1],row[2],NO_Z))
            elif name == 'space_fix' and len(row)==5 and row[0] in (0,1,2) and row[1] in (0,1):
                result = dict(area=SPACE+row[0]*2+row[1], xyz=tuple(row[2:]))
            else:
                continue
            State(mode=1, **result).encode(0,0)
            return result
        except (AttributeError, TypeError, ValueError, OverflowError):
            continue
    return {}


def injury_codes(rec):
    # This is an already published, atomic snapshot. Never infer injury from HP.
    data = getattr(rec, 'public', None)
    if not data or not isinstance(data,dict) or data.get('error'):
        return UNSEEN
    parts = (data.get('injury') or {}).get('parts') or {}
    def code(part):
        row = parts.get(part) or {}
        if row.get('status') == 'treated':
            return 4
        if row.get('status') != 'injured':
            return 0
        level = str(row.get('severity') or '')
        if '重' in level or '严' in level:
            return 3
        if '中' in level:
            return 2
        if '轻' in level or '微' in level:
            return 1
        return 5
    return tuple(code(part) for part in ZONES)


def read_state(telemetry, host, location, now=None, snap=None):
    """Whitelist a handful of scalars. Never serialise a frame, log, name or local token."""
    from mfd import field, fraction, f
    now = time.monotonic() if now is None else now
    if snap is None:
        snap = telemetry.snapshot()
    frame = snap.get('latest')
    if (snap.get('status') != 'CONNECTED' or not snap.get('fresh') or frame is None
        or now - snap.get('last_progress',0) > 2.5 or frame.game.state != 3):
        return State()
    actor = field(frame,'actor')
    vitals = field(actor,'vitals')
    role = field(actor,'state')
    movement = getattr(role,'locomotion',0)
    aboard = field(field(frame,'vehicle'),'state') is not None
    if actor is None and not aboard:
        return State()
    mode = 4 if aboard else movement if movement in (1,2,3) else 5
    def gauge(k):
        g = fraction(vitals,k)
        return LOST if g is None else round(g*100)
    event = 0
    rec = getattr(getattr(telemetry,'log_reader',None),'rec',None)
    episode = getattr(rec,'last_episode',None)
    if episode and 0 <= now - episode[1] < 6:
        event = {6:1, 2:2, 5:3}.get(episode[0],0)
    pulse = f(vitals,'heart_rate')
    # ActorVitals.intoxication_level is an SDK enum-like integer, not a %.
    # Its protobuf default is sober only inside a real, current vitals message.
    stage = (f(vitals,'intoxication_level') if vitals is not None
             and vitals.ListFields() else None)
    return State(mode, event, gauge('health'), gauge('oxygen'),
                 injuries=UNSEEN if event in (2,3) else injury_codes(rec),
                 bpm=round(pulse) if pulse is not None and 0.5 <= pulse <= 500 else NO_BPM,
                 food=gauge('hunger'), water=gauge('thirst'),
                 drug=stage if type(stage) is int and 0 <= stage <= 3 else LOST,
                 **(coordinates(host,now) if location else {}))


def outbound_proxy():
    # Respect a configured local HTTP proxy for this one remote connection.
    # Do not change the loopback telemetry or MFD proxy settings.
    value = os.environ.get('XQ_SQUAD_PROXY') or os.environ.get('HTTPS_PROXY','')
    try:
        u = urlsplit(value)
        if u.hostname in ('127.0.0.1','localhost','::1') and u.scheme == 'http' and u.port:
            return value
    except ValueError:
        pass
    return None


async def internet():
    return await squad_ws.connect(HOST, proxy=outbound_proxy())


class Client:
    def __init__(self, sample, connector=internet):
        self._sample = sample
        self._connector = connector
        self._view = View()
        self._thread = None
        self._epoch = 0
        self._mutex = threading.RLock()
        self._location = threading.Event()
        self._hud = (True, False)
        self._stop = threading.Event()
        self._stop.set()

    @property
    def view(self):
        with self._mutex:
            value = self._view
        now = time.monotonic()
        if value.phase == 'online':
            people = tuple(replace(p,state=State(),online=False)
                           if p.state.mode and now-p.received >= 5 else p
                           for p in value.people)
            return replace(value,people=people)
        return value

    def map_marks(self):
        view = self.view
        if view.phase != 'online':
            return []
        return [[p.slot,p.name,p.state.area,*p.state.xyz,p.state.event,p.state.hp]
                for p in view.people if p.slot!=view.slot and p.online and p.state.mode and p.state.area]

    def page(self, host, snap, now):
        # The paired display gets member vitals only while viewing the squad.
        # A room code never travels in the telemetry feed.
        with self._mutex:
            view = self.view
            epoch, options = self._epoch, self._hud
            sharing = self._location.is_set()
        mine = read_state(host.hub, host, True, now, snap)
        rows = []
        for p in view.people:
            state = mine if p.slot == view.slot else p.state
            rows.append(self._row(p.slot,p.name,p.online,state))
        if not any(p['slot']==view.slot for p in rows):
            rows.insert(0,self._row(view.slot,'我',True,mine))
        return dict(phase=view.phase,me=view.slot,members=rows,epoch=epoch,
                    message=view.message if view.phase=='error' else '',
                    hud=options[0],right=options[1],sharing=sharing)

    @property
    def sharing(self):
        return self._location.is_set()

    def panel(self, packet):
        """One explicit command, scoped to the room the user is looking at."""
        fields = {'create':{'name'}, 'join':{'name','code'}, 'info':set(),
                  'leave':set(), 'share':{'enabled'}, 'hud':{'enabled','right'}}
        if not isinstance(packet, dict):
            raise ValueError('小队操作无效')
        op = packet.get('op')
        if (not isinstance(op, str) or op not in fields or
                set(packet) != fields[op] | {'op','epoch'} or type(packet['epoch']) is not int):
            raise ValueError('小队操作无效')
        for key in fields[op]:
            if type(packet[key]) is not (bool if key in ('enabled','right') else str):
                raise ValueError('小队操作无效')
        with self._mutex:
            if self._epoch != packet['epoch']:
                return {'ok':False,'message':'小队已变化，请刷新后重试'}
            phase = self._view.phase
            if op in ('join','create'):
                if phase not in ('idle','error') or not self.start(packet['name'],packet.get('code'),False):
                    return {'ok':False,'message':'已有小队连接'}
            elif op == 'hud':
                self.set_hud(packet['enabled'],packet['right'])
            elif op == 'leave' and phase in ('online','retry','connecting'):
                self.leave()
            elif op == 'share' and phase in ('online','retry'):
                self.share_location(packet['enabled'])
            elif op == 'info' and phase == 'online':
                return {'ok':True,'code':self._view.code}
            else:
                return {'ok':False,'message':'当前小队已断开'}
            return {'ok':True}

    @staticmethod
    def _row(slot, name, online, s):
        from squad_hud import place
        return dict(slot=slot,name=name,online=online,mode=s.mode,event=s.event,
                    hp=None if s.hp==LOST else s.hp,oxygen=None if s.oxygen==LOST else s.oxygen,
                    bpm=None if s.bpm==NO_BPM else s.bpm,
                    food=None if s.food==LOST else s.food, water=None if s.water==LOST else s.water,
                    drug=None if s.drug==LOST else s.drug,
                    injuries=s.injuries,area=s.area,place=place(s.area),
                    xyz=s.xyz if s.area else None,heading=None if s.heading==NO_HEADING else s.heading)

    @property
    def hud(self):
        with self._mutex:
            return self._hud

    def set_hud(self, enabled, right):
        with self._mutex:
            self._hud = bool(enabled), bool(right)

    def share_location(self, enabled):
        if enabled:
            self._location.set()
        else:
            self._location.clear()

    def start(self, name='', code=None, location=False):
        name = name.strip()
        if not NICK.fullmatch(name):
            raise ValueError('呼号限 10 个字，可用中文、字母、数字、短横线和下划线。')
        if code is not None and not CODE.fullmatch(code):
            raise ValueError('请输入完整的六位数字小队码。')
        hello = (b'C' if code is None else b'J'+code.encode('ascii')) + name.encode()
        with self._mutex:
            if not self._stop.is_set():
                return False
            self._epoch += 1
            self._stop = threading.Event()
            self._view = View('connecting','正在创建小队…' if code is None else '正在加入小队…')
            self.share_location(location)
            self._thread = threading.Thread(target=self._work,args=(self._epoch,self._stop,hello),
                                            name='squad',daemon=True)
            self._thread.start()
            return True

    def leave(self):
        with self._mutex:
            self._stop.set()
            self._epoch += 1
            self._view = View()
            self._location.clear()

    def close(self):
        self.leave()
        if self._thread:
            self._thread.join(timeout=.55)

    def _show(self, epoch, view):
        with self._mutex:
            if epoch == self._epoch and not self._stop.is_set():
                self._view = view

    def _work(self, epoch, stop, hello):
        result = 'offline'
        try:
            result = asyncio.run(self._run(epoch, stop, hello)) or result
        except Exception:
            # Never include the invite, the ticket or transport diagnostics in a log.
            result = 'offline'
        finally:
            with self._mutex:
                if epoch == self._epoch:
                    stop.set()
                    self._location.clear()
                    self._view = View('error', ERRORS.get(result, ERRORS['offline']))

    async def _run(self, epoch, stop, hello):
        ticket = b''
        retry, deadline = 0, 0.
        while not stop.is_set():
            conn = None
            try:
                async with asyncio.timeout(8):
                    conn = await self._connector()
                    if stop.is_set():
                        return
                    await conn.send(b'R'+ticket if ticket else hello)
                    data = await conn.receive()
                if data[:1]==b'E':
                    return data[1:].decode('ascii')
                if (len(data)!=8+RESUME_BYTES or data[0]!=65 or not data[1:7].isdigit()
                    or not 1 <= data[7] <= CAPACITY):
                    return 'bad'
                ticket = data[8:]
                retry = deadline = 0
                current = View('online','',data[1:7].decode('ascii'),data[7])
                self._show(epoch,current)
                return await self._live(conn,epoch,stop,current)
            except squad_ws.Busy:
                return 'limit'
            except ssl.SSLCertVerificationError:
                return 'tls'
            except (OSError, EOFError, ValueError, asyncio.LimitOverrunError):
                if not ticket:
                    return 'offline'
                if not deadline:
                    deadline = time.monotonic()+32
                if time.monotonic() >= deadline:
                    return 'gone'
                self._show(epoch,View('retry','连接中断，正在重连…'))
                retry += 1
            finally:
                if conn:
                    with contextlib.suppress(OSError):
                        await conn.close()
            for _ in range(min(40, 5*(2**min(retry,3)))):
                if stop.is_set():
                    return
                await asyncio.sleep(.1)

    async def _live(self, conn, epoch, stop, current):
        people = {}
        details = getattr(conn, 'parts', False)
        vitals = details and getattr(conn, 'vitals', False)
        last_input = time.monotonic()
        next_tick = seq = 0
        last_state, sent_at, pending = None, 0., None
        try:
            while not stop.is_set():
                now = time.monotonic()
                if now-last_input >= 8:
                    raise ConnectionError('heartbeat')
                if now >= next_tick:
                    next_tick = now+.2
                    try:
                        state = self._sample(self._location.is_set())
                        if not self._location.is_set() and state.area:
                            state = replace(state,area=0,xyz=(0,0,NO_Z),heading=NO_HEADING)
                        packet = state.encode(0, seq, details, vitals)
                    except (ValueError, AttributeError, TypeError, ArithmeticError):
                        state = State()
                        packet = state.encode(0, seq, details, vitals)
                    if not stop.is_set() and (state != last_state or now-sent_at >= 2):
                        await conn.send(b'H' if not state.mode and state==last_state else packet)
                        seq = (seq+1) % 65536
                        last_state,sent_at = state,now
                    if current.slot in people:
                        people[current.slot] = replace(people[current.slot],state=state,received=now)
                        self._show(epoch,replace(current,people=tuple(people.values())))
                if pending is None:
                    pending = asyncio.create_task(conn.receive())
                ready,_ = await asyncio.wait((pending,), timeout=max(0.,next_tick-time.monotonic()))
                if not ready:
                    continue
                data, pending = pending.result(), None
                last_input = time.monotonic()
                cmd, row = data[:1], data[1:]
                if cmd==b'N':
                    roster = members(row)
                    if current.slot not in roster:
                        return 'bad'
                    people = {i:Person(i,n,on) for i,(n,on) in sorted(roster.items())}
                    if last_state is not None:
                        people[current.slot] = replace(people[current.slot],state=last_state,received=last_input)
                elif cmd==b'S' or (cmd==b'T' and details) or (cmd==b'U' and vitals):
                    stride = VITAL_SIZE if cmd==b'U' else DETAIL_SIZE if cmd==b'T' else SIZE
                    if not row or len(row)%stride or len(row)>stride*(CAPACITY-1):
                        return 'bad'
                    for p in range(0,len(row),stride):
                        slot,_,state = State.decode(row[p:p+stride],stride>=DETAIL_SIZE,stride==VITAL_SIZE)
                        if slot not in people or slot==current.slot:
                            return 'bad'
                        people[slot] = replace(people[slot],state=state,received=last_input)
                elif cmd==b'P' and len(row)==2:
                    current = replace(current, seconds=int.from_bytes(row,'big'))
                elif cmd==b'E':
                    return row.decode('ascii')
                else:
                    return 'bad'
                self._show(epoch,replace(current,people=tuple(people.values())))
            await conn.send(b'L')
            with contextlib.suppress(OSError, EOFError):
                async with asyncio.timeout(.18):
                    if pending:
                        await pending
                        pending = None
        finally:
            if pending is not None:
                pending.cancel()
                await asyncio.gather(pending,return_exceptions=True)
