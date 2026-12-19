"""Social tiles for the 293V2. Draw at runtime with Windows fonts, no network."""
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

ICONS = {
    'agree':'👍', 'angry':'😡', 'atease':'😌', 'attention':'🧍', 'blah':'🗣',
    'bored':'🥱', 'bow':'🙇', 'burp':'🤭', 'cheer':'🥳', 'chicken':'🐔',
    'clap':'👏', 'come':'🫴', 'cry':'😭', 'dance':'💃', 'disagree':'👎',
    'failure':'🤦', 'flex':'💪', 'flirt':'😘', 'gasp':'😱', 'gloat':'😏',
    'greet':'🤝', 'laugh':'😂', 'launch':'🚀', 'point':'👉', 'rude':'🖕',
    'salute':'🫡', 'sit':'🪑', 'sleep':'😴', 'smell':'👃', 'taunt':'😜',
    'threaten':'👊', 'wait':'✋', 'wave':'👋', 'whistle':'😙',
}
ROOT = Path('C:/Windows/Fonts')
FONT = next(str(ROOT/f) for f in ('msyhbd.ttc','msyh.ttc','simhei.ttf') if (ROOT/f).is_file())
S = 3
R = Image.Resampling.LANCZOS

@lru_cache(maxsize=40)
def _font(size):
    return ImageFont.truetype(FONT, size*S)

def _center(d, s, cy, max_width, height, color):
    for size in range(height, 8, -1):
        font = _font(size)
        l,t,r,b = d.textbbox((0,0), s, font=font)
        if r-l <= max_width*S and b-t <= height*S:
            break
    d.text((round(50*S-(l+r)/2), round(cy*S-(t+b)/2)), s, font=font, fill=color)

@lru_cache(maxsize=1)
def _emoji_font():
    return ImageFont.truetype(str(ROOT/'seguiemj.ttf'), 200)

@lru_cache(maxsize=40)
def _glyph(name):
    ch = ICONS.get(name, '💬')
    src = Image.new('RGBA', (350,350))
    d = ImageDraw.Draw(src)
    try:
        f = _emoji_font()
        d.text((165,155), ch, anchor='mm', font=f, embedded_color=True,fill='white')
    except (OSError, ValueError):
        return None
    rect = src.getbbox()
    if not rect:
        return None
    glyph = src.crop(rect)
    if name=='blah':
        # The default dark silhouette disappears on dark hardware.
        glyph = ImageOps.colorize(glyph.convert('L'), '#68c8ff', '#ebfcff').convert('RGBA')
        glyph.putalpha(src.crop(rect).getchannel('A'))
    return glyph

def _color(status, enabled):
    if any(s in status for s in ('失败','拒绝','错误','异常','不可','未发','未授权','未确认','不支持','未连接','离线','超时','过期')):
        return '#ff8279','#381d29'
    if any(s in status for s in ('冷却','频繁','稍后','限流','等待','过快','忙')):
        return '#ffca5e','#372a13'
    if not enabled:
        return '#b9c4d4','#16202c'
    if any(s in status for s in ('成功','已发','完成','已触发','已接收')):
        return '#59f7ba','#0b3835'
    return '#59dfff','#102c43'

@lru_cache(maxsize=160)
def _paint(name, label, status, enabled):
    active = bool(status)
    ink,bg = _color(status,enabled) if active else ('#365978','#0c1d30')
    face = Image.new('RGB',(100*S,100*S),'#050e19')
    d=ImageDraw.Draw(face)
    def panel(box,rad,fill,outline=None,w=1):
        d.rounded_rectangle(tuple(int(n*S) for n in box),radius=rad*S,fill=fill,
                            outline=outline,width=w*S)
    panel((2,2,98,98),11,bg,ink,3 if active else 1)
    raw=_glyph(name)
    cy,side = (27,39) if active else (36,55)
    if raw is None:
        _center(d,label[0],cy,75,side,'#70ddff')
    else:
        sym=ImageOps.contain(raw,(side*S,side*S),R)
        if not enabled:
            sym=sym.convert('LA').convert('RGBA')
        x=(100*S-sym.width)//2
        y=cy*S-sym.height//2
        face.paste(sym,(x,y),sym)
        if enabled and name=='whistle':
            x0=(76 if active else 82)*S
            y0=(cy-9)*S
            d.ellipse((x0-7*S,y0+10*S,x0,y0+16*S),fill='#6ee3ff')
            d.line([(x0-S,y0+13*S),(x0-S,y0),(x0+5*S,y0+3*S)],width=2*S,fill='#6ee3ff')
        if enabled and name=='burp':
            for x0,y0,r in ((73,cy-7,3),(80,cy-14,2)):
                d.ellipse(((x0-r)*S,(y0-r)*S,(x0+r)*S,(y0+r)*S),outline='#a4ddff',width=S)
    _center(d,label,58 if active else 80,88,21 if active else 25,
            '#f6fbff' if enabled else '#b6c8dd')
    if active:
        panel((7,72,93,94),5,ink)
        _center(d,status,83,82,18,'#041321')
    return face.resize((100,100),R)

def render_emote(action, label, feedback='', enabled=True):
    """Return the finished RGB tile. The bridge provides the localized RPC status."""
    name=str(action).removeprefix('emote_')
    status=str(feedback or '').strip()
    if status in ('就绪', '短按', '可用'):
        status=''
    if not enabled and not status:
        status='不可用'
    return _paint(name,str(label or '表情'),status,bool(enabled)).copy()

