"""Per-view virtual keys. Resolve and authorize again at dispatch, never queue or replay a press."""
from dataclasses import dataclass, field
import json
import os
import re
import secrets
import tempfile
import threading
import time
from pathlib import Path

import mk2_pages as M
import deck_i18n as I
import deck_readings as R
from deck_panel import action_needs_vehicle
from flight_axis import Throttle, eligible, same_pilot_station
from flight_salvo import BINDINGS as SALVO_KEYS
from sc.game.telemetry.v1 import types_pb2 as T

# All mappings are local constants, never a client-supplied engine command.
SPECIAL = ('master-mode', 'operator-mode', 'quantum-drive')
GROUPS = {
    '常用': 'gear ifcs_coupled v_atc_request master-mode operator-mode pwr_all pwr_engines pwr_weapons pwr_shields quantum-drive lights doors_lock doors_open v_invoke_ping v_starmap',
    '飞行': 'v_flightready vtol transformation ifcs_cruise ifcs_speed_limiter v_ifcs_speed_limiter_down v_ifcs_speed_limiter_up ifcs_esp ifcs_g_safe ifcs_gravity_comp ifcs_prox_assist ifcs_stability ifcs_wind_comp ifcs_command_behaviour ifcs_core',
    '能源': 'pwr_all pwr_engines pwr_weapons pwr_shields v_flightready lights doors_open doors_lock v_toggle_all_portlocks v_set_refuel_mode',
    '战术': 'v_invoke_ping v_scanning_trigger_scan v_dec_scan_focus_level v_inc_scan_focus_level light_amp wpn_gimbal wpn_stagger wpn_lag_pip wpn_single_pip wpn_pip_fade wpn_magnified wpn_prec_lines v_enter_remote_turret_1 v_enter_remote_turret_2 v_enter_remote_turret_3',
    '通讯': 'v_atc_request v_atc_loading_area_request v_toggle_docking_request v_target_hail v_starmap foip_cyclechannel foip_pushtotalk foip_pushtotalk_proximity foip_viewownplayer v_flight_advanced_hud_toggle',
    '人物': 'mobiglas pc_pit_inventory toggleEquipHelmet toggle_flashlight visor_wipe headtrack_enabled headtrack_recenter_device hmd_recenter hmd_theater_mode_toggle hmd_toggle',
    '作业': 'v_toggle_mining_laser_type v_mining_use_consumable1 v_mining_use_consumable2 v_mining_use_consumable3 v_mining_use_permanent_modifier tractor_beam_vehicle_decrease_distance tractor_beam_vehicle_increase_distance v_salvage_toggle_gimbal_mode v_salvage_reset_gimbal v_salvage_cycle_modifiers_left v_salvage_cycle_modifiers_right v_salvage_cycle_modifiers_structural v_salvage_toggle_beam_spacing_axis v_salvage_decrease_beam_spacing v_salvage_increase_beam_spacing v_salvage_focus_disintegrate v_salvage_focus_fracture',
    '社交': ' '.join(M.EMOTE_ACTIONS),
    '应急': 'v_eject v_self_destruct v_emergency_exit v_jettison_volatile_cargo',
}
GROUPS = {k:v.split() for k,v in GROUPS.items()}
LABELS = {'pwr_all':'总电源','pwr_engines':'引擎供电','pwr_weapons':'武器供电','pwr_shields':'护盾供电',
          'v_jettison_volatile_cargo':'抛弃易爆货物','v_toggle_all_portlocks':'接口锁','v_invoke_ping':'扫描脉冲',
          'v_scanning_trigger_scan':'目标扫描','v_flight_advanced_hud_toggle':'高级仪表','transformation':'舰体变形'}
CELLS = {}
NAMES = {}
for keys in GROUPS.values():
    for key in keys:
        if key in SPECIAL:
            cell = {'action': key}
            name = M.SPECIAL_LABELS[key][0]
        elif key in M.TOGGLE_ACTION or R.extra_actions(key):
            cell = {'kind':'state-toggle','field':key}
            name = I.field_label(key)[0]
        else:
            if key not in M.ACTION_LABELS and key not in I.EXTRA_ACTION_LABELS:
                raise ValueError(key)
            cell = {'kind':'trigger','game_action':key}
            name = I.action_label(key)[0]
        CELLS[key] = cell
        NAMES[key] = LABELS.get(key, name)

# The two sides of a relative control are fixed by the catalog. A widget
# preference can never inject another command, nor introduce a macro.
ADJUSTMENTS = {
    'v_ifcs_speed_limiter_up': ('v_ifcs_speed_limiter_down', '限速'),
    'v_inc_scan_focus_level': ('v_dec_scan_focus_level', '扫描焦距'),
    'tractor_beam_vehicle_increase_distance': ('tractor_beam_vehicle_decrease_distance', '牵引距离'),
}
LIMIT_KEYS = frozenset(('v_ifcs_speed_limiter_up', 'v_ifcs_speed_limiter_down'))
WIDGETS = {key: ['switch'] for key, cell in CELLS.items()
           if cell.get('kind') == 'state-toggle' and key not in M.DANGEROUS_ACTIONS}
WIDGETS.update({k: ['dial', 'slide'] for k in ADJUSTMENTS})

# Commands available from the flight instrument only. A step advances a
# single operator mode, never a loop or a request to use equipment.
FLIGHT_MODES = {
    'mode_nav': ('v_master_mode_set_nav', 'master', T.VEHICLE_MASTER_MODE_NAVIGATION),
    'mode_scm': ('v_master_mode_set_scm', 'master', T.VEHICLE_MASTER_MODE_SCM),
    'mode_flight': ('v_set_flight_mode', 'op', T.ACTOR_OPERATOR_MODE_FLIGHT),
    'mode_quantum': ('v_set_quantum_mode', 'op', T.ACTOR_OPERATOR_MODE_QUANTUM_NAVIGATION),
    'mode_scan': ('v_set_scan_mode', 'op', T.ACTOR_OPERATOR_MODE_SCANNING),
    'mode_guns': ('v_set_guns_mode', 'op', T.ACTOR_OPERATOR_MODE_COMBAT),
}

# Publish the same limits used at dispatch.
MODE_PANELS = {
    T.VEHICLE_MASTER_MODE_NAVIGATION: ('mode_flight', 'mode_quantum', 'mode_scan'),
    T.VEHICLE_MASTER_MODE_SCM: ('mode_guns', 'mode_missile', 'mode_scan'),
}
FLIGHT_MODE_KEYS = (*FLIGHT_MODES, 'mode_missile')

# No explicit missile selector in the SDK. Pick just one adjacent SCM step
# from the latest frame. Only the returned operator mode confirms arrival.
_MISSILE_STEP = {
    T.ACTOR_OPERATOR_MODE_COMBAT: 'v_operator_mode_cycle_forward',
    T.ACTOR_OPERATOR_MODE_SCANNING: 'v_operator_mode_cycle_back',
}


def flight_modes(snap, scene):
    f = snap['latest']
    if not f.HasField('vehicle') or not f.vehicle.HasField('state'):
        return {}
    mm = f.vehicle.state.master_mode
    op = f.actor.state.operator_mode
    return dict(master=int(mm.mode), op=int(op),
                ready=bool(mm.spooled), pilot=eligible(snap, scene))


def mode_action(key, modes, actions):
    if not modes:
        return None, '未登舰'
    if not modes['master'] or not modes['op']:
        return None, '无数据'
    if not modes['pilot']:
        return None, '不可操作'
    if not modes['ready']:
        return None, '切换中'
    if key == 'mode_missile':
        action = _MISSILE_STEP.get(modes['op'])
        field, target = 'op', T.ACTOR_OPERATOR_MODE_MISSILE
    else:
        action, field, target = FLIGHT_MODES[key]
    if field == 'op' and key not in MODE_PANELS.get(modes['master'], ()):
        return None, '当前主模式不支持'
    if modes[field] == target:
        return None, '已选中'
    if not action:
        return None, '当前模式不支持'
    if action not in actions:
        return None, '未开放'
    return action, ''


def coupling_action(frame, actions, display):
    """Use the same verified direction and permission as the physical deck."""
    if not frame.HasField('vehicle') or not frame.vehicle.HasField('state'):
        return None, '未登舰'
    exists, value, _, can_fire, _ = M.toggle_info('ifcs_coupled', frame)
    if not exists:
        return None, '无数据'
    if not can_fire:
        return None, value if display else '游戏未开放耦合切换'
    wanted = M.toggle_action_for('ifcs_coupled', frame, actions)
    if wanted:
        return wanted, value
    # An undirected toggle can invert a newer state. Keep the readout but
    # disable the command if this particular direction was not offered.
    return None, value if display else '游戏未开放此方向的耦合切换'


def resolve(key, snap, *, display=False):
    frame, actions = snap['latest'], snap['actions']
    if key == 'ifcs_coupled':
        return coupling_action(frame, actions, display)
    cell = CELLS[key]
    action, ok, reason = R.action_for(cell, frame, actions)
    vehicle = frame.HasField('vehicle') and frame.vehicle.HasField('state')
    needs = action_needs_vehicle(action or key)
    value = ''
    if cell.get('kind') != 'trigger':
        value = R.reading(cell,'CONNECTED',frame,True,actions)['value']
    if needs and not vehicle:
        return None, '未登舰'
    if reason=='unavailable':
        # A read-only setting can still have a valid active state.
        if display and value=='已开':
            return None,value
        return None,'不可用'
    if key in LIMIT_KEYS:
        limiter = R.read(frame, R.FIELDS['ifcs_speed_limiter'][0])
        if limiter is None:
            return None, '限速状态未知'
        if not limiter.enabled:
            return None, '不可用'
        if not limiter.active:
            return None, '限速器已关'
    if not ok or action not in actions:
        # Read access and permission to send a toggle are independent.
        if display and cell.get('kind')=='state-toggle' and value:
            return None,value
        if reason in ('transient','no_data','no_vehicle'):
            return None, value or '无数据'
        return None, ('未授权' if not actions else '不支持')
    return action, value

def checked_layout(text):
    if not text or len(text)>4096:raise ValueError()
    value=json.loads(text)
    if not isinstance(value,list) or not 1<=len(value)<=45:raise ValueError()
    used=set()
    for pair in value:
        if not isinstance(pair,list) or len(pair) not in (2,3):raise ValueError()
        name,width=pair[:2]
        if not isinstance(name,str) or name not in CELLS or name in used:raise ValueError()
        if type(width) is not int or width not in (1,2):raise ValueError()
        if len(pair)==3 and pair[2] not in WIDGETS.get(name,()):raise ValueError()
        used.add(name)
    return value

def checked_pins(text):
    if not text or len(text)>512:raise ValueError()
    keys=json.loads(text)
    blocked=set(GROUPS['应急'])|M.DANGEROUS_ACTIONS|LIMIT_KEYS|{'ifcs_cruise','ifcs_speed_limiter'}
    if (not isinstance(keys,list) or len(keys)!=4
            or not all(isinstance(k,str) and k in CELLS and k not in blocked for k in keys)
            or len(set(keys))!=4):
        raise ValueError()
    return keys


def desktop_layout(text=None, *, pins=False):
    # The desktop port changes on launch. Keep the two layouts independent.
    from connection_code import USER_DIR
    validate=checked_pins if pins else checked_layout
    path=Path(USER_DIR)/('flight-shortcuts.json' if pins else 'touch-layout.json')
    if text is None:
        try:
            if path.stat().st_size<=4096:return validate(path.read_text(encoding='utf8'))
        except (OSError,ValueError):pass
        return None
    value=validate(text)
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(json.dumps(value).encode())
    try:os.replace(f.name,path)
    finally:Path(f.name).unlink(missing_ok=True)
    return value

@dataclass
class View:
    context: tuple
    expires: float
    nonce: str = field(default_factory=lambda: secrets.token_hex(12))
    # Changes on ship, seat or grant changes, not on each accepted button.
    scope: str = field(default_factory=lambda: secrets.token_hex(8))
    offered: dict = field(default_factory=dict)
    armed: tuple = ()
    busy: bool = False
    flight: bool = False

def for_display(display):
    """Share a single flight controller without opening a browser or LAN port."""
    with display.lock:
        if display.cockpit is None:
            display.cockpit = Cockpit(display.hub)
            display.cockpit.axis.tools = display.flight_tools
        return display.cockpit


class Cockpit:
    def __init__(self, hub, *, axis_factory=None):
        self.hub = hub
        self.lock = threading.RLock()
        self.views = {}
        self.sent = {}
        self.sequence = None
        self.changed = 0
        self.axis = Throttle(self, axis_factory) if axis_factory is not None else Throttle(self)

    def close(self):
        self.axis.close()

    def sample(self, now, grant):
        snap = self.hub.snapshot() if self.hub else {}
        f = snap.get('latest')
        status = snap.get('status','NO_GAME')
        if not (status == 'CONNECTED' and f is not None and snap.get('fresh')):
            return snap, None, '遥测过期' if status in ('STALE','CONNECTED') else '未连接'
        seq = (snap['generation'], f.header.sequence)
        if seq != self.sequence:
            self.sequence, self.changed = seq, now
        if now-min(snap['last_frame'],snap.get('last_progress',now),self.changed) > 1.6:
            return snap,None,'遥测过期'
        if f.HasField('game') and f.game.state in (1,2):
            return snap,None,'等待进入游戏'
        vehicle = f.vehicle.state
        scene = (grant,snap['generation'],f.HasField('vehicle'),vehicle.class_name,vehicle.name,
                 f.actor.state.locomotion, f.actor.state.crew_role, f.actor.state.operator_mode,
                 vehicle.master_mode.mode)
        return snap,scene,'可操作' if snap['actions'] else '游戏未开放动作'

    def handle(self, op, headers, permission):
        screen = headers.get('X-Screen','')
        if not re.fullmatch('[a-f0-9]{24}', screen):
            return {'feedback':'页面无效'}
        with self.lock:
            principal, grant = permission()
            if not principal:
                return {'feedback':'设备已断开'}
            if op=='layout':
                if principal!='desktop':return {'saved':False}
                style=headers.get('X-Layout-Kind','deck')
                if style not in ('deck','pins'):return {'saved':False}
                try:return {'saved':bool(desktop_layout(headers.get('X-Layout',''),pins=style=='pins'))}
                except (OSError,ValueError):return {'saved':False}
            now = time.monotonic()
            ident = (principal,screen)
            self.views = {k:v for k,v in self.views.items() if v.expires > now or v.busy}
            self.axis.check(now)
            if op=='cancel':
                self.axis.salvo.cancel(ident)
                if self.axis.owner==ident:self.axis.release()
                self.views.pop(ident,None)
                return {}
            snap,scene,message = self.sample(now,grant)
            view = self.views.get(ident)
            if op=='state':
                flight=headers.get('X-Flight')=='1'
                if not flight or not view or view.context!=scene or not grant:
                    self.axis.salvo.cancel(ident)
                # Invalidate all old presses when a mode changes, while keeping
                # the existing pilot's throttle lease and feedback scope.
                if (flight and view and view.flight and view.context!=scene and
                        same_pilot_station(view.context,scene) and eligible(snap,scene)):
                    view.context=scene
                    view.nonce=secrets.token_hex(12)
                    view.armed=()
                    view.offered={}
                if view is None or view.context != scene or view.flight!=flight:
                    if self.axis.owner==ident:self.axis.release()
                    if view is None and len(self.views)>=48:
                        return {'feedback':'窗口过多'}
                    view = self.views[ident] = View(scene,now+2.5,flight=flight)
                view.expires=now+2.5
                data = dict(access=bool(grant),status=message if grant else '只读',nonce=view.nonce,scope=view.scope,keys={})
                if flight:
                    self.axis.heartbeat(ident,headers.get('X-Axis-Token'),now)
                    data['axis']=self.axis.state(ident,grant,snap,scene)
                if headers.get('X-Catalog')=='1':
                    data.update(groups=GROUPS,labels=NAMES,danger=sorted(M.DANGEROUS_ACTIONS),
                                widgets=WIDGETS,adjustments=ADJUSTMENTS,modePanels=MODE_PANELS)
                    if principal=='desktop':
                        data['layout']=desktop_layout()
                        data['pins']=desktop_layout(pins=True)
                if scene:
                    offered={}
                    for key in CELLS:
                        act,value=resolve(key,snap,display=True)
                        hold=bool(act and act in snap.get('holdable',set()) and key not in M.DANGEROUS_ACTIONS)
                        data['keys'][key]=[bool(act),value,hold]
                        offered[key]=(act,value,hold)
                    if flight:
                        modes=data['modes']=flight_modes(snap,scene)
                        for key in FLIGHT_MODE_KEYS:
                            act,value=mode_action(key,modes,snap['actions'])
                            data['keys'][key]=[bool(act),value,False]
                            offered[key]=(act,value,False)
                        buttons=self.axis.salvo.reasons(modes,ident,grant,snap,now)
                        for key,reason in buttons.items():
                            data['keys'][key]=[not reason,reason,False]
                            offered[key]=(key if not reason else None,reason,False)
                    if view.offered and view.offered!=offered:
                        view.nonce=data['nonce']=secrets.token_hex(12)
                    view.offered=offered
                return data
            if op=='axis':
                return self.axis.handle(headers,ident,view,grant,snap,scene,permission,now)
            if op!='tap' or not grant:
                return {'feedback':'仅可查看'}
            if not view or not scene or view.context!=scene or headers.get('X-Nonce')!=view.nonce:
                return {'feedback':'状态已改变，已取消'}
            if view.busy:
                return {'feedback':'发送中'}
            key=headers.get('X-Button','')
            view.nonce=secrets.token_hex(12)
            arm,view.armed=view.armed,()
            if key in FLIGHT_MODE_KEYS and view.flight:
                action,value=mode_action(key,flight_modes(snap,scene),snap['actions'])
            elif key in SALVO_KEYS and view.flight:
                reasons=self.axis.salvo.reasons(flight_modes(snap,scene),ident,grant,snap,now,refresh=True)
                if reasons.get(key,'请先切到导弹模式'):
                    return {'feedback':reasons.get(key,'请先切到导弹模式')}
                action,value=key,''
            elif key in CELLS:
                action,value=resolve(key,snap)
            else:
                return {'feedback':'不支持'}
            if not action:
                return {'feedback':value}
            offered=view.offered.get(key)
            if not offered or offered[:2]!=(action,value):
                return {'feedback':'状态已改变，已取消'}
            if action in M.DANGEROUS_ACTIONS:
                proof=headers.get('X-Confirm','')
                if not proof:
                    ticket=secrets.token_hex(12)
                    view.armed=(key,now,ticket)
                    return {'feedback':'请再次点击确认','confirm':ticket}
                if not arm or arm[0]!=key or arm[2]!=proof or not .45<=now-arm[1]<=M.ARM_TIMEOUT:
                    return {'feedback':'确认已取消'}
            bucket=('mode' if key in FLIGHT_MODE_KEYS else 'limiter' if key in LIMIT_KEYS
                    else 'salvo' if key in SALVO_KEYS
                    else 'coupling' if key=='ifcs_coupled' else action)
            last=self.sent.get(bucket,-1)
            if now-last<(.25 if key in SALVO_KEYS else .36):
                return {'feedback':'冷却中'}
            ms=headers.get('X-Hold','0')
            if not re.fullmatch('[0-9]{1,5}',ms):
                return {'feedback':'时长无效'}
            hold=min(int(ms),10000) if offered[2] and int(ms)>=350 else None
            if permission()!=(principal,grant):
                return {'feedback':'权限已撤销'}
            if key in SALVO_KEYS:
                def still_authorized():
                    if permission()!=(principal,grant):
                        return False
                    ts=time.monotonic()
                    current,context,_=self.sample(ts,grant)
                    if not context or context!=scene:
                        return False
                    checks=self.axis.salvo.reasons(flight_modes(current,context),ident,grant,current,ts)
                    return checks.get(key)==''
                pulse,reason=self.axis.salvo.begin(key,ident,headers,still_authorized)
                if not pulse:
                    return {'feedback':reason}
            self.sent[bucket]=now
            view.busy=True
        try:
            if key in SALVO_KEYS:
                return {'feedback':self.axis.salvo.finish(pulse)}
            _,reply,_=self.hub.send_action(action,hold,snap['generation'])
            return {'feedback':reply}
        finally:
            with self.lock:
                view.busy=False
