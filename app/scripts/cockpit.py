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

def resolve(key, snap):
    frame, actions = snap['latest'], snap['actions']
    cell = CELLS[key]
    action, ok, reason = R.action_for(cell, frame, actions)
    vehicle = frame.HasField('vehicle') and frame.vehicle.HasField('state')
    needs = action_needs_vehicle(action or key)
    value = ''
    if cell.get('kind') != 'trigger':
        value = R.reading(cell,'CONNECTED',frame,True,actions)['value']
    if needs and not vehicle:
        return None, '未登舰'
    if key in R.FIELDS and R.FIELDS[key][0]:
        field_state=R.read(frame,R.FIELDS[key][0])
        if hasattr(field_state,'active'):
            if not field_state.enabled:return None,'不可用'
            value='已开' if field_state.active else '已关'
    if not ok or action not in actions:
        if reason in ('transient','no_data','no_vehicle','unavailable'):
            return None, value or '无数据'
        return None, ('未授权' if not actions else '不支持')
    return action, value

def checked_layout(text):
    if not text or len(text)>4096:raise ValueError()
    value=json.loads(text)
    if not isinstance(value,list) or not 1<=len(value)<=45:raise ValueError()
    used=set()
    for pair in value:
        if not isinstance(pair,list) or len(pair)!=2:raise ValueError()
        name,width=pair
        if not isinstance(name,str) or name not in CELLS or name in used:raise ValueError()
        if type(width) is not int or width not in (1,2):raise ValueError()
        used.add(name)
    return value

def desktop_layout(text=None):
    # Loopback uses a new port each launch, so localStorage alone cannot restore the layout.
    from connection_code import USER_DIR
    path=Path(USER_DIR)/'touch-layout.json'
    if text is None:
        try:
            if path.stat().st_size<=4096:return checked_layout(path.read_text(encoding='utf8'))
        except (OSError,ValueError):pass
        return None
    value=checked_layout(text)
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
    offered: dict = field(default_factory=dict)
    armed: tuple = ()
    busy: bool = False

class Cockpit:
    def __init__(self, hub):
        self.hub = hub
        self.lock = threading.RLock()
        self.views = {}
        self.sent = {}
        self.sequence = None
        self.changed = 0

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
                try:return {'saved':bool(desktop_layout(headers.get('X-Layout','')))}
                except (OSError,ValueError):return {'saved':False}
            now = time.monotonic()
            ident = (principal,screen)
            self.views = {k:v for k,v in self.views.items() if v.expires > now or v.busy}
            if op=='cancel':
                self.views.pop(ident,None)
                return {}
            snap,scene,message = self.sample(now,grant)
            view = self.views.get(ident)
            if op=='state':
                if view is None or view.context != scene:
                    if len(self.views)>=48:
                        return {'feedback':'窗口过多'}
                    view = self.views[ident] = View(scene,now+2.5)
                view.expires=now+2.5
                data = dict(access=bool(grant),status=message if grant else '只读',nonce=view.nonce,keys={})
                if headers.get('X-Catalog')=='1':
                    data.update(groups=GROUPS,labels=NAMES,danger=sorted(M.DANGEROUS_ACTIONS))
                    if principal=='desktop':data['layout']=desktop_layout()
                if scene:
                    offered={}
                    for key in CELLS:
                        act,value=resolve(key,snap)
                        hold=bool(act and act in snap.get('holdable',set()) and key not in M.DANGEROUS_ACTIONS)
                        data['keys'][key]=[bool(act),value,hold]
                        offered[key]=(act,value,hold)
                    if view.offered and view.offered!=offered:
                        view.nonce=data['nonce']=secrets.token_hex(12)
                    view.offered=offered
                return data
            if op!='tap' or not grant:
                return {'feedback':'仅可查看'}
            if not view or not scene or view.context!=scene or headers.get('X-Nonce')!=view.nonce:
                return {'feedback':'状态已改变，已取消'}
            if view.busy:
                return {'feedback':'发送中'}
            key=headers.get('X-Button','')
            view.nonce=secrets.token_hex(12)
            arm,view.armed=view.armed,()
            if key not in CELLS:
                return {'feedback':'不支持'}
            action,value=resolve(key,snap)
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
            last=self.sent.get(action,0)
            if now-last<.36:
                return {'feedback':'冷却中'}
            ms=headers.get('X-Hold','0')
            if not re.fullmatch('[0-9]{1,5}',ms):
                return {'feedback':'时长无效'}
            hold=min(int(ms),10000) if offered[2] and int(ms)>=350 else None
            if permission()!=(principal,grant):
                return {'feedback':'权限已撤销'}
            self.sent[action]=now
            view.busy=True
        try:
            _,reply,_=self.hub.send_action(action,hold,snap['generation'])
            return {'feedback':reply}
        finally:
            with self.lock:
                view.busy=False
