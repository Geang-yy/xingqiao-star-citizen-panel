"""Private character state from the local player's own Game.log events.

Only normalized state leaves this module: no player names, account numbers or
entity ids are included in public()/store/log payloads.
"""
import re
from collections import deque
from datetime import datetime

from outfit import describe


PARTS = ('head', 'torso', 'leftArm', 'rightArm', 'leftLeg', 'rightLeg')
PART_ZH = {'head': '头部', 'torso': '躯干', 'leftArm': '左臂', 'rightArm': '右臂',
           'leftLeg': '左腿', 'rightLeg': '右腿'}
PART_ALIASES = {
    '头部': 'head', '头': 'head', '头部伤势': 'head',
    '躯干': 'torso', '身体': 'torso', '胸部': 'torso', '胸': 'torso', '腹部': 'torso',
    '左臂': 'leftArm', '左上臂': 'leftArm', '左前臂': 'leftArm', '左上肢': 'leftArm', '左手臂': 'leftArm',
    '右臂': 'rightArm', '右上臂': 'rightArm', '右前臂': 'rightArm', '右上肢': 'rightArm', '右手臂': 'rightArm',
    '左腿': 'leftLeg', '左大腿': 'leftLeg', '左小腿': 'leftLeg', '左下肢': 'leftLeg',
    '右腿': 'rightLeg', '右大腿': 'rightLeg', '右小腿': 'rightLeg', '右下肢': 'rightLeg',
}
# "检测到轻度伤势 - 左臂 - 需要接受 3 级治疗".  Severity and treatment level
# are deliberately separate fields; "3 级治疗" is not "三级伤".
INJURY = re.compile(r'检测到\s*(?P<severity>[^\s\-—－]{1,10}?)\s*伤势\s*[-—－]\s*(?P<part>[^\-—－]{1,20}?)\s*[-—－]\s*需要接受\s*(?P<level>\d{1,2})\s*级治疗')
ADDED = re.compile(r'^Added notification "(?P<message>[^"\r\n]{1,240})" \[(?P<id>\d+)\] to queue\.')
SURGERY = re.compile(r'^Actor:\s*(?P<actor>[^\s(]+)\s+\(Non-Authoritative CLIENT:\s*(?P<client>[^)]+)\)\s*\|.*?->\s*Perform surgery event\s+(?P<result>\w+),\s*med bed name:\s*(?P<bed>[^,]+),\s*vehicle name:\s*(?P<vehicle>[^,]+),\s*head:\s*(?P<head>true|false)\s+torso:\s*(?P<torso>true|false)\s+leftArm:\s*(?P<leftArm>true|false)\s+rightArm:\s*(?P<rightArm>true|false)\s+leftLeg:\s*(?P<leftLeg>true|false)\s+rightLeg:\s*(?P<rightLeg>true|false)', re.I)
BOOL = {'head': 'head', 'torso': 'torso', 'leftArm': 'leftArm', 'rightArm': 'rightArm',
        'leftLeg': 'leftLeg', 'rightLeg': 'rightLeg'}
# Spare attachments use numbered child ports. Unnumbered magazine_attach belongs
# to the weapon being equipped, so it is a loaded magazine, not a spare.
SPARE_PORT = re.compile(r'^(?:magazine_attach_\d+|grenade_attach_\d+|medpen_attach_\d+|oxypen_attach_\d+)$', re.I)
LOADED_PORT = 'magazine_attach'


def _stamp(value):
    try:
        return datetime.fromisoformat(value).timestamp()
    except (ValueError, OSError, OverflowError, TypeError):
        return None


class InjuryLog:
    """Explicit per-part injuries and surgeries for the current own character."""
    def __init__(self):
        self.reset('init')

    def reset(self, reason=''):
        self.parts = {part: {'status': 'unknown'} for part in PARTS}
        self.events = deque(maxlen=24)
        self.seen = deque(maxlen=256)
        self.revision = getattr(self, 'revision', 0) + 1
        self.reason = reason

    def _new(self, key):
        if key in self.seen:
            return False
        self.seen.append(key)
        return True

    def on_notification(self, when, message, queue_id=''):
        """Only the first Added line is an injury; fade/remove/echo lines never reach here."""
        m = INJURY.search(message)
        if not m:
            return False
        severity = m.group('severity').strip()
        part_text = re.sub(r'\s+', '', m.group('part'))
        level = int(m.group('level'))
        # "左臂和右臂" is not expected, but accept explicit multiple known parts.
        found = []
        for alias in sorted(PART_ALIASES, key=len, reverse=True):
            if alias in part_text and PART_ALIASES[alias] not in found:
                found.append(PART_ALIASES[alias])
        if not found or level < 0 or level > 99 or not severity:
            return False
        if not self._new(('injury', round(float(when), 3), str(queue_id), severity, part_text, level)):
            return False
        for part in found:
            current = self.parts.get(part) or {}
            # An older event replayed after a newer observation cannot rewind it.
            if current.get('time') and float(current['time']) > float(when):
                continue
            self.parts[part] = {'status': 'injured', 'severity': severity,
                                'treatment': level, 'time': int(when)}
        self.events.appendleft({'time': int(when), 'kind': 'injury', 'parts': found,
                                'severity': severity, 'treatment': level})
        self.revision += 1
        return True

    def on_surgery(self, when, actor, client, result, parts, owner):
        """Apply one own-character successful surgery, only to explicitly true parts."""
        if not owner or actor != owner or client != owner:
            return False
        if str(result).lower() != 'success':
            return False
        cleared = [p for p in PARTS if parts.get(p) is True]
        if not cleared:
            return False
        if not self._new(('surgery', round(float(when), 3), owner, tuple(cleared))):
            return False
        for part in cleared:
            self.parts[part] = {'status': 'treated', 'time': int(when)}
        self.events.appendleft({'time': int(when), 'kind': 'surgery', 'parts': cleared})
        self.revision += 1
        return True

    def public(self):
        parts = {p: dict(v) for p, v in self.parts.items()}
        injured = [p for p in PARTS if parts[p]['status'] == 'injured']
        treated = [p for p in PARTS if parts[p]['status'] == 'treated']
        unknown = [p for p in PARTS if parts[p]['status'] == 'unknown']
        notes = []
        for part in injured:
            v = parts[part]
            notes.append(f"{PART_ZH[part]} {v.get('severity', '')}，需 {v.get('treatment', '?')} 级治疗")
        for part in treated:
            notes.append(f'{PART_ZH[part]} 已治疗')
        overall = 'injured' if injured else 'treated' if treated else 'unknown'
        return {'status': overall, 'parts': parts, 'summary': ' · '.join(notes) if notes else '伤情未记录',
                'unknown_parts': unknown, 'events': list(self.events), 'revision': self.revision}


# Display names for the main carried supplies. Localization from outfit.py
# still takes precedence when it is available; these keep offline replay clear.
SUPPLY_LABELS = {
    'volt_rifle_energy_01_mag': ('视差电池', 'Parallax Battery', '枚'),
    'behr_rifle_ballistic_02_mag_civilian': ('P8-AR 弹匣', 'P8-AR Magazine', '个'),
    'crlf_medgun_vial_01': ('医护宝药瓶', 'ParaMed Refill', '个'),
    'behr_gren_frag_01': ('MK-4 手雷', 'MK-4 Frag Grenade', '枚'),
    'crlf_consumable_healing_01': ('医疗针', 'Healing Pen', '支'),
}
SUPPLY_ORDER = {'magazine': 0, 'grenade': 1, 'medical': 2, 'vial': 3}


def supply_kind(code):
    c = (code or '').lower()
    if c == 'behr_gren_frag_01':
        return 'grenade'
    if c == 'crlf_consumable_healing_01':
        return 'medical'
    if c == 'crlf_medgun_vial_01':
        return 'vial'
    if re.search(r'_mag(?:_|$)', c):
        return 'magazine'
    return ''


def supply_label(code):
    """Return a localized label, falling back to the known supply names."""
    known = SUPPLY_LABELS.get((code or '').lower())
    obj = describe(code) if code else {}
    zh = obj.get('zh') or (known[0] if known else code.replace('_', ' '))
    en = obj.get('en') or (known[1] if known else zh)
    if known and (not zh or zh == code.replace('_', ' ')):
        zh = known[0]
    unit = known[2] if known else '个'
    return zh, en, unit


class SupplyLog:
    """Last observed spare attachments from this character's own persistent ports.

    The log does not expose a full inventory snapshot.  We keep the last
    observed spare occupant per numbered port plus each item's observed status,
    so duplicate resyncs do not multiply counts and a magazine moving from a
    spare port to a loaded weapon port stops being a "spare".
    """
    def __init__(self):
        self.reset('init')

    def reset(self, reason=''):
        self.items = {}
        self.slots = {}
        self.pending = {}
        self.seen = deque(maxlen=1024)
        self.revision = getattr(self, 'revision', 0) + 1
        self.reason = reason

    def _new(self, key):
        if key in self.seen:
            return False
        self.seen.append(key)
        return True

    def attach(self, when, owner, code, entity, port):
        """One persistent AttachmentReceived from the own-player path."""
        if not owner or not code or not entity:
            return False
        code = code.lower()
        entity = str(entity)
        port = (port or '').lower()
        if code == 'default' or port.startswith('inventory_localattach'):
            return False
        spare = SPARE_PORT.match(port) is not None
        loaded = port == LOADED_PORT
        if not (spare or loaded):
            return False
        kind = supply_kind(code)
        if not (spare or kind):
            return False
        ts = float(when)
        if not self._new(('attach', owner, round(ts, 3), entity, code, port)):
            return False
        # A numbered spare port can only hold one thing.  A persistent item here
        # replaces the previous spare; drag previews/local placeholders never do.
        if spare:
            old_uid = self.slots.get(port)
            if old_uid and old_uid != entity:
                old = self.items.get(old_uid)
                if old and old.get('status') == 'spare' and old.get('port') == port:
                    old.update(status='removed', reason='replaced', removed_at=int(ts))
                self.slots.pop(port, None)
            prev = self.items.get(entity)
            if prev:
                prev_port = prev.get('port')
                if prev_port and prev_port != port and self.slots.get(prev_port) == entity:
                    self.slots.pop(prev_port, None)
                first = prev.get('first', int(ts))
            else:
                first = int(ts)
            if kind:
                self.items[entity] = {'code': code, 'kind': kind, 'port': port,
                                      'status': 'spare', 'first': first, 'time': int(ts), 'ts': ts}
                self.slots[port] = entity
            else:
                # Unknown class still displaces the old occupant, but we do not
                # invent a label or put it into the supply groups.
                self.items.pop(entity, None)
            self.revision += 1
            return True
        # Unnumbered magazine_attach is on the weapon itself, never a spare.
        if kind:
            prev = self.items.get(entity)
            if prev:
                if prev.get('status') == 'spare' and self.slots.get(prev.get('port')) == entity:
                    self.slots.pop(prev.get('port'), None)
                first = prev.get('first', int(ts))
            else:
                first = int(ts)
            self.items[entity] = {'code': code, 'kind': kind, 'port': port,
                                  'status': 'loaded', 'first': first, 'time': int(ts), 'ts': ts}
            self.revision += 1
        return True

    # Successful Store of an attached entity into storage is the one explicit
    # detach we can verify from the current Game.log format.
    QUEUED = re.compile(r"Queued Request\[(\d+)\] Type\[(Store)\] for '([^']+)' \[(\d+)\] ")
    DONE = re.compile(r"Request\[(\d+)\] for '([^']+)' \[(\d+)\] Type\[(Store)\] Result\[(\w+)\](?: Item\[(\d+)\])?")
    VALUE = re.compile(r'([A-Za-z0-9_]{1,134})_(\d{1,22})$')
    TARGET = re.compile(r'^(\d+):Container:(\d+)$')

    def inventory_queued(self, when, owner, body):
        m = self.QUEUED.match(body)
        if not m or m.group(3) != owner:
            return
        num, kind, _, _ = m.groups()
        # A repeated request number supersedes the older pending row, exactly
        # like pack_log.py's bounded pending map; an invalid duplicate must not
        # leave the previous row alive to consume a later receipt.
        self.pending.pop(num, None)
        target = re.search(r'Target Inventory\[([^\]]*)\]', body)
        if not target or not self.TARGET.match(target.group(1).strip()):
            return
        # Match pack_log.py's Store shape: StoredEntity/Item names the entity.
        mm = re.search(r'Item\[([^\]]+)\]', body)
        if not mm:
            return
        x = self.VALUE.fullmatch(mm.group(1))
        if not x:
            return
        self.pending[num] = (float(when), x.group(1).lower(), x.group(2))
        if len(self.pending) > 96:
            self.pending.pop(next(iter(self.pending)))

    def inventory_done(self, when, owner, body):
        m = self.DONE.match(body)
        if not m or m.group(2) != owner:
            return
        num, _, _, kind, result, entity = m.groups()
        row = self.pending.pop(num, None)
        if not row or str(result).lower() != 'succeed':
            return
        start, code, uid = row
        if not 0 <= float(when) - start <= 90:
            return
        item = self.items.get(uid)
        if not item:
            return
        # Same-item and mount-time checks (pack_log.py's Store guard): an old
        # success receipt must not detach a newer mount of the same entity.
        if (item.get('code') or '').lower() != code:
            return
        if item.get('status') not in ('spare', 'loaded'):
            return
        if float(item.get('ts', item.get('time', 0))) > start:
            return
        if item.get('status') == 'spare' and self.slots.get(item.get('port')) == uid:
            self.slots.pop(item.get('port'), None)
        item.update(status='removed', reason='stored', removed_at=int(float(when)))
        self.revision += 1

    def public(self):
        grouped = {}
        items = []
        def port_order(port):
            m = re.match(r'^([a-z]+)_attach_(\d+)$', port or '')
            return (m.group(1), int(m.group(2))) if m else (port or '', 0)
        for uid, item in self.items.items():
            if item.get('status') != 'spare':
                continue
            code = item['code']
            g = grouped.setdefault(code, {'code': code, 'count': 0, 'time': 0,
                                          'ports': [], 'category': item['kind']})
            g['count'] += 1
            g['time'] = max(g['time'], int(item.get('time', 0)))
            if item.get('port') not in g['ports']:
                g['ports'].append(item['port'])
            zh, en, unit = supply_label(code)
            items.append({'code': code, 'port': item.get('port'), 'category': item['kind'],
                          'label': zh, 'name': {'zh': zh, 'en': en}, 'unit': unit,
                          'time': int(item.get('time', 0))})
        groups = []
        for code, g in grouped.items():
            zh, en, unit = supply_label(code)
            g.update(label=zh, name={'zh': zh, 'en': en}, unit=unit)
            g['ports'].sort()
            groups.append(g)
        groups.sort(key=lambda g: (SUPPLY_ORDER.get(g['category'], 9), g['code']))
        items.sort(key=lambda x: (SUPPLY_ORDER.get(x['category'], 9), port_order(x['port']), x['code']))
        latest = max((int(g['time']) for g in groups), default=None)
        return {'groups': groups, 'items': items, 'count': sum(g['count'] for g in groups),
                'observed_at': latest, 'revision': self.revision,
                'note': '最近挂载 · 日志观测，不代表当前库存或余弹'}
