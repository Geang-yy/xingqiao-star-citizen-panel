"""中文 5×3 面板。键号沿用 293V2 桥接程序，所有绘制均在本地完成。"""
from functools import lru_cache
from math import isfinite
from mk2_pages import reserve_color, ship_power
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

LABELS = ('', '速度', '离地', '氢燃料', '量子燃料', '护盾',
          '船体', '加力', '过载', '主模式', '通缉',
          '起落架', '外灯', '电源', '切模式', '量子驱动')
MODES = ('—', '导航', '战斗', '隐身')
GEAR = ('—', '已收起', '放下中', '已放下', '收起中')
QUANTUM = ('—', '已关闭', '待机', '对准中', '跃迁中', '冷却中')
WHITE, DIM = '#f4faff', '#90a7bd'
CYAN, MINT, BLUE, VIOLET = '#49dcff', '#4ce8b4', '#74aaff', '#be9aff'
GOLD, RED = '#ffbf4a', '#ff6068'
ACCENT = (DIM, CYAN, CYAN, MINT, VIOLET, BLUE, MINT, CYAN, CYAN,
          CYAN, MINT, CYAN, GOLD, MINT, BLUE, VIOLET)
LEVELS = (3, 4, 5, 6, 7)
WAIT = {
    'NEED_PASS': ('缺口令', '请填写', GOLD),
    'BAD_PASS': ('口令错', '请核对', RED),
    'NO_GAME': ('未连接', '等游戏', DIM),
    'CONNECTING': ('连接中', '请稍候', CYAN),
    'COOLDOWN': ('限流中', '稍后重试', GOLD),
    'ERROR': ('出错了', '查日志', RED),
}


def state(names, number):
    return names[number] if 0 <= number < len(names) else '—'


def readouts(resp):
    """Values contain a short text, a caption, an accent and an optional level."""
    v = resp.vehicle.state if resp.HasField('vehicle') and resp.vehicle.HasField('state') else None
    flight = v.flight if v is not None and v.HasField('flight') else None
    inst = flight.instruments if flight is not None and flight.HasField('instruments') else None
    vals = {k: ('—', '', DIM, None) for k in range(1, 16)}

    def put(k, text, unit='', color=None, level=None):
        vals[k] = (text, unit, color or (DIM if text == '—' else ACCENT[k]), level)

    def level(k, fraction):
        if not isfinite(fraction):
            return
        n = min(100, max(0, round(fraction * 100)))
        tint = reserve_color(n)
        put(k, f'{n}%', '', tint, n)

    if inst is not None:
        if isfinite(inst.speed):
            put(1, f'{inst.speed:.0f}', '米/秒')
        if isfinite(inst.radar_altitude):
            put(2, f'{inst.radar_altitude:.0f}', '米')
        level(3, inst.hydrogen_fuel)
        if inst.HasField('quantum_fuel'):
            level(4, inst.quantum_fuel)
        if inst.HasField('boost'):
            level(7, inst.boost.reserves)
        if inst.HasField('g_meter') and isfinite(inst.g_meter.current):
            put(8, f'{inst.g_meter.current:.1f}', '倍重力')
    if resp.HasField('actor') and resp.actor.HasField('state'):
        crime = int(resp.actor.state.crime_stat)
        put(10, str(crime), '通缉中' if crime else '无通缉', RED if crime else MINT)
    if v is not None:
        if v.HasField('shields'):
            level(5, v.shields.level)
        if v.HasField('health'):
            level(6, v.health)
        if v.HasField('master_mode'):
            mm = v.master_mode
            mode = state(MODES, mm.mode)
            put(9, mode, ('就绪' if mm.spooled else '切换中') if mode != '—' else '')
            put(14, mode)
        if flight is not None and flight.HasField('state') and flight.state.HasField('gear'):
            gear = flight.state.gear
            put(11, state(GEAR, gear), color={2:GOLD, 3:MINT, 4:GOLD}.get(gear))
        put(12, '已开' if v.lights_enabled else '已关', color=GOLD if v.lights_enabled else DIM)
        if v.HasField('power'):
            level_text = ship_power(v.power)
            put(13, level_text, color={'已启动':MINT, '待机':GOLD, '已关':DIM}[level_text])
        if v.HasField('quantum_travel'):
            put(15, state(QUANTUM, v.quantum_travel.state))
    return vals


def waiting(status):
    vals = {k: ('—', '', DIM, None) for k in range(1, 16)}
    msg, help_text, color = WAIT.get(status, ('等待中', '请稍候', DIM))
    vals[1] = (msg, help_text, color, None)
    return vals


S = 3
FONT = next(str(f) for f in (Path('C:/Windows/Fonts') / name for name in
            ('msyhbd.ttc', 'msyh.ttc', 'simhei.ttf')) if f.exists())


@lru_cache(maxsize=96)
def font(size, digits):
    return ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf' if digits else FONT, size*S)


def text(d, xy, s, size, color, width, height, digits=False):
    for pt in range(size, 6, -1):
        f = font(pt, digits)
        l,t,r,b = d.textbbox((0,0), s, font=f)
        if r-l <= width*S and b-t <= height*S:
            break
    x,y = xy
    d.text((round(x*S-(l+r)/2), round(y*S-(b+t)/2)), s, font=f, fill=color)


@lru_cache(maxsize=120)
def pictogram(k, color, size):
    """Draw original symbols in a 32-unit grid. Large bottom-row icons are controls."""
    im = Image.new('RGBA', (size*S, size*S))
    d = ImageDraw.Draw(im)
    def p(n):
        return round(n*(size*S-1)/32)
    def pts(coords):
        return [(p(x),p(y)) for x,y in coords]
    def line(*coords, w=2.8):
        d.line(pts(coords), fill=color, width=p(w), joint='curve')
    def poly(*coords):
        d.polygon(pts(coords), fill=color)
    def circle(x, y, r, solid=False):
        d.ellipse((p(x-r),p(y-r),p(x+r),p(y+r)), fill=color if solid else None,
                  outline=color, width=p(2.8))
    if k == 1:
        d.arc((p(2),p(4),p(30),p(32)), 150, 390, fill=color, width=p(3.7))
        poly((12,21),(25,10),(18,24)); circle(15,22,3, True)
    elif k == 2:
        line((16,3),(16,24)); line((7,12),(16,3),(25,12))
        line((2,28),(30,28),w=3.5)
    elif k == 3:
        poly((4,28),(4,5),(7,2),(18,2),(20,5),(20,28))
        d.rectangle((p(7),p(6),p(17),p(13)),fill=(0,0,0,0))
        line((2,29),(22,29)); line((18,17),(23,17),(23,24),(28,24),(28,10),(23,5))
    elif k == 4:
        line((16,2),(29,15),(16,30),(3,15),(16,2))
        poly((17,7),(10,18),(16,18),(14,25),(23,13),(17,13))
    elif k == 5:
        line((16,2),(28,6),(27,18),(23,25),(16,30),(9,25),(5,18),(4,6),(16,2))
        poly((16,7),(23,9),(22,18),(16,25))
    elif k == 6:
        poly((16,1),(21,12),(30,22),(30,27),(19,23),(16,29),(13,23),(2,27),(2,22),(11,12))
    elif k == 7:
        for y in (3,15):
            poly((3,y+9),(16,y),(29,y+9),(29,y+15),(16,y+6),(3,y+15))
    elif k == 8:
        circle(16,16,13); circle(16,16,4,True)
        for a,b in [((16,0),(16,9)),((16,23),(16,32)),((0,16),(9,16)),((23,16),(32,16))]:
            line(a,b)
    elif k == 9:
        circle(16,16,14)
        poly((23,6),(18,19),(9,26),(14,13))
    elif k == 10:
        poly((16,1),(20,11),(31,12),(23,19),(25,30),(16,24),(7,30),(9,19),(1,12),(12,11))
    elif k == 11:
        line((4,3),(28,3)); line((16,3),(16,24))
        line((8,5),(16,15),(24,5),w=2)
        for x in (10,22):
            d.rounded_rectangle((p(x-4),p(16),p(x+4),p(30)),radius=p(3),fill=color)
    elif k == 12:
        line((17,5),(23,6),(28,10),(30,16),(28,22),(23,26),(17,27),(15,20),(15,12),(17,5))
        for y in (7,13,19,25):
            line((1,y+1),(11,y-1),w=2.3)
    elif k == 13:
        d.arc((p(3),p(4),p(29),p(30)), -57, 237, fill=color,width=p(3.6))
        line((16,1),(16,16),w=3.6)
    elif k == 14:
        line((2,10),(28,10)); poly((21,2),(31,10),(21,17))
        line((30,23),(4,23)); poly((11,15),(1,23),(11,31))
    elif k == 15:
        for r in (7,13):
            d.arc((p(16-r),p(16-r),p(16+r),p(16+r)), -24,204,fill=color,width=p(2.3))
        poly((16,0),(24,16),(16,12),(8,16)); line((16,10),(16,21))
    return im


def render_key(path, k, value, unit, color, level):
    action = k >= 11
    waiting_msg = k == 1 and value in {msg for msg, _, _ in WAIT.values()} | {'等待中'}
    title = '游戏' if waiting_msg else LABELS[k]
    bg = '#102944' if action else '#071422'
    im = Image.new('RGB', (100*S,100*S), bg)
    d = ImageDraw.Draw(im)
    def rect(x,y,r,b,fill,radius=0):
        d.rounded_rectangle((x*S,y*S,r*S,b*S), radius=radius*S, fill=fill)
    def glyph(x,y,n,tint):
        icon = pictogram(k,tint,n)
        im.paste(icon,(x*S,y*S),icon)
    if action:
        tint = ACCENT[k]
        rect(3,3,96,96,'#1b3b59',10)
        rect(5,5,94,94,bg,8)
        rect(32,3,67,5,tint,1)
        glyph(34,8,32,tint)
        text(d,(50,54),title,23,WHITE,84,23)
        rect(10,70,89,93,color,5)
        text(d,(50,81),value,19,'#071626',74,20)
    else:
        rect(3,3,96,32,'#10283b',6)
        if waiting_msg:
            text(d,(50,17),title,20,color,86,21)
        else:
            glyph(6,6,23,ACCENT[k])
            text(d,(62,17),title,21,WHITE,65,22)
        digits = all(c in '0123456789.-%' for c in value)
        text(d,(50,55),value,38 if digits else 31,
             color if level is not None or color in (RED,GOLD,DIM) or waiting_msg else WHITE,91,36,digits)
        if k in LEVELS:
            for i in range(10):
                x = 6+9*i
                rect(x,80,x+6,91,'#1b364d',1)
                if level is not None and level > 10*i:
                    rect(x,80,x+min(6,max(1,round((level-10*i)*.6))),91,color,1)
        elif unit:
            text(d,(50,85),unit,17,color,89,18)
    im.resize((100,100), Image.Resampling.LANCZOS).save(path,'JPEG',quality=95,subsampling=0)

