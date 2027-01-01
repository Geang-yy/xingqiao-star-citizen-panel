"""Optional, exclusive, manually operated vJoy throttle for the touch deck.

No key emulation, game hooks, speed control loop or remote driver.
One configured axis and three explicitly mapped missile-count buttons.
The driver is never installed, found through PATH or loaded by a LAN client.
"""
import ctypes as C
import flight_driver
from flight_salvo import BINDINGS, Salvo, local_bindings
import math
import re
import secrets
import threading
import time

from sc.game.telemetry.v1 import types_pb2 as T

USAGES = {'X': 0x30, 'Y': 0x31, 'Z': 0x32, 'RX': 0x33, 'RY': 0x34,
          'RZ': 0x35, 'SL0': 0x36, 'SL1': 0x37}
# A full longitudinal axis is signed. Both half-range modes also idle at
# centre, but send only the requested half of the physical range.
DIRECTIONS = ('full+', 'full-', 'center+', 'center-')
TIMEOUT = 1.55
MIN_INTERVAL = .020
FREE, OWN = 1, 0
PILOT_MODES = frozenset({
    T.ACTOR_OPERATOR_MODE_FLIGHT, T.ACTOR_OPERATOR_MODE_COMBAT, T.ACTOR_OPERATOR_MODE_MISSILE,
    T.ACTOR_OPERATOR_MODE_SCANNING, T.ACTOR_OPERATOR_MODE_MINING, T.ACTOR_OPERATOR_MODE_QUANTUM_NAVIGATION,
    T.ACTOR_OPERATOR_MODE_REFUEL, T.ACTOR_OPERATOR_MODE_SALVAGE,
})


class AxisError(Exception):
    """Only the short, fixed messages here may reach the instrument."""


def installed_library():
    """Only use the inspected, pinned signature pair in Program Files."""
    return flight_driver.detect().path


def raw_position(low, high, direction, percent):
    if (type(percent) is not int or direction not in DIRECTIONS or
            not -100 <= percent <= 100 or (percent < 0 and not direction.startswith('full'))):
        raise AxisError('油门位置无效')
    if not 0 <= low < high <= 0x7fffffff:
        raise AxisError('油门轴范围异常')
    # Use the same raw neutral for take, zero, release and every failure path.
    idle = (low + high + 1) // 2
    value = percent if direction.endswith('+') else -percent
    end = high if value >= 0 else low
    magnitude = abs(value)
    return (idle * (100 - magnitude) + end * magnitude + 50) // 100


class VJoy:
    """Use the cdecl vJoy SDK. Never reset other axes or buttons."""

    def __init__(self, device, name, direction):
        path = installed_library()
        if not path:
            raise AxisError('未检测到匹配的 vJoy，请在控制中心重新检测')
        self.device, self.axis, self.direction = device, USAGES[name], direction
        self.owned = self.synced = False
        self.dll = C.CDLL(str(path), winmode=0x900)  # DLL directory and System32 only
        u, i, ptr = C.c_uint32, C.c_int32, C.POINTER(C.c_int32)
        for method, args in (
            ('vJoyEnabled', []), ('DriverMatch', [C.c_void_p, C.c_void_p]),
            ('GetVJDStatus', [u]), ('AcquireVJD', [u]),
            ('RelinquishVJD', [u]), ('GetVJDAxisExist', [u, u]),
            ('GetVJDAxisMin', [u, u, ptr]), ('GetVJDAxisMax', [u, u, ptr]),
            ('SetAxis', [i, u, u]),
        ):
            fn = getattr(self.dll, method)
            fn.restype = None if method == 'RelinquishVJD' else i
            fn.argtypes = args
        self.inspect()

    def inspect(self):
        if not self.dll.vJoyEnabled():
            raise AxisError('vJoy 驱动未启用')
        dll_version, sys_version = C.c_ushort(), C.c_ushort()
        if not self.dll.DriverMatch(C.byref(dll_version), C.byref(sys_version)):
            raise AxisError('驱动与接口版本不一致，请在控制中心重新检测')
        status = self.dll.GetVJDStatus(self.device)
        if status != FREE:
            raise AxisError('vJoy 设备已被占用' if status in (OWN, 2) else '找不到该 vJoy 设备')
        if self.dll.GetVJDAxisExist(self.device, self.axis) != 1:
            raise AxisError('此设备没有启用所选轴')
        lo, hi = C.c_int32(), C.c_int32()
        if not (self.dll.GetVJDAxisMin(self.device, self.axis, C.byref(lo)) and
                self.dll.GetVJDAxisMax(self.device, self.axis, C.byref(hi))):
            raise AxisError('无法读取油门轴范围')
        raw_position(lo.value, hi.value, self.direction, 0)
        self.low, self.high = lo.value, hi.value

    def claim(self):
        self.inspect()
        self.synced = False
        if not self.dll.AcquireVJD(self.device):
            raise AxisError('无法独占该 vJoy 设备')
        self.owned = True

    def write(self, percent):
        raw = raw_position(self.low, self.high, self.direction, percent)
        if not self.owned or self.dll.GetVJDStatus(self.device) != OWN:
            raise AxisError('油门轴已断开')
        if not self.dll.SetAxis(raw, self.device, self.axis):
            raise AxisError('油门轴写入失败')
        self.synced = True

    def supports_salvo(self):
        if self.device != 1 or self.axis != USAGES['Z']:
            return False
        if any(self.dll.GetVJDAxisExist(1, code) == 1 for code in USAGES.values() if code != self.axis):
            return False
        count = self.dll.GetVJDButtonNumber
        count.argtypes, count.restype = [C.c_uint32], C.c_int32
        return count(1) >= 32

    @staticmethod
    def neutral():
        """Before a standalone tap, require a single unambiguous idle vJoy."""
        wm = C.WinDLL('winmm', winmode=0x800)
        seen = False
        for slot in range(min(wm.joyGetNumDevs(), 16)):
            caps = (C.c_ubyte * 728)()  # JOYCAPSW
            if wm.joyGetDevCapsW(slot, C.byref(caps), C.sizeof(caps)):
                continue
            if bytes(caps[:4]) != b'\x34\x12\xad\xbe':
                continue
            if seen or C.c_uint32.from_buffer(caps, 136).value != 1:
                return False
            info = (C.c_uint32 * 13)(52, 0xff)  # JOYINFOEX, JOY_RETURNALL
            if wm.joyGetPosEx(slot, C.byref(info)) or info[4] not in (32767, 32768) or info[8]:
                return False
            seen = True
        return seen

    def button(self, number, down):
        if (not self.owned or not self.synced or self.device != 1 or
                self.axis != USAGES['Z'] or self.dll.GetVJDStatus(1) != OWN or
                not any(n == number for n, _ in BINDINGS.values())):
            raise AxisError('虚拟按键不可用')
        press = self.dll.SetBtn
        press.argtypes, press.restype = [C.c_int32, C.c_uint32, C.c_ubyte], C.c_int32
        if not press(bool(down), self.device, number):
            raise AxisError('虚拟按键未确认')

    def release(self):
        if self.owned:
            try:
                self.dll.RelinquishVJD(self.device)
            finally:
                self.owned = self.synced = False


# These select another display at the *same* pilot station. The other fields
# of Cockpit.sample's context (permission, session, ship, seat) must all match.
_FLIGHT_MODES = frozenset((T.ACTOR_OPERATOR_MODE_FLIGHT, T.ACTOR_OPERATOR_MODE_COMBAT,
                           T.ACTOR_OPERATOR_MODE_MISSILE, T.ACTOR_OPERATOR_MODE_SCANNING,
                           T.ACTOR_OPERATOR_MODE_QUANTUM_NAVIGATION))
_MASTERS = frozenset((T.VEHICLE_MASTER_MODE_NAVIGATION, T.VEHICLE_MASTER_MODE_SCM))


def same_pilot_station(before, after):
    return bool(before and after and len(before) == len(after) == 9 and
                before[:-2] == after[:-2] and before[-3] == T.ACTOR_CREW_ROLE_PILOT and
                before[-2] in _FLIGHT_MODES and after[-2] in _FLIGHT_MODES and
                before[-1] in _MASTERS and after[-1] in _MASTERS)


def eligible(snap, scene):
    if not scene or not snap['actions']:
        return False
    f = snap['latest']
    actor = f.actor.state
    return (f.HasField('vehicle') and f.vehicle.HasField('state') and
            actor.locomotion == T.ACTOR_LOCOMOTION_STATE_SEATED and
            actor.crew_role == T.ACTOR_CREW_ROLE_PILOT and actor.operator_mode in PILOT_MODES)


def game_keys():
    """Resolve the single game window once per lease, without game process handles."""
    from ctypes import wintypes as W
    from game_window import windows
    try:
        found = windows()
        if len(found) != 1:
            return None
        hwnd, pid = next(iter(found))
        user = C.WinDLL('user32')
        user.GetForegroundWindow.restype = W.HWND
        user.GetAsyncKeyState.restype = C.c_short
        handle, owner = W.HWND(hwnd), W.DWORD()
    except (AttributeError, OSError):
        return None

    def held():
        if user.GetForegroundWindow() != hwnd or user.IsIconic(handle):
            return None
        if not user.GetWindowThreadProcessId(handle, C.byref(owner)) or owner.value != pid:
            return None
        # Only these two game controls and their modifier exclusions. Do not
        # install a keyboard hook, store keys or inspect other applications.
        pressed = user.GetAsyncKeyState
        if (pressed(0x12) | pressed(0x11) | pressed(0x5b) | pressed(0x5c)) & 0x8000:
            return None
        return bool((pressed(0x57) | pressed(0x53)) & 0x8000)
    return held


class KeyReturn:
    """One physical axis change per W/S handoff, independent of screen polling."""
    def __init__(self, sample):
        self.sample = sample
        self.reset()

    def reset(self):
        self.phase = 'wait'
        self.due = self.last = 0.

    def step(self, now, allowed, value):
        # Never infer a key-up from a focus change, an old key held on entry,
        # a stalled thread or the game menu. Zero must never produce thrust.
        down = self.sample() if allowed and value else None
        if down is None or (self.last and now - self.last > .30):
            cut = self.phase == 'return'
            self.reset()
            return 'cut' if cut else None
        self.last = now
        if self.phase == 'wait':
            if not down:
                self.phase = 'ready'
        elif down:
            self.phase = 'held' if self.phase != 'return' else 'return'
            self.due = 0.
        elif self.phase == 'held':
            # Debounce handover between W and S. No output while either is held.
            self.phase, self.due = 'settle', now + .045
        elif self.phase == 'settle' and now >= self.due:
            # Identical HID reports do not reselect the axis. Move a single
            # point toward neutral without overshooting or reversing thrust.
            self.phase, self.due = 'return', now + .070
            return value - (1 if value > 0 else -1)
        elif self.phase == 'return':
            if not self.due:
                self.due = now + .045
            elif now >= self.due:
                self.phase = 'ready'
                return value
        return None


class ReverseMotion:
    """Estimate direction for the dial only. Never request an axis write."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.last = self.stop_heading = None
        self.backing = False
        self.braking = []

    def _crossed(self, t, speed, command):
        """Test for an unobserved zero between two speed samples.

        A ship can change by several m/s between successive frames. Near a
        straight-line reversal, giving the two sides opposite signs should
        produce three compatible slopes. Reject isolated bounces, flat spots
        at cruising speed and changes of lever direction during the test.
        """
        q = self.braking
        if not command or (command < 0) == self.backing or speed > 70:
            q.clear()
            return False
        if q and t - q[-1][0] > .16:
            q.clear()
        if q and speed == q[-1][1] and t - q[-1][0] < .10:
            return False
        q.append((t, speed))
        if len(q) < 4:
            return False
        del q[:-4]
        (t0, a), (t1, m), (t2, b), (t3, c) = q
        if not (.5 <= m <= 8 and a > m and b >= m and c > b and c - m >= .8):
            return False
        dt0, dt1, dt2 = t1 - t0, t2 - t1, t3 - t2
        if min(dt0, dt1, dt2) < .005:
            return False
        for trough in (m, -m):
            slopes = ((a - trough) / dt0, (b + trough) / dt1, (c - b) / dt2)
            if min(slopes) >= .42 * max(slopes) and max(slopes) <= 250.:
                q.clear()
                return True
        return False

    def sample(self, t, speed, vertical, heading, command):
        if not all(math.isfinite(x) for x in (t, speed, vertical, heading)) or speed < 0:
            self.reset()
            return
        if self.last is not None:
            elapsed = t - self.last
            if elapsed <= 0:
                return
            if elapsed > .30:
                self.reset()
        if speed < .5:
            # Same threshold as the rounded zero on the display. Support
            # starting in reverse from rest, including a stationary first frame.
            self.reset()
            self.stop_heading = heading
        elif (max(1., speed * .65) < abs(vertical) <= speed + .25 or
              self.stop_heading is not None and abs((heading - self.stop_heading + 180) % 360 - 180) > 45):
            self.reset()
        elif self.stop_heading is not None and not self.backing:
            # The first moving sample after a measured stop fixes the sign.
            self.backing = command < 0
            if not self.backing:
                self.stop_heading = None
        elif self._crossed(t, speed, command):
            self.backing = command < 0
            self.stop_heading = heading if self.backing else None
        self.last = t


class Throttle:
    """One lease for this whole display. All calls serialized by Cockpit.lock."""

    def __init__(self, cockpit, factory=VJoy):
        self.cockpit = cockpit
        self.factory = factory
        self.tools = None
        self.revision = 0
        self.detected = flight_driver.detect() if factory is VJoy else None
        self.present = factory is not VJoy or self.detected.path is not None
        self.config = None
        self.device = None
        self.owner = self.context = self.permission = None
        self.value = 0
        self.lease = ''
        self.occupancy = ''
        self.error = ''
        self.closed = False
        self.watch = None
        self.keys = None
        self.in_game = False
        self.motion = ReverseMotion()
        self.salvo = Salvo(self, local_bindings if factory is VJoy else frozenset)

    def state(self, ident, grant, snap, scene):
        local = ident[0] == 'desktop'
        allowed = bool(self.config and (local or self.config['remote']))
        occupied = bool(self.owner and self.owner != ident)
        pilot = eligible(snap, scene)
        result = dict(configured=allowed, occupied=occupied, mine=self.owner == ident,
                      available=bool(allowed and grant and pilot and not occupied),
                      pilot=pilot, error=self.error)
        if grant:
            if self.tools:
                if self.tools.revision != self.revision:
                    self.revision = self.tools.revision
                    if self.factory is VJoy and self.tools.detected is not None:
                        self.detected = self.tools.detected
                        self.present = self.detected.path is not None
                result.update(guide=local, installing=self.tools.busy)
                if self.tools.hint and self.present and not self.config:
                    result['hint'] = self.tools.hint
            if self.detected:
                result['driver'] = self.detected.status
            result.update(present=self.present, restricted=bool(self.config and not allowed))
            if allowed:
                result['options'] = self.config
            if local:
                result['occupancy'] = self.occupancy
        if allowed and grant:
            result.update(configId=self.config['id'], value=self.value if self.owner else None)
            override = bool(self.keys and self.keys.phase in ('held', 'settle', 'return'))
            # An acknowledged command, never an estimate of longitudinal speed.
            if self.owner and self.value < 0 and not override:
                result['reverse'] = self.value
            if self.owner and self.motion.backing and not override:
                result['reverseMotion'] = True
            if self.owner == ident and self.keys:
                result.update(keyReturn=True, keyOverride=override)
        return result

    def release(self, reason=''):
        self.salvo.cancel()
        self.motion.reset()
        self.keys = None
        self.in_game = False
        target = self.device
        was_owner = self.owner
        self.owner = self.context = self.permission = None
        self.lease = ''
        self.occupancy = ''
        self.value = 0
        if not was_owner:
            return
        self.error = reason
        try:
            target.write(0)
        except Exception:
            self.error = '归零未确认，请检查游戏油门'
            self.device = self.config = None
        finally:
            try:
                target.release()
            except Exception:
                self.error = ('归零与释放均未确认，请检查游戏油门' if '未确认' in self.error
                              else '油门轴释放失败，请检查设备')
                self.device = self.config = None

    def close(self):
        with self.cockpit.lock:
            self.closed = True
            self.release()
            self.config = self.device = None
            if self.watch:
                self.watch.set()

    def check(self, now):
        if not self.owner:
            return
        try:
            if self.closed or self.owner not in self.cockpit.views or now >= self.deadline:
                return self.release('油门连接超时，已断开')
            principal, grant = self.permission()
            if not grant or (principal, grant) != (self.owner[0], self.context[0]):
                return self.release('授权已撤销')
            snap, scene, _ = self.cockpit.sample(now, grant)
            if not scene:
                return self.release('驾驶遥测已中断，油门已断开')
            if not eligible(snap, scene) or (scene != self.context and not same_pilot_station(self.context, scene)):
                return self.release('驾驶状态已改变，油门已断开')
            game = snap['latest'].game
            self.in_game = game.state == 3 and not game.menu_open
        except Exception:
            return self.release('无法验证驾驶状态，油门已断开')
        self._observe_motion(snap, now)

    def _observe_motion(self, snap, now):
        # Read the existing telemetry snapshot, once per frame. An absent
        # instrument must not be mistaken for zero or affect controller state.
        try:
            vehicle = snap['latest'].vehicle.state
            game = snap['latest'].game
            flight = vehicle.flight
            if (game.state != 3 or game.menu_open or not flight.HasField('instruments') or
                    flight.state.is_landed or flight.settings.ifcs_cruise_mode.active or
                    not vehicle.power.engines or now - snap.get('last_progress', snap['last_frame']) > .30 or
                    (self.keys and self.keys.phase in ('held', 'settle', 'return'))):
                self.motion.reset()
            else:
                inst = flight.instruments
                self.motion.sample(snap['last_frame'], inst.speed, inst.vertical_speed_indicator,
                                   inst.heading, self.value)
        except (AttributeError, KeyError, TypeError, ValueError):
            self.motion.reset()

    def dial_backing(self, snap, now):
        # Pair the dial direction with the fast MFD frame. The panel's
        # slower authorisation heartbeat can lag a reversal by 450 ms.
        # Never wait for a command, renew a lease or write a device here.
        if not self.owner or not snap.get('fresh'):
            return False
        if not self.cockpit.lock.acquire(blocking=False):
            return None
        try:
            if (not self.owner or now >= self.deadline or not eligible(snap, self.context) or
                    self.context[1] != snap['generation'] or
                    self.context[3] != snap['latest'].vehicle.state.class_name):
                return False
            self._observe_motion(snap, now)
            return self.motion.backing
        finally:
            self.cockpit.lock.release()

    def _keys(self, now):
        keys = self.keys
        if not keys or not self.value:
            return
        try:
            update = keys.step(now, self.in_game, self.value)
            if update is None:
                return
            # Revalidate authorization, pilot seat and focus immediately
            # before BOTH writes. A slider change or cut cancels the pair.
            self.check(time.monotonic())
            if not self.owner or keys is not self.keys:
                return
            if update == 'cut' or not self.in_game or keys.sample() is not False:
                if self.value != update and update != 'cut':
                    keys.reset()
                    return
                return self.release('油门交接中断，已归零')
            self.device.write(update)
        except Exception:
            self.release('油门交接失败，请检查油门轴')

    def _watch(self, stop):
        # Sample both directions of a possible zero crossing at the same
        # cadence, including whilst braking out of reverse under forward power.
        next_check = 0.
        while not stop.wait(.016 if self.value < 0 or self.motion.backing or (self.keys and self.value) else .08):
            with self.cockpit.lock:
                now = time.monotonic()
                if now >= next_check:
                    self.check(now)
                    next_check = now + (.015 if self.value < 0 or self.motion.backing else .075)
                if not self.owner or self.closed:
                    self.watch = None
                    break
                self._keys(now)

    def heartbeat(self, ident, token, now):
        if self.owner == ident and self.lease == token:
            self.deadline = now + TIMEOUT

    def choices(self):
        """Called under the cockpit lock for an explicit setup request only."""
        if self.closed or self.owner:
            return {'feedback': '请先释放正在使用的油门'}
        if self.tools and (self.tools.busy or self.tools.restart):
            return {'feedback': '请先完成电脑上的驱动设置'}
        try:
            if self.factory is VJoy:
                self.detected = flight_driver.detect()
                self.present = self.detected.path is not None
                devices, feedback = flight_driver.device_axes(self.detected)
            else:
                devices, feedback = self.factory.devices, ''
            return dict(ok=bool(devices), devices=devices, feedback=feedback)
        except (AttributeError, OSError, RuntimeError, ValueError):
            return {'feedback': '暂时读不到设备，请关闭设置后重试'}

    def setup(self, op, headers, local, authorized):
        """One configuration for the control centre and all authorised displays."""
        if self.closed or not authorized():
            return {'feedback': '油门未授权'}
        if self.salvo.pulse:
            return {'feedback': '请等齐射按键松开'}
        current = self.config or {}
        if not local and current and not current['remote']:
            return {'feedback': '当前油门仅供本机使用'}
        if op == 'choices':
            result = self.choices()
            if not authorized():
                return {'feedback': '操作权限已变更，请重新打开轴设置'}
            return result
        if headers.get('X-Config-ID', '') != current.get('id', ''):
            return {'feedback': '油门设置已改变，请重新打开轴设置'}
        if op == 'disable':
            # An authorised tablet can disconnect an idle axis, never evict
            # an active pilot. Only a matching desktop confirmation may do so.
            if not current or (self.owner and (not local or
                    headers.get('X-Stop-Owner') != self.occupancy)):
                return {'feedback': '接管状态已改变，请重新打开轴设置'}
            self.release()
            self.config = self.device = None
            failed = '未确认' in self.error or '失败' in self.error
            return {'ok': not failed, 'feedback': self.error if failed else '油门轴已停用'}
        if op != 'configure' or self.owner:
            return {'feedback': '请先释放当前油门轴'}
        if self.tools and (self.tools.busy or self.tools.restart):
            return {'feedback': '请先完成电脑上的驱动设置'}
        return self._configure(headers, local, authorized)

    def handle(self, headers, ident, view, grant, snap, scene, permission, now):
        op = headers.get('X-Axis-Op', '')
        if self.closed or not grant:
            return {'feedback': '油门未授权'}
        if op not in ('choices', 'configure', 'disable', 'take', 'set', 'release'):
            return {'feedback': '不支持的油门操作'}
        if self.salvo.pulse and op not in ('set', 'release'):
            return {'feedback': '请等齐射按键松开'}
        if op in ('take', 'configure') and self.tools and (self.tools.busy or self.tools.restart):
            return {'feedback': '请先完成电脑上的驱动设置'}
        if op in ('release', 'set'):
            if self.owner != ident or self.lease != headers.get('X-Axis-Token'):
                return {'feedback': '油门控制已失效'}
            if op == 'release':
                self.release()
                return {'ok': not self.error, 'feedback': self.error or '油门已归零并释放'}
            if not eligible(snap, scene) or (scene != self.context and not same_pilot_station(self.context, scene)):
                self.release('驾驶状态已改变')
                return {'feedback': self.error}
            return self._set(headers, now)
        if (not view or view.context != scene or headers.get('X-Nonce') != view.nonce or
                not view.flight or permission() != (ident[0], grant)):
            return {'feedback': '面板已切换，请重新操作'}
        if op == 'choices':
            return self.setup(op, headers, ident[0] == 'desktop', lambda: permission() == (ident[0], grant))
        view.nonce = secrets.token_hex(12)
        view.armed = ()
        if op in ('configure', 'disable'):
            return self.setup(op, headers, ident[0] == 'desktop', lambda: permission() == (ident[0], grant))
        if op != 'take' or self.owner or not self.config:
            return {'feedback': '油门未接入或已被占用'}
        if headers.get('X-Config-ID') != self.config['id']:
            return {'feedback': '油门轴配置已改变，请重新确认'}
        if ident[0] != 'desktop' and not self.config['remote']:
            return {'feedback': '请先在电脑允许移动端接管油门'}
        if not eligible(snap, scene):
            return {'feedback': '请确认已在驾驶席，且未切换到炮塔'}
        try:
            self.device.claim()
            self.owner, self.context, self.permission = ident, scene, permission
            self.value = self.seq = self.last_write = 0
            self.error = ''
            self.device.write(0)
            sample = game_keys() if self.factory is VJoy else None
            self.keys = KeyReturn(sample) if sample else None
            self.lease = secrets.token_hex(16)
            self.occupancy = secrets.token_hex(12)
            self.deadline = now + TIMEOUT
            self.check(time.monotonic())
            if not self.owner:
                return {'feedback': self.error}
            if self.watch is None:
                self.watch = threading.Event()
                threading.Thread(target=self._watch, args=(self.watch,),
                                 name='XQ throttle guard', daemon=True).start()
            # An immediate button press needs the new single-use nonce even
            # if the next read of /deck/state has not yet been scheduled.
            return {'ok': True, 'token': self.lease, 'value': 0, 'nonce': view.nonce,
                    'sense': self.config['sense']}
        except Exception as exc:
            self.release(str(exc) if isinstance(exc, AxisError) else '无法启用油门轴')
            return {'feedback': self.error or (str(exc) if isinstance(exc, AxisError) else '请检查 vJoy 设备')}

    def _configure(self, headers, local, authorized):
        values = headers.get('X-Axis-Config', '').split(',')
        if (len(values) != 4 or not re.fullmatch(r'[1-9]|1[0-6]', values[0]) or
                values[1] not in USAGES or values[2] not in DIRECTIONS or values[3] not in ('0', '1')):
            return {'feedback': '油门轴配置无效'}
        device, name, sense, remote = values
        if not local and remote != '1':
            return {'feedback': '移动端不能设置仅电脑使用的油门'}
        try:
            candidate = self.factory(int(device), name, sense)
        except Exception as exc:
            return {'feedback': str(exc) if isinstance(exc, AxisError) else '无法打开 vJoy，请检查本机 64 位驱动'}
        if not authorized():
            return {'feedback': '操作权限已变更，请重新打开轴设置'}
        self.config = dict(device=int(device), name=name, sense=sense, remote=remote == '1',
                           id=secrets.token_hex(12))
        self.device = candidate
        self.error = ''
        return {'ok': True, 'feedback': '本次油门轴已就绪'}

    def _set(self, headers, now):
        seq, value = headers.get('X-Axis-Seq', ''), headers.get('X-Axis-Value', '')
        if (not re.fullmatch('[1-9][0-9]{0,8}', seq) or
                not re.fullmatch('0|-?(?:[1-9][0-9]?|100)', value) or
                (value.startswith('-') and not self.config['sense'].startswith('full'))):
            return {'feedback': '油门位置无效'}
        if int(seq) <= self.seq:
            return {'feedback': '旧油门指令已忽略'}
        self.seq = int(seq)
        if int(value) and now - self.last_write < MIN_INTERVAL:
            return {'limited': True, 'seq': self.seq, 'value': self.value}
        try:
            if self.value != int(value):
                # During a held key, a new non-zero detent replaces the
                # return target. Zero or a manual change after key-up wins.
                if self.keys and (not int(value) or self.keys.phase != 'held'):
                    self.keys.reset()
                self.device.write(int(value))
                self.value = int(value)
                self.last_write = now
        except Exception:
            self.release('油门轴写入失败，请检查设备')
            return {'feedback': self.error}
        self.deadline = now + TIMEOUT
        return {'ok': True, 'seq': self.seq, 'value': self.value}
