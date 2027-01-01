"""Passive game-only HUD. Shares the existing layered-window presenter, never the game input."""
from functools import lru_cache
import json
import os
from pathlib import Path
import time

from PIL import Image, ImageDraw, ImageFont
import game_window
import quantum_hud as native
from squad_wire import LOST, SPACE, SURFACE, distance

AQUA = '#64efd2'
GOLD = '#ffd075'
BLUE = '#94e2f1'
RED = '#ff8992'
WHITE = '#f5f9ff'
MUTED = '#b0c9d5'
MODES = ('待接入','步行','舱外','入座','载具','在线')
EVENTS = ('','刚倒地','已阵亡','已重生')
DRUG = (('清醒', AQUA), ('轻度', GOLD), ('中毒', '#ff9882'), ('过量', '#ff657c'))


@lru_cache(maxsize=1)
def catalog():
    import nav_store
    db = nav_store.Assets(Path(__file__).resolve().with_name('mfd-web'))
    try:
        doc = json.loads(db.read('squad_index.json'))
        return (doc['pages'], doc['bodies'], {n:radius for n,(_,radius) in enumerate(doc['bodies'])})
    finally:
        db.close()


def place(area):
    if not area:
        return ''
    if area >= SPACE:
        return ('斯坦顿','派罗','尼克斯')[(area-SPACE)//2]+'星系'
    pages, bodies, _ = catalog()
    if area >= SURFACE:
        return bodies[area-SURFACE][0] if area-SURFACE < len(bodies) else '地表'
    if area >= len(pages) or not pages[area]:
        return '分区 '+str(area)
    return ' · '.join(dict.fromkeys(pages[area]))


def meters(value):
    if value < 1000:
        return f'{value:.0f} m'
    if value < 1e6:
        return f'{value/1000:.1f} km'
    if value < 1e9:
        return f'{value/1000:,.0f} km'
    return f'{value/1e9:.2f} Gm'


def gauge(v):
    return '—' if v == LOST else str(v)+'%'


def describe(view):
    local = next((p.state for p in view.people if p.slot==view.slot and p.online and p.state.mode),None)
    rows = []
    for p in view.people:
        s = p.state
        if not p.online or not s.mode:
            label='重连中' if not p.online else MODES[0]
            rows.append((p.slot,p.name,label,MUTED,LOST,LOST,LOST,
                         '等待游戏数据' if p.online else '等待重连','—'))
            continue
        drug = s.drug
        alert = (s.event in (1,2) or s.hp <= 25 or s.oxygen <= 20 or drug==3)
        label = EVENTS[s.event] or MODES[s.mode]
        tint = RED if alert else GOLD if min(s.hp,s.oxygen)<50 else AQUA
        loc, short = place(s.area), ''
        if local and s.area and p.slot != view.slot:
            value = distance(local,s,catalog()[2])
            if value is not None:
                short = ('地表 ' if SURFACE <= s.area < SPACE else '')+meters(value)
                loc = short+'  ·  '+loc
            elif s.area < SURFACE and 7 <= local.area < SURFACE:
                current, other = place(local.area), place(s.area)
                if current.partition(' · ')[0] == other.partition(' · ')[0]:
                    short = (other.partition(' · ')[2] or other).replace(' · ','')
        if not short:
            short = loc.rsplit(' · ',1)[-1]
        if not loc:
            loc = '等待游戏数据' if not s.mode else '暂无定位'
        rows.append((p.slot, p.name, label, tint, s.hp, s.oxygen, drug, loc, short))
    return tuple(rows)


@lru_cache(maxsize=32)
def font(size,bold=False):
    path = Path(os.environ.get('WINDIR',r'C:\Windows'))/'Fonts'
    for name in (('msyhbd.ttc','msyh.ttc','simhei.ttf') if bold else ('msyh.ttc','msyhbd.ttc','simhei.ttf')):
        try:
            return ImageFont.truetype(str(path/name),size)
        except OSError:
            pass
    raise OSError('HUD fonts unavailable')


def render(rows, own, scale=1.0):
    """One bitmap, redrawn only when displayed values, DPI or viewport change."""
    k = scale*2
    px = lambda x: round(x*k)
    w, h = 306, 27+44*len(rows)
    sheet = Image.new('RGBA',(px(w),px(h)))
    d = ImageDraw.Draw(sheet)
    d.rounded_rectangle((px(2),0,px(w-3),px(h)-1),px(5),
                        fill=(4,16,23,207),outline=(99,160,174,139),width=max(1,px(.65)))
    d.rounded_rectangle((px(3),px(1),px(w-4),px(25)),px(4),fill=(11,37,47,225))
    def line(x,y,x1,y1,ink,wide=1):
        d.line((px(x),px(y),px(x1),px(y1)),fill=ink,width=max(1,px(wide)))
    def text(x,y,word,ink,size=13,bold=False,width=0,right=False):
        ft = font(px(size),bold)
        if width and d.textlength(word,font=ft)>px(width):
            # Retain the floor suffix and the “我” marker on long call signs.
            for length in range(len(word)-1,0,-1):
                back = length//2
                candidate = word[:length-back]+'…'+(word[-back:] if back else '')
                if d.textlength(candidate,font=ft)<=px(width):
                    word = candidate
                    break
            else:
                word = '…'
        d.text((px(x),px(y)),word,font=ft,anchor='rm' if right else 'lm',fill=ink,
               stroke_width=max(1,round(.7*k)),stroke_fill=(1,9,18,185))
    text(13,13,'小队',AQUA,13,True)
    text(49,13,str(len(rows))+' / 8',WHITE,12,True)
    line(84,13,169,13,(138,204,226,125),.6)
    critical=sum(row[3]==RED for row in rows)
    pending=sum(row[3]==MUTED for row in rows)
    summary='   '.join(s for s in (f'告警 {critical}' if critical else '',
                                 f'待接入 {pending}' if pending else '') if s)
    text(288,13,summary or '星桥  /  SQUAD',RED if critical else BLUE,11,True,right=True)
    for i,(slot,name,label,tint,hp,oxygen,drug,_,near) in enumerate(rows):
        y=28+i*44
        if i:line(15,y-2,291,y-2,(82,134,148,106),.65)
        if tint==RED:
            d.rectangle((px(5),px(y-1),px(300),px(y+40)),fill=(49,20,27,219))
        line(10,y+3,10,y+36,tint,2)
        text(17,y+11,str(slot).zfill(2),tint,12,True)
        text(40,y+11,name+(' · 我' if slot==own else ''),WHITE,14,True,110)
        text(156,y+11,label,tint,12,True,40)
        text(288,y+11,near,BLUE,11,False,87,True)
        level, tone = DRUG[drug] if 0 <= drug < len(DRUG) else ('—', MUTED)
        text(236,y+29,'药物',MUTED,10)
        text(288,y+29,level,tone,11,True,right=True)
        for pos,length,val,key,col in ((18,38,hp,'生命',AQUA),(126,38,oxygen,'氧气',BLUE)):
            text(pos,y+29,key,MUTED,10)
            a=pos+26
            line(a,y+29,a+length,y+29,(61,96,113,222),3.5)
            tone=RED if val<=25 else GOLD if val<=45 else col
            if val!=LOST and val>0:
                line(a,y+29,a+length*val/100,y+29,tone,3.5)
            for j in (1,2,3):
                mark=a+length*j/4
                line(mark,y+27.5,mark,y+30.5,(6,18,27,172),.8)
            text(a+length+6,y+29,gauge(val),tone if val!=LOST else MUTED,10,True)
    return sheet.resize((round(w*scale),round(h*scale)),Image.Resampling.LANCZOS)


class Overlay(native.Overlay):
    def __init__(self,root):
        super().__init__(root)
        self.targets=()
        self.refresh_at=0

    def viewport(self,host):
        # A selected native window wins. With no follow session, only enumerate
        # visible Star Citizen windows, without requesting a capture.
        capture=getattr(host,'game_capture',None)
        selected=getattr(capture,'selected',None)
        if selected:
            return native.viewport(selected)
        now=time.monotonic()
        if now>=self.refresh_at:
            self.targets=tuple(game_window.windows())
            self.refresh_at=now+2
        foreground=native.user.GetForegroundWindow()
        for item in self.targets:
            if item[0]==foreground:
                return native.viewport(item)
        return None

    def draw(self,rect,rows,own,right=False):
        x,y,w,h=rect
        scale=round(min(2.3, max(1.,h/1020), w*.40/306, (h*.78)/(27+44*len(rows))),2)
        sig=(rect,rows,own,right)
        if self.last==sig:
            return
        image=render(rows,own,scale)
        margin=round(w*.018)
        left=x+w-image.width-margin if right else x+margin
        top=y+min(round(h*.265),h-image.height-round(h*.055))
        if not self.handle:
            handle=native.create(0x80800a8,'STATIC','',0x80000000,left,top,*image.size,None,None,None,None)
            if not handle:
                raise OSError('HUD window')
            self.handle=native.W.HWND(handle)
        native.present(self.handle,left,top,image.size,image.convert('RGBa').tobytes('raw','BGRa'))
        if not self.shown:
            native.user.ShowWindow(self.handle,4)
            self.shown=True
        self.last=sig
