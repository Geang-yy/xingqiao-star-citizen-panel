"""StarBridge squad wire v1. No user account, telemetry key, client clock or map text."""
from __future__ import annotations
from dataclasses import dataclass
import math
import re
import struct

ROUTE = '/squad/v1'
CAPACITY = 8
LOST = 255
NO_Z = -(1 << 31)
NO_HEADING = 32767
SURFACE = 10000
SPACE = 20000
RESUME_BYTES = 24
# Slot, sequence, shared map id, activity flags, hp, oxygen + 16 bytes in the chosen frame.
HEADER = struct.Struct('!BHHBBB')
LOCAL = struct.Struct('!iiihH')
SIZE = HEADER.size + LOCAL.size
assert SIZE == 24
DETAIL_SIZE = SIZE + 2
# A 4-bit drug stage (0..3) and 12-bit BPM, then 2 percentages. All-ones
# means unavailable. Never coerce an old client into reporting "sober".
METERS = struct.Struct('!HBB')
VITAL_SIZE = DETAIL_SIZE + METERS.size
NO_BPM = 0xfff
EMPTY_TAIL = b'\0\0' + b'\xff' * METERS.size
BATCHES = {SIZE: b'S', DETAIL_SIZE: b'T', VITAL_SIZE: b'U'}
# Six base-six digits in a uint16. Unknown, mild, moderate, severe, treated,
# explicitly injured (unclassified). Keep this order invariant across clients.
ZONES = ('head', 'torso', 'leftArm', 'rightArm', 'leftLeg', 'rightLeg')
UNSEEN = (0,) * len(ZONES)
CODE = re.compile(r'[0-9]{6}')
NICK = re.compile(r'[A-Za-z0-9_\-\u3400-\u9fff]{0,10}')


@dataclass(frozen=True, slots=True)
class State:
    mode: int = 0             # waiting, foot, EVA, seated, vehicle, in-game/other
    event: int = 0            # none, recently downed, died, redeployed
    hp: int = LOST
    oxygen: int = LOST
    area: int = 0             # 0 unknown, physical sheet ID, body slot or system & axis
    xyz: tuple = (0, 0, NO_Z)
    heading: int = NO_HEADING

    injuries: tuple = UNSEEN

    bpm: int = NO_BPM
    food: int = LOST
    water: int = LOST
    drug: int = LOST

    def encode(self, slot, seq, detail=False, vitals=False):
        if type(self.injuries) is not tuple or len(self.injuries) != len(ZONES) or any(
                type(v) is not int or not 0 <= v < 6 for v in self.injuries):
            raise ValueError('injuries')
        if detail or vitals:
            word = sum(v * 6**i for i,v in enumerate(self.injuries))
            buf = self.encode(slot, seq) + word.to_bytes(2, 'big')
            if vitals:
                if (type(self.bpm) is not int or (self.bpm != NO_BPM and not 0 <= self.bpm <= 500)
                    or type(self.drug) is not int or self.drug not in (0,1,2,3,LOST)
                    or any(type(v) is not int or (v != LOST and not 0 <= v <= 100)
                           for v in (self.food, self.water))):
                    raise ValueError('vitals')
                stage = 15 if self.drug == LOST else self.drug
                buf += METERS.pack((stage << 12) | self.bpm, self.food, self.water)
            return buf
        if not (0 <= slot <= CAPACITY and 0 <= self.mode <= 5 and 0 <= self.event <= 3):
            raise ValueError('slot or mode')
        if any(i != LOST and not 0 <= i <= 100 for i in (self.hp, self.oxygen)):
            raise ValueError('gauge')
        if not self.mode and self != State():
            raise ValueError('not in game')
        head = HEADER.pack(slot, seq, self.area, self.mode | (self.event << 3), self.hp, self.oxygen)
        x, y, z = self.xyz
        if SPACE <= self.area < SPACE + 6:
            if self.area - SPACE in (1, 5) or self.heading != NO_HEADING or any(abs(k) > 300_000_000_000 for k in self.xyz):
                raise ValueError('system')
            return head + b''.join(v.to_bytes(5, 'big', signed=True) for v in self.xyz) + b'\0'
        if self.area == 0:
            if self.xyz != (0, 0, NO_Z) or self.heading != NO_HEADING:
                raise ValueError('missing frame')
        elif 7 <= self.area < SURFACE:
            if max(abs(x), abs(y)) >= 10_000_000 or (z != NO_Z and abs(z) >= 10_000_000):
                raise ValueError('indoor')
            if self.heading != NO_HEADING and not -629 <= self.heading <= 629:
                raise ValueError('heading')
        elif SURFACE <= self.area < SURFACE + 32:
            if abs(x) > 180_000_000 or abs(y) > 90_000_000 or z != NO_Z or self.heading != NO_HEADING:
                raise ValueError('surface')
        else:
            raise ValueError('unknown coordinate frame')
        return head + LOCAL.pack(x, y, z, self.heading, 0)

    @classmethod
    def decode(cls, raw, detail=False, vitals=False):
        if len(raw) != (VITAL_SIZE if vitals else DETAIL_SIZE if detail else SIZE):
            raise ValueError('size')
        slot, seq, area, flags, hp, oxygen = HEADER.unpack_from(raw)
        if area >= SPACE:
            xyz = tuple(int.from_bytes(raw[p:p + 5], 'big', signed=True) for p in (8, 13, 18))
            heading = NO_HEADING
        else:
            x, y, z, heading, _ = LOCAL.unpack_from(raw, HEADER.size)
            xyz = x, y, z
        injuries = UNSEEN
        if detail or vitals:
            word = int.from_bytes(raw[SIZE:DETAIL_SIZE], 'big')
            if word >= 6**len(ZONES):
                raise ValueError('injury range')
            injuries = tuple(word // 6**i % 6 for i in range(len(ZONES)))
        bpm, food, water, drug = NO_BPM, LOST, LOST, LOST
        if vitals:
            meters, food, water = METERS.unpack_from(raw, DETAIL_SIZE)
            bpm, drug = meters & NO_BPM, meters >> 12
            if drug == 15:
                drug = LOST
        state = cls(flags & 7, flags >> 3, hp, oxygen, area, xyz, heading, injuries, bpm, food, water, drug)
        if state.encode(slot, seq, detail, vitals) != raw:
            raise ValueError('noncanonical')
        return slot, seq, state


def distance(a, b, radii):
    """Metres. Never subtract across frames. Surface distance is a great-circle arc."""
    if not a.area or a.area != b.area:
        return None
    if a.area >= SPACE:
        return math.dist(a.xyz, b.xyz)
    if a.area >= SURFACE:
        r = radii.get(a.area - SURFACE)
        if not r:
            return None
        x, y, u, v = (math.radians(c / 1e6) for c in (*a.xyz[:2], *b.xyz[:2]))
        h = math.sin((y-v)/2)**2 + math.cos(y)*math.cos(v)*math.sin((x-u)/2)**2
        return r * 2 * math.asin(math.sqrt(min(1., max(0., h))))
    dims = 2 if NO_Z in (a.xyz[2], b.xyz[2]) else 3
    return math.dist(a.xyz[:dims], b.xyz[:dims]) / 10


def read_name(data):
    value = data.decode('utf-8')
    if not NICK.fullmatch(value):
        raise ValueError('nickname')
    return value


def roster(rows):
    out = bytearray(b'N')
    for slot, name, connected in rows:
        text = name.encode('utf-8')
        out.extend((slot, int(connected), len(text)))
        out.extend(text)
    return bytes(out)


def members(data):
    items = {}
    while data:
        if len(data) < 3:
            raise ValueError('short roster')
        slot, connected, n = data[:3]
        if not 1 <= slot <= CAPACITY or slot in items or connected > 1 or n > 30 or len(data) < 3 + n:
            raise ValueError('invalid roster')
        name = read_name(data[3:3+n])
        items[slot] = (name or f'队员{slot:02}', bool(connected))
        data = data[3+n:]
    return items
