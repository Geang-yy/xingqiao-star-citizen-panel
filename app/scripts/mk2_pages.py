"""Seven official MK.2 pages translated to Chinese + 293V2 state machine.

Layout authority: reference/mk2.toml (copied from cig-oss/sc-stardeck-plugin main).
Logical key numbers are row-major from the top-left (1..15); the verified 293V2
row swap lives only in layout_293.py and must not be repeated here.
"""
from math import isfinite
from pathlib import Path
import time
import tomllib

PROJ = Path(__file__).resolve().parent.parent
MK2_TOML = PROJ / 'reference' / 'mk2.toml'

DEFAULT_PAGE = 'Flight'
EXPECTED_ORDER = ['Flight', 'Ship', 'On Foot', 'Social', 'Mining', 'Salvage', 'Scanning']
PAGE_CN = {
    'Flight': '飞行',
    'Ship': '舰船',
    'On Foot': '人物',
    'Social': '社交',
    'Mining': '采矿',
    'Salvage': '回收',
    'Scanning': '扫描',
}

# Chinese palette
WHITE, DIM = '#f4faff', '#90a7bd'
CYAN, MINT, BLUE, VIOLET = '#49dcff', '#4ce8b4', '#74aaff', '#be9aff'
GOLD, RED = '#ffbf4a', '#ff6068'
GREEN = MINT
PAGE_COLOR = VIOLET

WAIT_VALUE = {
    'NEED_PASS': '缺口令', 'BAD_PASS': '口令错', 'NO_GAME': '未连接',
    'CONNECTING': '连接中', 'COOLDOWN': '限流中', 'ERROR': '出错',
}
WAIT_COLOR = {
    'NEED_PASS': GOLD, 'BAD_PASS': RED, 'NO_GAME': DIM,
    'CONNECTING': CYAN, 'COOLDOWN': GOLD, 'ERROR': RED,
}
GAME_STATE_CN = {0: '游戏中', 1: '主菜单', 2: '加载中', 3: '游戏中'}

# Fields / labels / Chinese badges
GAUGE_LABELS = {
    'speed': ('速度', '速'), 'shields': ('护盾', '盾'), 'hull': ('船体', '船'),
    'h2_fuel': ('氢燃料', '氢'), 'qt_fuel': ('量子燃料', '量'),
    'health': ('生命', '命'), 'heart_rate': ('心率', '心'),
    'oxygen': ('氧气', '氧'), 'breathable': ('呼吸', '呼'),
    'ambient_radiation': ('环境辐射', '辐'), 'locomotion': ('移动', '步'),
}
ALLOCATION_FIELDS = {'ann_wpn': ('武器状态', '武'), 'ann_shld': ('护盾状态', '盾')}
ANN_LABELS = {
    **ALLOCATION_FIELDS,
    'ann_hit': ('受击', '击'), 'ann_prox': ('接近', '近'), 'ann_misl': ('导弹', '弹'),
}
TOGGLE_LABELS = {
    'pwr_shields': ('护盾电', '盾'), 'pwr_engines': ('引擎电', '擎'),
    'pwr_weapons': ('武器电', '武'), 'lights': ('外灯', '灯'),
    'doors_open': ('舱门', '门'), 'doors_lock': ('门锁', '锁'),
    'gear': ('起落架', '架'), 'ifcs_coupled': ('矢量耦合', '耦'),
}
TOGGLE_ACTION = {
    'pwr_shields': 'v_power_toggle_shields',
    'pwr_engines': 'v_power_toggle_thrusters',
    'pwr_weapons': 'v_power_toggle_weapons',
    'lights': 'v_lights',
    'doors_open': 'v_toggle_all_doors',
    'doors_lock': 'v_toggle_all_doorlocks',
    'gear': 'v_toggle_landing_system',
    'ifcs_coupled': 'v_ifcs_vector_decoupling_toggle',
}
# Live F8C, SC 5.0: despite "decoupling" in the identifiers, OFF sets
# coupled=false and ON sets coupled=true. Keyed by the current readout.
COUPLING_COMMAND = {True: 'v_ifcs_vector_decoupling_off', False: 'v_ifcs_vector_decoupling_on'}
SPECIAL_LABELS = {
    'boost': ('加力', '加'), 'master-mode': ('主模式', '模'),
    'quantum-drive': ('量子驱动', '量'), 'operator-mode': ('操作模式', '操'),
    'pilot': ('飞行员', '员'), 'mission': ('任务', '务'),
}

# Preserve the old dashboard's recognizable line icons wherever a function
# existed in it (dock_zh.pictogram slots 1..15).
OLD_FIELD_ICONS = {
    'speed': 1, 'shields': 5, 'hull': 6, 'h2_fuel': 3, 'qt_fuel': 4,
    'pwr_shields': 13, 'pwr_engines': 13, 'pwr_weapons': 13,
    'lights': 12, 'gear': 11,
}
OLD_SPECIAL_ICONS = {
    'boost': 7, 'master-mode': 9, 'quantum-drive': 15,
    'operator-mode': 14, 'pilot': 10,
}
OLD_TRIGGER_ICONS = {'v_invoke_ping': 8}

# game_action -> (Chinese label, one-character badge)
ACTION_LABELS = {
    'v_invoke_ping': ('扫描脉冲', '脉'),
    'v_atc_request': ('申请起降', '塔'),
    'v_eject': ('弹射', '弹'),
    'v_self_destruct': ('自毁', '毁'),
    'v_emergency_exit': ('紧急撤离', '撤'),
    'mobiglas': ('腕机', '腕'),
    'v_starmap': ('星图', '图'),
    'toggle_flashlight': ('手电', '手'),
    'emote_agree': ('同意', '同'),
    'emote_angry': ('生气', '怒'),
    'emote_atease': ('稍息', '息'),
    'emote_attention': ('立正', '立'),
    'emote_blah': ('唠叨', '唠'),
    'emote_bored': ('无聊', '默'),
    'emote_bow': ('鞠躬', '躬'),
    'emote_burp': ('打嗝', '嗝'),
    'emote_cheer': ('欢呼', '欢'),
    'emote_chicken': ('胆小鬼', '怯'),
    'emote_clap': ('鼓掌', '掌'),
    'emote_come': ('过来', '来'),
    'emote_cry': ('哭', '哭'),
    'emote_dance': ('跳舞', '舞'),
    'emote_disagree': ('反对', '反'),
    'emote_failure': ('失败', '败'),
    'emote_flex': ('秀肌肉', '肌'),
    'emote_flirt': ('调情', '情'),
    'emote_gasp': ('惊讶', '惊'),
    'emote_gloat': ('得意', '意'),
    'emote_greet': ('打招呼', '招'),
    'emote_laugh': ('大笑', '笑'),
    'emote_launch': ('发射', '发'),
    'emote_point': ('指向', '指'),
    'emote_rude': ('无礼', '礼'),
    'emote_salute': ('敬礼', '敬'),
    'emote_sit': ('坐下', '坐'),
    'emote_sleep': ('睡觉', '睡'),
    'emote_smell': ('闻味', '闻'),
    'emote_taunt': ('嘲讽', '嘲'),
    'emote_threaten': ('威胁', '威'),
    'emote_wait': ('等待', '等'),
    'emote_wave': ('挥手', '挥'),
    'emote_whistle': ('吹口哨', '哨'),
    'v_mining_use_consumable1': ('耗材1', '1'),
    'v_mining_use_consumable2': ('耗材2', '2'),
    'v_mining_use_consumable3': ('耗材3', '3'),
    'v_mining_use_permanent_modifier': ('采矿改件', '改'),
    'v_jettison_volatile_cargo': ('抛货', '抛'),
    'v_scanning_trigger_scan': ('扫描', '扫'),
    'v_salvage_toggle_gimbal_mode': ('云台模式', '云'),
    'v_salvage_reset_gimbal': ('复位云台', '复'),
    'v_salvage_cycle_modifiers_left': ('左调', '左'),
    'v_salvage_cycle_modifiers_right': ('右调', '右'),
    'v_salvage_cycle_modifiers_structural': ('结构', '构'),
    'v_salvage_toggle_beam_spacing_axis': ('光束轴', '轴'),
    'v_salvage_decrease_beam_spacing': ('缩光束', '缩'),
    'v_salvage_increase_beam_spacing': ('扩光束', '扩'),
    'v_dec_scan_focus_level': ('聚焦减', '减'),
    'v_inc_scan_focus_level': ('聚焦加', '加'),
}
DANGEROUS_ACTIONS = {
    'v_eject', 'v_self_destruct', 'v_emergency_exit', 'v_jettison_volatile_cargo',
}
# Official actions.toml order; the first 13 are on the original Social page.
EMOTE_ACTIONS = [
    'emote_agree', 'emote_angry', 'emote_atease', 'emote_attention',
    'emote_blah', 'emote_bored', 'emote_bow', 'emote_burp', 'emote_cheer',
    'emote_chicken', 'emote_clap', 'emote_come', 'emote_cry',
    'emote_dance', 'emote_disagree', 'emote_failure', 'emote_flex',
    'emote_flirt', 'emote_gasp', 'emote_gloat', 'emote_greet',
    'emote_laugh', 'emote_launch', 'emote_point', 'emote_rude',
    'emote_salute', 'emote_sit', 'emote_sleep', 'emote_smell',
    'emote_taunt', 'emote_threaten', 'emote_wait', 'emote_wave', 'emote_whistle',
]
EMOTE_PAGE_SPECS = [
    ('Emote2', '表情2', 'EMO2', EMOTE_ACTIONS[13:26], 'Emote3'),
    ('Emote3', '表情3', 'EMO3', EMOTE_ACTIONS[26:34], 'Social'),
    ('Emote4', '表情4', 'EMO4', [], 'On Foot'),
]
SOCIAL_PAGES = ['Social', 'Emote2', 'Emote3', 'Emote4']
ARM_TIMEOUT = 4.0
STALE_FRAME_SECONDS = 5.0
STALE_EVENT_SECONDS = 0.5
VEHICLE_PAGES = {'Flight', 'Ship', 'Mining', 'Salvage', 'Scanning'}

ANN_STATE_CN = {
    0: ('无数据', DIM), 1: ('正常', MINT), 2: ('关闭', DIM),
    3: ('轻闪', GOLD), 4: ('轻亮', GOLD), 5: ('重闪', RED), 6: ('重亮', RED),
}
MASTER_CN = {0: '—', 1: '导航', 2: '战斗', 3: '隐身'}
GEAR_CN = {0: '—', 1: '已收起', 2: '放下中', 3: '已放下', 4: '收起中'}
QUANTUM_CN = {0: '—', 1: '已关闭', 2: '待机', 3: '对准中', 4: '跃迁中', 5: '冷却中'}
LOCO_CN = {0: '—', 1: '步行', 2: '舱外', 3: '就座'}
OPERATOR_CN = {
    0: '—', 1: '未激活', 2: '飞行', 3: '战斗', 4: '炮塔', 5: '导弹',
    6: '扫描', 7: '采矿', 8: '量子导航', 9: '加油', 11: '回收',
}


def load_layout():
    with open(MK2_TOML, 'rb') as f:
        data = tomllib.load(f)
    pages, order = {}, []
    for page in data.get('page', []):
        name = page['name']
        order.append(name)
        cells = {k: None for k in range(1, 16)}
        for entry in page.get('key', []):
            x, y = (int(v) for v in entry['at'].split(','))
            if not (0 <= x < 5 and 0 <= y < 3):
                raise ValueError(f'{name}: bad at {entry["at"]}')
            key = y * 5 + x + 1
            if cells[key] is not None:
                raise ValueError(f'{name}: duplicate at {entry["at"]}')
            cell = dict(entry)
            cell.setdefault('settings', {})
            cells[key] = cell
        pages[name] = {'name': name, 'label': page.get('label', ''), 'cells': cells}
    if order != EXPECTED_ORDER:
        raise ValueError(f'unexpected page order: {order}')
    return pages, order


PAGES, ORDER = load_layout()
MENU_ORDER = ORDER
ALL_PAGES = ORDER + [name for name, _cn, _label, _acts, _target in EMOTE_PAGE_SPECS]
for _name, _cn, _label, _acts, _target in EMOTE_PAGE_SPECS:
    PAGE_CN[_name] = _cn
    _cells = {k: None for k in range(1, 16)}
    for _i, _act in enumerate(_acts, 1):
        _x, _y = (_i - 1) % 5, (_i - 1) // 5
        _cells[_i] = {'at': f'{_x},{_y}', 'kind': 'trigger',
                      'game_action': _act, 'settings': {}}
    _cells[14] = {'at': '3,2', 'kind': 'page', 'target': _target, 'settings': {}}
    _cells[15] = {'at': '4,2', 'kind': 'status', 'settings': {}}
    PAGES[_name] = {'name': _name, 'label': _label, 'cells': _cells}

# Social integration phase: three Social pages share fixed keys 12-15:
# 12 left cycle 1->3->2->1, 13 right cycle 1->2->3->1, 14 人物 -> On Foot,
# 15 游戏中 dynamic status/menu. Only keys 1-11 may carry emote bindings.
_e3 = PAGES['Emote3']['cells']
_e3[9] = {'at': '3,1', 'kind': 'trigger', 'game_action': 'emote_come', 'settings': {}}
_e3[10] = {'at': '4,1', 'kind': 'trigger', 'game_action': 'emote_cry', 'settings': {}}
_e3[11] = {'at': '0,2', 'kind': 'trigger', 'game_action': 'emote_rude', 'settings': {}}
_e4 = PAGES['Emote4']['cells']
_e4[1] = {'at': '0,0', 'kind': 'trigger', 'game_action': 'emote_salute', 'settings': {}}
for _pn in SOCIAL_PAGES:
    _c = PAGES[_pn]['cells']
    _c[12] = {'at': '1,2', 'kind': 'page_cycle', 'direction': 'left', 'settings': {}}
    _c[13] = {'at': '2,2', 'kind': 'page_cycle', 'direction': 'right', 'settings': {}}
    _c[14] = {'at': '3,2', 'kind': 'page', 'target': 'On Foot',
              'fixed_nav': '人物', 'settings': {}}
    _c[15] = {'at': '4,2', 'kind': 'status', 'settings': {}}


def page_cn(name):
    return PAGE_CN.get(name, name)


def is_emote_action(action):
    return isinstance(action, str) and action.startswith('emote_')


def emote_action(page, key):
    p = PAGES.get(page)
    if not p:
        return None
    cell = p['cells'].get(key)
    if cell is None or cell_kind(cell) != 'trigger':
        return None
    act = cell.get('game_action', '')
    return act if is_emote_action(act) else None


def cell_kind(cell):
    if cell is None:
        return 'empty'
    if 'kind' in cell:
        return cell['kind']
    if 'action' in cell:
        return 'special'
    return 'unknown'


def cell_label(cell):
    """Return (Chinese label, badge) for a cell."""
    kind = cell_kind(cell)
    if kind == 'gauge':
        return GAUGE_LABELS.get(cell['field'], (cell['field'], '值'))
    if kind == 'annunciator':
        return ANN_LABELS.get(cell['field'], (cell['field'], '警'))
    if kind == 'state-toggle':
        return TOGGLE_LABELS.get(cell['field'], (cell['field'], '开'))
    if kind == 'special':
        return SPECIAL_LABELS.get(cell['action'], (cell['action'], '键'))
    if kind == 'trigger':
        return ACTION_LABELS.get(cell.get('game_action', ''), ('动作', '动'))
    if kind == 'page':
        return ('翻页', '页')
    if kind == 'page_cycle':
        return ('翻页', '页')
    if kind == 'status':
        return ('状态', '态')
    return ('', '')


def is_danger(cell):
    return cell_kind(cell) == 'trigger' and cell.get('game_action') in DANGEROUS_ACTIONS


def cell_old_icon(cell):
    kind = cell_kind(cell)
    if kind == 'gauge':
        return OLD_FIELD_ICONS.get(cell.get('field'))
    if kind == 'state-toggle':
        return OLD_FIELD_ICONS.get(cell.get('field'))
    if kind == 'special':
        return OLD_SPECIAL_ICONS.get(cell.get('action'))
    if kind == 'trigger':
        return OLD_TRIGGER_ICONS.get(cell.get('game_action'))
    return None


def required_actions():
    out = set()
    for page in PAGES.values():
        for cell in page['cells'].values():
            if cell is None:
                continue
            kind = cell_kind(cell)
            if kind == 'trigger':
                out.add(cell['game_action'])
            elif kind == 'state-toggle':
                if cell['field'] == 'ifcs_coupled':
                    out.update(COUPLING_COMMAND.values())
                    continue
                out.add(TOGGLE_ACTION[cell['field']])
                if cell['field'] == 'doors_lock':
                    out.update(('v_lock_all_doors', 'v_unlock_all_doors'))
            elif kind == 'special':
                if cell['action'] == 'master-mode':
                    out.update(('v_master_mode_set_nav', 'v_master_mode_set_scm'))
                elif cell['action'] == 'quantum-drive':
                    out.add('v_toggle_qdrive_engagement')
                elif cell['action'] == 'operator-mode':
                    out.add('v_operator_mode_cycle_forward')
    return out


def toggle_action_for(field, frame, actions):
    """Resolve a state-toggle action using the live whitelist when needed."""
    if field == 'ifcs_coupled':
        flight = _flight(_motor(frame))
        if flight is None or not flight.HasField('settings') or not flight.settings.HasField(field):
            return None
        wanted = COUPLING_COMMAND[bool(flight.settings.ifcs_coupled.active)]
        return wanted if actions and wanted in actions else None
    if field == 'doors_lock':
        exists, text, _color, _can_fire, _reason = toggle_info(field, frame)
        if not exists:
            return None
        # DoorLockState: LOCKED is 2, UNLOCKED is 1. Prefer the explicit
        # action the game currently advertises; fall back to the toggle action.
        wanted = 'v_unlock_all_doors' if text == '已锁' else 'v_lock_all_doors'
        candidates = (wanted, 'v_toggle_all_doorlocks')
        for act in candidates:
            if act in actions:
                return act
        return None
    return TOGGLE_ACTION.get(field)


def _motor(resp):
    return resp.vehicle.state if resp.HasField('vehicle') and resp.vehicle.HasField('state') else None


def _flight(v):
    return v.flight if v is not None and v.HasField('flight') else None


def _inst(v):
    f = _flight(v)
    return f.instruments if f is not None and f.HasField('instruments') else None


def _actor(resp):
    return resp.actor if resp.HasField('actor') else None


def _pct(ratio):
    try:
        f = float(ratio)
        if not isfinite(f):
            return None
        return max(0.0, min(100.0, f * 100.0))
    except Exception:
        return None


# Mirror the MFD palette. Round once per displayed percent to limit device refreshes.
_RESERVES = ((0,255,64,83),(30,255,87,87),(50,255,163,73),
             (80,255,222,93),(90,100,241,202),(100,100,241,202))


def reserve_color(p):
    if p is None or not isfinite(p):
        return DIM
    p = min(100,max(0,round(p)))
    for a,b in zip(_RESERVES,_RESERVES[1:]):
        if p<=b[0]:
            t=(p-a[0])/(b[0]-a[0])
            return '#' + ''.join(f'{int(x+(y-x)*t+.5):02x}' for x,y in zip(a[1:],b[1:]))
    return DIM


def heart_color(bpm):
    if not isfinite(bpm) or not 0<=bpm<=400:
        return DIM
    hr=round(bpm)
    if hr==0 or hr>=160:return '#ff5764'
    if hr<=60:return '#61baff'
    if hr<100:return '#64f1ca'
    if hr<130:return '#ffde5d'
    return '#ffa349'


def _gauge_pct(g):
    try:
        cur = float(g.current)
        mx = float(g.max)
    except Exception:
        return None
    if not (isfinite(cur) and isfinite(mx)) or mx <= 0:
        if isfinite(cur):
            return max(0.0, min(100.0, cur * 100.0 if cur <= 1 else cur))
        return None
    return max(0.0, min(100.0, cur / mx * 100.0))


def gauge_value(field, frame):
    """Return (value, sub, color, level) or None when telemetry is absent."""
    v = _motor(frame)
    inst = _inst(v)
    actor = _actor(frame)
    if field == 'speed':
        if inst is None or not isfinite(inst.speed):
            return None
        return f'{inst.speed:.0f}', '米/秒', CYAN, None
    if field == 'shields':
        if v is None or not v.HasField('shields'):
            return None
        p = _pct(v.shields.level)
        if p is None:
            return None
        return f'{p:.0f}%', '', reserve_color(p), p
    if field == 'hull':
        if v is None or not v.HasField('health'):
            return None
        p = _pct(v.health)
        if p is None:
            return None
        return f'{p:.0f}%', '', reserve_color(p), p
    if field == 'h2_fuel':
        if inst is None:
            return None
        p = _pct(inst.hydrogen_fuel)
        if p is None:
            return None
        return f'{p:.0f}%', '', reserve_color(p), p
    if field == 'qt_fuel':
        if inst is None or not inst.HasField('quantum_fuel'):
            return None
        p = _pct(inst.quantum_fuel)
        if p is None:
            return None
        return f'{p:.0f}%', '', reserve_color(p), p
    if field == 'health':
        if actor is None or not actor.HasField('vitals') or not actor.vitals.HasField('health'):
            return None
        p = _gauge_pct(actor.vitals.health)
        if p is None:
            return None
        return f'{p:.0f}%', '', reserve_color(p), p
    if field == 'heart_rate':
        if actor is None or not actor.HasField('vitals'):
            return None
        hr = float(actor.vitals.heart_rate)
        if not isfinite(hr):
            return None
        return f'{hr:.0f}', '次/分', heart_color(hr), None
    if field == 'oxygen':
        if actor is None or not actor.HasField('vitals') or not actor.vitals.HasField('oxygen'):
            return None
        p = _gauge_pct(actor.vitals.oxygen)
        if p is None:
            return None
        return f'{p:.0f}%', '', reserve_color(p), p
    if field == 'breathable':
        if actor is None or not actor.HasField('environment'):
            return None
        if actor.environment.breathable_atmosphere:
            return '可呼吸', '', MINT, None
        return '危险', '', RED, None
    if field == 'ambient_radiation':
        if actor is None or not actor.HasField('environment'):
            return None
        r = float(actor.environment.ambient_radiation_rate)
        if not isfinite(r):
            return None
        return f'{r:.2f}', '辐射', (GOLD if r > 0.5 else CYAN), None
    if field == 'locomotion':
        if actor is None or not actor.HasField('state'):
            return None
        mode = int(actor.state.locomotion)
        if mode not in LOCO_CN or mode == 0:
            return None
        return LOCO_CN[mode], '', CYAN, None
    return None


def annunciator_value(field, frame):
    v = _motor(frame)
    if v is None or not v.HasField('annunciators'):
        return None
    attr = field.replace('ann_', '')
    try:
        val = int(getattr(v.annunciators, attr))
    except Exception:
        return None
    if field in ALLOCATION_FIELDS and val in (3, 4):
        return '查配电', CYAN, '提示'
    if val not in ANN_STATE_CN:
        return None
    return (*ANN_STATE_CN[val], '告警' if val >= 3 else '只读')


def ship_power(power):
    """Seat power estimate. The reactor can stay on in a dark cockpit."""
    if power is None:
        return None
    if not power.powerplants:
        return '已关'
    # On the F8C cooling and life support remain live even before startup.
    # Some ships have no gravity generator, and engines can be cut separately.
    if any((power.engines, power.weapons, power.sensors,
            power.shield_generators, power.shield_emitters)):
        return '已启动'
    return '待机'


def toggle_info(field, frame):
    """Return (exists, text, color, can_fire, reason)."""
    v = _motor(frame)
    flight = _flight(v)
    if v is None:
        return (False, '无数据', DIM, False, 'no_data')
    if field in ('pwr_shields', 'pwr_engines', 'pwr_weapons'):
        if not v.HasField('power'):
            return (False, '无数据', DIM, False, 'no_data')
        attr = {'pwr_shields': 'shield_generators', 'pwr_engines': 'engines',
                'pwr_weapons': 'weapons'}[field]
        on = bool(getattr(v.power, attr))
        return (True, '已开' if on else '已关', MINT if on else DIM, True, 'toggle')
    if field == 'lights':
        on = bool(v.lights_enabled)
        return (True, '已开' if on else '已关', GOLD if on else DIM, True, 'toggle')
    if field in ('doors_open', 'doors_lock'):
        if not v.HasField('doors'):
            return (False, '无数据', DIM, False, 'no_data')
        if field == 'doors_open':
            state = int(v.doors.open_state)
            if state == 1:
                return (True, '已开', GOLD, True, 'toggle')
            if state == 2:
                return (True, '已关', DIM, True, 'toggle')
            return (False, '无数据', DIM, False, 'no_data')
        state = int(v.doors.lock_state)
        if state == 1:
            return (True, '未锁', GOLD, True, 'toggle')
        if state == 2:
            return (True, '已锁', MINT, True, 'toggle')
        return (False, '无数据', DIM, False, 'no_data')
    if field == 'gear':
        if flight is None or not flight.HasField('state') or not flight.state.HasField('gear'):
            return (False, '无数据', DIM, False, 'no_data')
        g = int(flight.state.gear)
        if g not in GEAR_CN or g == 0:
            return (False, '无数据', DIM, False, 'no_data')
        text = GEAR_CN[g]
        color = {1: DIM, 2: GOLD, 3: MINT, 4: GOLD}.get(g, DIM)
        if g in (2, 4):
            return (True, text, color, False, 'transient')
        return (True, text, color, True, 'toggle')
    if field == 'ifcs_coupled':
        if flight is None or not flight.HasField('settings') or not flight.settings.HasField('ifcs_coupled'):
            return (False, '无数据', DIM, False, 'no_data')
        av = flight.settings.ifcs_coupled
        if not av.enabled:
            # This flag follows active on a live ship. After OFF, both are
            # false even though ON is accepted. Only permit that one recovery
            # with a live, powered pilot seat and a settled master mode.
            actor = _actor(frame)
            restore = (not av.active and actor is not None and actor.HasField('state')
                       and actor.state.locomotion == 3 and actor.state.crew_role == 1
                       and v.power.engines and v.master_mode.spooled)
            if not restore:
                return (True, '已耦合' if av.active else '已解耦', DIM, False, 'unavailable')
        if av.active:
            return (True, '已耦合', MINT, True, 'toggle')
        return (True, '已解耦', GOLD, True, 'toggle')
    return (False, '无数据', DIM, False, 'no_data')


def cell_action(cell, frame, actions=None):
    """Return (action, can_fire, reason) for a non-danger cell."""
    kind = cell_kind(cell)
    if kind == 'trigger':
        return cell.get('game_action'), True, 'trigger'
    if kind == 'state-toggle':
        act = toggle_action_for(cell['field'], frame, actions or set())
        if not act:
            exists, _text, _color, _can_fire, _reason = toggle_info(cell['field'], frame)
            return None, False, 'no_data' if not exists else 'unsupported'
        exists, _text, _color, can_fire, reason = toggle_info(cell['field'], frame)
        if not exists:
            return None, False, 'no_data'
        if not can_fire:
            return act, False, reason
        return act, True, 'toggle'
    if kind == 'special':
        name = cell.get('action')
        if name in ('boost', 'pilot', 'mission'):
            return None, False, 'readonly'
        v = _motor(frame)
        if name == 'master-mode':
            if v is None or not v.HasField('master_mode'):
                return None, False, 'no_data'
            mode = int(v.master_mode.mode)
            if mode == 1:
                return 'v_master_mode_set_scm', True, 'special'
            if mode in (2, 3):
                return 'v_master_mode_set_nav', True, 'special'
            return None, False, 'no_data'
        if name == 'quantum-drive':
            if v is None or not v.HasField('quantum_travel'):
                return None, False, 'no_data'
            return 'v_toggle_qdrive_engagement', True, 'special'
        if name == 'operator-mode':
            actor = _actor(frame)
            if actor is None or not actor.HasField('state') or int(actor.state.operator_mode) == 0:
                return None, False, 'no_data'
            return 'v_operator_mode_cycle_forward', True, 'special'
        return None, False, 'readonly'
    return None, False, 'readonly'


def empty_visual():
    return {'kind': 'empty', 'empty': True, 'label': '', 'value': '', 'sub': '',
            'color': DIM, 'level': None, 'badge': '', 'locked': False, 'armed': False,
            'current': False, 'icon': None}


def make_visual(kind, label, value, sub='', color=WHITE, level=None, badge='',
                locked=False, armed=False, current=False, icon=None):
    return {'kind': kind, 'empty': False, 'label': label, 'value': value, 'sub': sub,
            'color': color, 'level': level, 'badge': badge, 'locked': locked,
            'armed': armed, 'current': current, 'icon': icon}


def _label_of(cell):
    return cell_label(cell)


def _cycle_visual(cell, page_name):
    left = cell.get('direction') == 'left'
    idx = (SOCIAL_PAGES.index(page_name) + 1) if page_name in SOCIAL_PAGES else 1
    return make_visual('nav', '左翻页' if left else '右翻页', '←' if left else '→',
                       f'{idx}/{len(SOCIAL_PAGES)}', CYAN, badge='')


def _page_visual(cell):
    if cell.get('fixed_nav'):
        label = str(cell['fixed_nav'])
        return make_visual('nav', label, label, '短按前往', PAGE_COLOR, badge='')
    target = cell.get('target', '')
    return make_visual('page', '翻页', '→' + page_cn(target), '短按', PAGE_COLOR,
                       badge='页')


def _status_visual(status, frame, fresh):
    if status != 'CONNECTED':
        value = WAIT_VALUE.get(status, '未连接')
        color = WAIT_COLOR.get(status, DIM)
        return make_visual('status', '状态', value, '按一下选页', color, badge='态')
    if not fresh or frame is None:
        return make_visual('status', '状态', '数据过期', '按一下选页', GOLD, badge='态')
    st = int(frame.game.state) if frame.HasField('game') else 0
    value = GAME_STATE_CN.get(st, '游戏中')
    if frame.HasField('game') and frame.game.menu_open:
        value = '暂停菜单'
    return make_visual('status', '状态', value, '按一下选页', MINT, badge='态')


def _special_visual(cell, frame, actions):
    name = cell.get('action')
    label, badge = SPECIAL_LABELS.get(name, (name or '动作', '键'))
    allowed = lambda a: bool(actions) and a in actions
    v = _motor(frame)
    if name == 'boost':
        inst = _inst(v)
        if inst is None or not inst.HasField('boost'):
            return make_visual('special', label, '无数据', '', DIM, badge=badge)
        b = inst.boost
        if b.engaged:
            p = _pct(b.output)
            text, sub = (f'{p:.0f}%' if p is not None else '—'), '输出'
        else:
            p = _pct(b.reserves)
            text, sub = (f'{p:.0f}%' if p is not None else '—'), '余量'
        color = RED if b.critical else (CYAN if b.engaged else reserve_color(p))
        return make_visual('special', label, text, sub, color, level=p, badge=badge)
    if name == 'master-mode':
        if v is None or not v.HasField('master_mode'):
            return make_visual('special', label, '无数据', '', DIM, badge=badge)
        mm = v.master_mode
        mode = int(mm.mode)
        text = MASTER_CN.get(mode, '—')
        if mode == 1:
            act = 'v_master_mode_set_scm'
        elif mode in (2, 3):
            act = 'v_master_mode_set_nav'
        else:
            act = None
        if not mm.spooled:
            sub, color = '切换中', GOLD
        elif act is None:
            sub, color = '', DIM
        elif not allowed(act):
            sub, color = '不支持', DIM
        else:
            sub, color = '短按切换', CYAN
        return make_visual('special', label, text, sub, color, badge=badge)
    if name == 'quantum-drive':
        if v is None or not v.HasField('quantum_travel'):
            return make_visual('special', label, '无数据', '', DIM, badge=badge)
        act = 'v_toggle_qdrive_engagement'
        text = QUANTUM_CN.get(int(v.quantum_travel.state), '—')
        sub, color = ('短按', VIOLET) if allowed(act) else ('不支持', DIM)
        return make_visual('special', label, text, sub, color, badge=badge)
    if name == 'operator-mode':
        actor = _actor(frame)
        if actor is None or not actor.HasField('state'):
            return make_visual('special', label, '无数据', '', DIM, badge=badge)
        mode = int(actor.state.operator_mode)
        if mode == 0:
            return make_visual('special', label, '无数据', '', DIM, badge=badge)
        text = OPERATOR_CN.get(mode, '—')
        act = 'v_operator_mode_cycle_forward'
        sub, color = ('短按', CYAN) if allowed(act) else ('不支持', DIM)
        return make_visual('special', label, text, sub, color, badge=badge)
    if name == 'pilot':
        actor = _actor(frame)
        if actor is None or not actor.HasField('state'):
            return make_visual('special', label, '无数据', '', DIM, badge=badge)
        st = actor.state
        crime = int(st.crime_stat)
        name_text = st.player_name.strip() if st.player_name else ''
        if crime > 0:
            text, color = f'通缉{crime}', RED
        elif name_text:
            text, color = (name_text[:4] + '…' if len(name_text) > 5 else name_text), MINT
        else:
            text, color = '无通缉', MINT
        return make_visual('special', label, text, '只读', color, badge=badge)
    if name == 'mission':
        actor = _actor(frame)
        if actor is None or not actor.HasField('state'):
            return make_visual('special', label, '无数据', '', DIM, badge=badge)
        st = actor.state
        if not st.HasField('tracked_contract'):
            return make_visual('special', label, '无任务', '只读', DIM, badge=badge)
        if not st.tracked_contract.HasField('details'):
            return make_visual('special', label, '同步中', '只读', DIM, badge=badge)
        d = st.tracked_contract.details
        total = int(d.objectives_total)
        done = int(d.objectives_completed)
        title = (d.title or '').strip()
        if total > 0:
            text = f'{done}/{total}'
            sub = '只读'
        else:
            text = (title[:4] + '…' if len(title) > 5 else title) or '已追踪'
            sub = '只读'
        return make_visual('special', label, text, sub, CYAN, badge=badge)
    return make_visual('special', label, '无数据', '', DIM, badge=badge)


def build_cell_visual(cell, frame, actions, danger_armed=False, hold_active=False):
    """Visual for a connected, fresh frame."""
    kind = cell_kind(cell)
    label, badge = _label_of(cell)
    if kind == 'page':
        return _page_visual(cell)
    if kind == 'status':
        return _status_visual('CONNECTED', frame, True)
    if kind == 'trigger':
        act = cell.get('game_action', '')
        allowed = bool(actions) and act in actions
        if act in DANGEROUS_ACTIONS:
            if not allowed:
                return make_visual('danger', label, '已锁', '不支持', DIM,
                                   locked=True, badge='锁')
            if danger_armed:
                return make_visual('danger', label, '确认?', '再按一次', GOLD,
                                   locked=True, armed=True, badge='!')
            return make_visual('danger', label, '已锁', '按一下确认', RED,
                               locked=True, badge='锁')
        if not allowed:
            return make_visual('trigger', label, '不支持', '未开放', DIM, badge=badge)
        if cell.get('settings', {}).get('press_hold') == 'held':
            if hold_active:
                return make_visual('trigger', label, '按住中', '松开发送', GOLD, badge=badge)
            return make_visual('trigger', label, '就绪', '按住', GREEN, badge=badge)
        return make_visual('trigger', label, '就绪', '短按', GREEN, badge=badge)
    if kind == 'gauge':
        got = gauge_value(cell['field'], frame)
        if got is None:
            return make_visual('gauge', label, '无数据', '', DIM, badge=badge)
        value, sub, color, level = got
        return make_visual('gauge', label, value, sub, color, level=level, badge=badge)
    if kind == 'annunciator':
        got = annunciator_value(cell['field'], frame)
        if got is None:
            return make_visual('annunciator', label, '无数据', '', DIM, badge=badge)
        text, color, sub = got
        return make_visual('annunciator', label, text, sub, color, badge=badge)
    if kind == 'state-toggle':
        exists, text, color, can_fire, reason = toggle_info(cell['field'], frame)
        act = toggle_action_for(cell['field'], frame, actions)
        allowed = bool(act and actions and act in actions)
        if not exists:
            return make_visual('toggle', label, '无数据', '' if allowed else '不支持',
                               DIM, badge=badge)
        if not can_fire:
            sub = '切换中' if reason == 'transient' else ('不可用' if reason == 'unavailable' else '不支持')
            return make_visual('toggle', label, text, sub,
                               GOLD if reason == 'transient' else DIM, badge=badge)
        sub = '短按' if allowed else '不支持'
        return make_visual('toggle', label, text, sub,
                           color if allowed else DIM, badge=badge)
    if kind == 'special':
        return _special_visual(cell, frame, actions)
    return empty_visual()


def menu_visuals(current_page):
    vals = {}
    highlight = 'Social' if current_page in SOCIAL_PAGES else current_page
    for i, name in enumerate(MENU_ORDER, 1):
        is_cur = name == highlight
        vals[i] = make_visual(
            'menu', f'选页{i}', page_cn(name), '当前页' if is_cur else '短按',
            GOLD if is_cur else PAGE_COLOR, badge=str(i), current=is_cur)
    for i in range(len(MENU_ORDER) + 1, 15):
        vals[i] = empty_visual()
    vals[15] = make_visual('menu', '选页', '关闭', '返回', BLUE, badge='返')
    return vals


def event_is_stale(press_epoch, current_epoch, event_time, now,
                   max_age=STALE_EVENT_SECONDS):
    return press_epoch != current_epoch or (now - event_time) > max_age


def feedback_from_status(status_name):
    """Map TriggerGameActionStatus to a short Chinese receipt (never guess success)."""
    key = str(status_name)
    prefix = 'TRIGGER_GAME_ACTION_STATUS_'
    if key.startswith(prefix):
        key = key[len(prefix):]
    return {
        'OK': '已发送', 'UNKNOWN_ACTION': '不支持', 'MAP_INACTIVE': '不可用',
        'RATE_LIMITED': '冷却中', 'FAILED': '失败', 'HOLD_NOT_ALLOWED': '不支持',
        'FILTERED': '不可用', 'UNSPECIFIED': '未确认',
    }.get(key, '失败')


def feedback_from_rpc_code(code_name):
    return {
        'UNAUTHENTICATED': '未授权', 'UNAVAILABLE': '未连接',
        'RESOURCE_EXHAUSTED': '冷却中', 'DEADLINE_EXCEEDED': '超时',
    }.get(str(code_name), '失败')


class PanelState:
    """Pure state machine for pages, menu, dangerous confirmation and actions."""
    def __init__(self):
        self.page = DEFAULT_PAGE
        self.menu_open = False
        self.epoch = 0
        self.armed = None
        self.armed_at = 0.0
        self.pending_hold = None
        self.feedback = {}
        self.feedback_seq = 0

    def _bump(self):
        self.epoch += 1

    def _clear_armed(self):
        self.armed = None
        self.armed_at = 0.0

    def _clear_pending(self):
        self.pending_hold = None

    def set_feedback(self, page, key, text, now, ttl=1.5):
        """Store a short RPC/local receipt for one key and bump the visual sequence."""
        self.feedback_seq += 1
        self.feedback[(page, key)] = {
            'text': str(text or '失败')[:12],
            'expires': now + ttl,
            'seq': self.feedback_seq,
        }

    def _prune_feedback(self, now):
        for k in [k for k, v in self.feedback.items() if now >= v.get('expires', 0)]:
            self.feedback.pop(k, None)

    def _set_page(self, target):
        if target not in PAGES:
            return False
        self.page = target
        self.menu_open = False
        self._clear_armed()
        self._clear_pending()
        self.feedback.clear()
        self._bump()
        return True

    def _allowed(self, action, connected, fresh, actions):
        return bool(action) and connected and fresh and bool(actions) and action in actions

    def _armed_valid(self, now, connected, fresh, actions, frame):
        if not self.armed:
            return False
        if not (connected and fresh and frame is not None):
            self._clear_armed()
            return False
        if now - self.armed_at > ARM_TIMEOUT:
            self._clear_armed()
            return False
        if self.armed.get('page') != self.page:
            self._clear_armed()
            return False
        if not self._allowed(self.armed.get('action'), connected, fresh, actions):
            self._clear_armed()
            return False
        return True

    def press(self, key, now, *, connected, fresh, actions, frame):
        """Handle a physical press. Return (whitelist action or None, reason)."""
        if not isinstance(key, int) or not (1 <= key <= 15):
            return None, 'invalid'
        if self.menu_open:
            self._clear_pending()
            if key == 15:
                self.menu_open = False
                self._clear_armed()
                self._bump()
                return None, 'menu_close'
            if 1 <= key <= len(MENU_ORDER):
                self._set_page(MENU_ORDER[key - 1])
                return None, 'menu_page'
            return None, 'menu_ignore'
        if key == 15:
            self._clear_pending()
            self.menu_open = True
            self._clear_armed()
            self._bump()
            return None, 'menu_open'
        cell = PAGES[self.page]['cells'].get(key)
        if cell is None:
            self._clear_pending()
            self._clear_armed()
            return None, 'empty'
        kind = cell_kind(cell)
        if kind == 'page_cycle':
            direction = cell.get('direction')
            if self.page in SOCIAL_PAGES:
                idx = SOCIAL_PAGES.index(self.page)
                target = SOCIAL_PAGES[
                    (idx - 1 if direction == 'left' else idx + 1) % len(SOCIAL_PAGES)]
                self._set_page(target)
            return None, 'page'
        if kind == 'page':
            target = cell.get('target')
            self._set_page(target)
            return None, 'page'
        if kind == 'status':
            self._clear_pending()
            self._clear_armed()
            return None, 'status'

        action, can_fire, reason = cell_action(cell, frame, actions)
        if kind == 'trigger' and cell.get('game_action') in DANGEROUS_ACTIONS:
            self._clear_pending()
            allowed = self._allowed(action, connected, fresh, actions) and can_fire
            if not allowed:
                self._clear_armed()
                return None, ('unsupported' if connected and fresh else 'offline')
            if (self.armed and self.armed.get('key') == key
                    and self.armed.get('page') == self.page
                    and (now - self.armed_at) <= ARM_TIMEOUT):
                self._clear_armed()
                return action, 'danger_confirm'
            self.armed = {'key': key, 'page': self.page, 'action': action}
            self.armed_at = now
            return None, 'armed'

        held_trigger = (kind == 'trigger'
                        and cell.get('settings', {}).get('press_hold') == 'held')
        self._clear_pending()
        self._clear_armed()
        if not can_fire:
            return None, reason
        if not self._allowed(action, connected, fresh, actions):
            return None, 'unsupported' if connected and fresh else 'offline'
        if held_trigger:
            self.pending_hold = {
                'key': key, 'page': self.page, 'action': action,
                'epoch': self.epoch, 'started': now,
            }
            return None, 'hold_pending'
        return action, reason

    def release(self, key, now, press_epoch, started, *, connected, fresh,
                actions, frame):
        """Finish a physical hold. Return (action or None, reason, hold_ms or None)."""
        ph = self.pending_hold
        if not ph:
            return None, 'no_pending', None
        if ph.get('key') != key:
            self._clear_pending()
            return None, 'hold_mismatch', None
        self._clear_pending()
        if (press_epoch != ph.get('epoch') or ph.get('epoch') != self.epoch
                or ph.get('page') != self.page):
            return None, 'hold_cancelled', None
        if not self._allowed(ph.get('action'), connected, fresh, actions):
            return None, 'hold_cancelled', None
        if ph.get('page') in VEHICLE_PAGES and (
                frame is None or not frame.HasField('vehicle')):
            return None, 'hold_cancelled', None
        ms = max(1, min(10000, int(round((now - started) * 1000))))
        return ph.get('action'), 'hold_release', ms

    def view(self, status, frame, fresh, actions, now):
        """Return visuals for logical keys 1..15."""
        if self.menu_open:
            self._clear_pending()
            return menu_visuals(self.page)
        self._prune_feedback(now)
        connected = status == 'CONNECTED'
        armed_ok = self._armed_valid(now, connected, fresh, actions, frame)
        if self.pending_hold and (
                not connected or not fresh or frame is None
                or self.pending_hold.get('page') != self.page):
            self._clear_pending()
        vals = {}
        for key in range(1, 16):
            cell = PAGES[self.page]['cells'].get(key)
            if cell is None:
                vals[key] = empty_visual()
                continue
            kind = cell_kind(cell)
            if kind == 'page_cycle':
                vals[key] = _cycle_visual(cell, self.page)
                continue
            if kind == 'page':
                vals[key] = _page_visual(cell)
                continue
            if kind == 'status':
                vals[key] = _status_visual(status, frame, fresh)
                continue
            label, badge = _label_of(cell)
            if not connected:
                if is_danger(cell):
                    vis = make_visual('danger', label, '已锁', '离线', DIM,
                                      locked=True, badge='锁')
                else:
                    vis = make_visual('wait', label,
                                      WAIT_VALUE.get(status, '未连接'), '等待',
                                      WAIT_COLOR.get(status, DIM), badge=badge)
                    vis['icon'] = cell_old_icon(cell)
                vals[key] = vis
                continue
            if not fresh or frame is None:
                if is_danger(cell):
                    vis = make_visual('danger', label, '已锁', '数据过期', DIM,
                                      locked=True, badge='锁')
                else:
                    vis = make_visual('wait', label, '数据过期', '等待', GOLD,
                                      badge=badge)
                    vis['icon'] = cell_old_icon(cell)
                vals[key] = vis
                continue
            danger_armed = bool(armed_ok and self.armed and self.armed.get('key') == key)
            hold_active = bool(self.pending_hold and self.pending_hold.get('key') == key)
            vis = build_cell_visual(
                cell, frame, actions, danger_armed=danger_armed,
                hold_active=hold_active)
            if not is_danger(cell):
                vis['icon'] = cell_old_icon(cell)
            vals[key] = vis
        for key in range(1, 16):
            act = emote_action(self.page, key)
            if not act:
                continue
            vis = vals[key]
            vis['emote'] = act
            vis['enabled'] = bool(connected and fresh and actions and act in actions)
            fb = self.feedback.get((self.page, key))
            if fb and now < fb.get('expires', 0):
                vis['feedback'] = fb['text']
                vis['feedback_seq'] = fb['seq']
            else:
                vis['feedback'] = ''
                vis['feedback_seq'] = 0
        return vals
