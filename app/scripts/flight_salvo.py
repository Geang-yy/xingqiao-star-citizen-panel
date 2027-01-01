"""Three fixed virtual joystick taps for a pilot in SCM missile mode.

The browser never supplies a joystick ID, a button number or a pulse duration.
Only read a local LIVE profile. No keyboard emulation or inferred missile count.
"""
from dataclasses import dataclass, field
from pathlib import Path
import re
import threading
import time
import xml.etree.ElementTree as ET

from sc.game.telemetry.v1 import types_pb2 as T

# Avoid the low default bindings (including button 1, missile launch).
BINDINGS = {
    'salvo_less': (30, 'v_weapon_decrease_max_missiles'),
    'salvo_more': (31, 'v_weapon_increase_max_missiles'),
    'salvo_reset': (32, 'v_weapon_reset_max_missiles'),
}
PULSE_SECONDS = .095
DEVICE = 1


def read_bindings(path):
    """Return only unique, unmodified vJoy bindings in the active profile."""
    if not path or not path.is_absolute() or path.resolve() != path:
        return frozenset()
    if not path.is_file() or path.stat().st_size > 2_097_152:
        return frozenset()
    with path.open('rb') as f:
        text = f.read(2_097_153).decode('utf-8-sig')
    if '<!' in text or '\x00' in text or len(text) > 2_097_152:
        return frozenset()
    xml = ET.fromstring(text)
    profiles = xml.findall('./ActionProfiles')
    if xml.tag != 'ActionMaps' or len(profiles) != 1 or profiles[0].get('profileName') != 'default':
        return frozenset()
    profile = profiles[0]
    sticks = [node for node in profile.findall('./options[@type="joystick"]')
              if re.fullmatch(r'vJoy Device\s+\{BEAD1234-0000-0000-0000-504944564944\}',
                              node.get('Product', '').strip(), re.I)]
    if len(sticks) != 1 or not re.fullmatch(r'[1-9]|1[0-6]', sticks[0].get('instance', '')):
        return frozenset()
    prefix = 'js' + sticks[0].get('instance') + '_button'
    found = {}
    for group in profile.findall('actionmap'):
        for action in group.findall('action'):
            for item in action.findall('rebind'):
                value = item.get('input', '').lower().strip()
                for button in re.findall(r'js[0-9]+_button[0-9]+', value):
                    found.setdefault(button, []).append((group.get('name'), action.get('name'), value))
    return frozenset(key for key, (n, action) in BINDINGS.items()
                     if found.get(prefix + str(n)) == [('spaceship_missiles', action, prefix + str(n))])


def local_bindings():
    from flight_log import locate
    log = locate()
    if not log:
        return frozenset()
    return read_bindings(Path(log).parent / 'USER/Client/0/Profiles/default/actionmaps.xml')


def in_missile_mode(modes):
    return bool(modes and modes['ready'] and modes['master'] == T.VEHICLE_MASTER_MODE_SCM
                and modes['op'] == T.ACTOR_OPERATOR_MODE_MISSILE)


@dataclass
class Pulse:
    device: object
    number: int
    ident: tuple
    standalone: bool
    done: threading.Event = field(default_factory=threading.Event)
    feedback: str = ''


class Salvo:
    """Shared with the throttle under its cockpit lock. One tap, one release."""
    def __init__(self, axis, bindings):
        self.axis = axis
        self.bindings = bindings
        self.allowed = frozenset()
        self.next_read = 0.
        self.pulse = None
        self.fault = ''

    def reasons(self, modes, ident, grant, snap, now, *, refresh=False):
        if not in_missile_mode(modes):
            return {}
        def blocked(reason):
            return dict.fromkeys(BINDINGS, reason)
        a = self.axis
        if not grant:
            return blocked('只读')
        if not modes['pilot'] or a.closed:
            return blocked('仅驾驶席可用')
        game = snap['latest'].game
        if game.state != 3 or game.menu_open:
            return blocked('请返回游戏')
        if not a.present or (a.tools and (a.tools.busy or a.tools.restart)):
            return blocked('请检查 vJoy')
        if self.fault:
            return blocked(self.fault)
        if a.owner and a.owner != ident:
            return blocked('其他屏幕已接管')
        if a.config:
            if not a.config['remote'] and ident[0] != 'desktop':
                return blocked('仅限本机')
            if a.config['device'] != DEVICE or a.config['name'] != 'Z':
                return blocked('请选择 vJoy 1 的 Z 轴')
        if refresh or now >= self.next_read:
            try:
                self.allowed = self.bindings()
            except (OSError, ValueError, RuntimeError, ET.ParseError):
                self.allowed = frozenset()
            self.next_read = now + 2
        return {key: '' if key in self.allowed else '请检查游戏绑定' for key in BINDINGS}

    def begin(self, key, ident, headers, authorized):
        a = self.axis
        if self.pulse:
            return None, '请等按键松开'
        if headers.get('X-Axis-Token', '') != a.lease:
            return None, '油门接管状态已变化'
        if a.owner and (a.owner != ident or not a.lease):
            return None, '其他屏幕已接管'
        standalone = not a.owner
        acquired = False
        try:
            device = a.device or a.factory(DEVICE, 'Z', 'full+')
            if not device.supports_salvo():
                return None, '请检查单 Z 轴和 32 个按钮'
            if standalone:
                if not device.neutral():
                    return None, '请先确认油门中位'
                device.claim()
                acquired = True
                # vJoy SetBtn writes the entire cached report. On a fresh
                # acquisition the cached Z can otherwise be full forward.
                device.write(0)
            if not authorized():
                if acquired:
                    device.release()
                return None, '状态已改变，已取消'
            pulse = self.pulse = Pulse(device, BINDINGS[key][0], ident, standalone)
            device.button(pulse.number, True)
            return pulse, ''
        except Exception:
            if self.pulse:
                self._release('按键未确认')
            elif acquired:
                try:
                    device.release()
                except Exception:
                    self.fault = '请检查 vJoy 设备'
            return None, self.fault or 'vJoy 未就绪，请检查设备'

    def _release(self, feedback):
        pulse = self.pulse
        if not pulse:
            return
        self.pulse = None
        pulse.feedback = feedback
        try:
            # Retry only UP if the driver did not acknowledge it. Never
            # repeat a press, and never reset any other axis or button.
            for attempt in range(2):
                try:
                    pulse.device.button(pulse.number, False)
                    break
                except Exception:
                    if attempt:
                        self.fault = pulse.feedback = '按键释放未确认，请检查 vJoy'
        finally:
            if pulse.standalone:
                try:
                    pulse.device.release()
                except Exception:
                    self.fault = pulse.feedback = '设备释放未确认，请检查 vJoy'
            pulse.done.set()

    def cancel(self, ident=None):
        if self.pulse and (ident is None or self.pulse.ident == ident):
            self._release('已松开，请核对游戏')

    def finish(self, pulse):
        # Do not block the throttle, its guard or other display updates.
        try:
            pulse.done.wait(PULSE_SECONDS)
        finally:
            with self.axis.cockpit.lock:
                if self.pulse is pulse:
                    self._release('已发送，请看 HUD')
        return pulse.feedback
