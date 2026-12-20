"""Original vector-style HUD controls for 293V2. No runtime dependency on the archive.
REF numbers are zero-based entry positions including directories in the user's ZIP.
"""
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

REF = {
    '护盾电':(98,), '引擎电':(97,), '武器电':(99,), '外灯':(89,),
    '舱门':(28,40), '门锁':(110,125), '起落架':(112,), '申请起降':(32,),
    '弹射':(47,), '自毁':(31,), '紧急撤离':(105,), '抛货':(66,114),
    '量子驱动':(121,122), '矢量耦合':(29,), '扫描脉冲':(17,65),
    '腕机':(53,58), '星图':(62,), '手电':(89,), '飞行员':(56,), '任务':(60,61),
    '心率':(14,), '耗材1':(115,), '耗材2':(116,), '耗材3':(117,),
    '采矿改件':(119,120), '扫描':(64,), '聚焦加':(18,), '聚焦减':(18,),
    '复位云台':(86,), '导弹':(42,),
}
S=4
NAVY,PALE,SKY,TEAL='#081623','#E6F6FF','#53DDF9','#44E6BD'
ORANGE,YELLOW,LILAC,RED,GRAY='#FFAB54','#FFDA6E','#BEA1FF','#FF666B','#92ACBF'
FONT=next(str(Path('C:/Windows/Fonts')/n) for n in ('msyhbd.ttc','msyh.ttc','simhei.ttf')
          if (Path('C:/Windows/Fonts')/n).is_file())
TINT={'护盾电':'#79ACFF','武器电':'#FFA87C','门锁':TEAL,'外灯':YELLOW,
      '申请起降':TEAL,'量子驱动':LILAC,'扫描脉冲':TEAL,
      '星图':LILAC,'手电':YELLOW,'任务':TEAL,'心率':'#FF7F9C',
      '耗材1':ORANGE,'耗材2':ORANGE,'耗材3':ORANGE,'采矿改件':ORANGE,
      '扫描':TEAL,'复位云台':TEAL,'导弹':YELLOW}
TITLE={'引擎电':'引擎供电','武器电':'武器供电','护盾电':'护盾供电','扫描脉冲':'雷达脉冲',
       '矢量耦合':'飞行耦合','扫描':'目标扫描','申请起降':'呼叫空管','复位云台':'云台复位',
       '聚焦加':'聚焦＋','聚焦减':'聚焦－','抛货':'抛弃危货','弹射':'紧急弹射','自毁':'飞船自毁'}
@lru_cache(maxsize=96)
def _font(px,num):
    return ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf' if num else FONT,px*S)

def _label(d,x,y,s,width,height,c=PALE,num=False):
    for n in range(height,6,-1):
        f=_font(n,num)
        l,t,r,b=d.textbbox((0,0),s,font=f)
        if r-l <= width*S and b-t <= height*S:
            break
    d.text((round(x*S-(l+r)/2),round(y*S-(t+b)/2)),s,fill=c,font=f)

def _xy(*vals):
    return tuple(round(k*S) for k in vals)

@lru_cache(maxsize=160)
def _draw(label,value,a):
    """64x44 drawing grid."""
    im=Image.new('RGBA',(64*S,44*S))
    d=ImageDraw.Draw(im)
    w=PALE
    def line(*points,c=w,t=3):
        d.line([_xy(x,y) for x,y in points],c,width=round(t*S),joint='curve')
    def poly(*points,c=w):
        d.polygon([_xy(x,y) for x,y in points],c)
    def circle(x,y,r,c=w,t=0):
        q=_xy(x-r,y-r,x+r,y+r)
        if t: d.ellipse(q,outline=c,width=round(S*t))
        else: d.ellipse(q,fill=c)
    def box(x,y,x1,y1,c=w,r=1,edge=0):
        q=_xy(x,y,x1,y1)
        if edge: d.rounded_rectangle(q,r*S,outline=c,width=round(S*edge))
        else:d.rounded_rectangle(q,r*S,fill=c)
    def arc(x,y,r,start,end,c=w,t=3):
        d.arc(_xy(x-r,y-r,x+r,y+r),start,end,fill=c,width=round(S*t))
    def bolt(x,y,s=1):
        poly(*[(x+i*s,y+j*s) for i,j in [(0,0),(8,0),(1,11),(8,11),(-5,28),(-2,16),(-9,16)]],c=YELLOW)
    if label=='护盾电':
        line((32,3),(51,9),(49,23),(44,32),(32,41),(20,32),(15,23),(13,9),(32,3),c=a,t=3.5)
        bolt(32,10,.9)
    elif label=='引擎电':
        poly((18,12),(34,8),(42,13),(42,31),(34,36),(18,32),c=a)
        line((22,12),(22,32),c=NAVY,t=2)
        line((35,9),(35,34),c=NAVY,t=2)
        for x,y in ((1,16),(6,22),(1,28)):line((x,y),(14,y),t=2.6)
        bolt(54,8)
    elif label=='武器电':
        poly((7,28),(16,19),(30,19),(39,27),(39,34),(7,34),c=a)
        line((19,19),(8,6),t=4);line((28,19),(17,6),t=4)
        box(14,36,33,40,a)
        circle(23,27,4,NAVY);bolt(52,8)
    elif label=='外灯':
        line((27,7),(39,7),(49,11),(55,20),(55,24),(49,33),(39,37),(27,37),
             (24,28),(24,16),(27,7),t=3.5)
        line((33,11),(31,22),(33,33),c=a,t=3)
        for y in (9,17,25,33):line((5,y+3),(19,y),c=a,t=3)
    elif label=='门锁':
        if value in ('已解锁','未锁','解锁','已开'):
            arc(42,15,12,175,365,c=w,t=4)
            line((32,14),(32,22),t=4)
        else:
            arc(32,15,12,175,365,c=w,t=4)
            line((22,14),(22,21),t=4);line((42,14),(42,21),t=4)
        box(14,17,50,42,c=a,r=4)
        circle(32,27,4,c=NAVY);box(30,29,34,36,NAVY)
    elif label=='舱门':
        opened=value=='已开'
        line((6,40),(6,4),(58,4),(58,40),c=w,t=3)
        for flip in (False,True):
            def xx(x): return 64-x if flip else x
            e=17 if opened else 30
            poly((xx(10),9),(xx(e),9),(xx(e),39),(xx(10),39),c=a)
            x=21 if opened else 17
            step=7 if opened else -7
            line((xx(x+step),17),(xx(x),24),(xx(x+step),31),c=w if opened else NAVY,t=3)
    elif label=='起落架':
        line((9,4),(55,4),t=3.8)
        line((32,5),(32,31),c=a,t=4)
        line((14,5),(32,22),(50,5),t=2.8)
        line((20,31),(44,31),c=a,t=3)
        for x in (20,44):
            box(x-6,21,x+6,41,w,r=5)
            box(x-2,26,x+2,36,NAVY,r=2)
    elif label=='申请起降':
        for r in (10,17,24):arc(32,26,r,222,318,c=a,t=3)
        circle(32,26,4)
        line((25,42),(32,27),(39,42),t=3)
        line((25,37),(39,37),t=2)
    elif label in ('弹射','紧急撤离'):
        line((9,10),(14,33),(39,33),t=4)
        circle(21,12,5,c=a)
        line((21,20),(23,26),(36,26),(41,39),c=a,t=5)
        if label=='弹射':
            line((38,15),(48,5),(58,15),c=a,t=4)
            line((48,6),(48,24),c=a,t=4)
        else:
            line((34,12),(59,12),t=4)
            line((50,3),(59,12),(50,21),t=4)
    elif label=='自毁':
        poly((32,2),(61,40),(3,40),c=a)
        poly((32,9),(54,37),(10,37),c=NAVY)
        line((25,19),(39,33),c=a,t=4);line((25,33),(39,19),c=a,t=4)
    elif label=='抛货':
        for x,y in ((14,3),(5,23),(25,23)):
            box(x,y,x+17,y+17,c=a,r=1,edge=2.5)
            line((x+2,y+2),(x+15,y+15),c=a,t=2)
            line((x+2,y+15),(x+15,y+2),c=a,t=2)
        line((53,6),(53,34),t=3.5);poly((44,28),(62,28),(53,40))
    elif label=='矢量耦合':
        arc(26,22,19,38,322,c=a,t=3.7)
        circle(26,22,6,w,3)
        line((32,22),(58,22),t=3.5)
        line((49,13),(58,22),(49,31),t=3.5)
    elif label=='量子驱动':
        arc(33,22,21,-68,68,c=a,t=3)
        for x,y in ((8,9),(2,16),(6,29),(11,36)):line((x,y),(x+13,y),c=a,t=2.7)
        poly((20,4),(51,22),(20,40),(28,22))
        poly((28,14),(43,22),(28,30),(32,22),c=NAVY)
        circle(55,22,3.5,c=a)
    elif label=='扫描脉冲':
        for r in (12,20):
            for start in (-60,120):arc(32,22,r,start,start+120,c=a,t=3)
        circle(32,22,5)
        line((32,22),(47,5),t=2.5)
    elif label=='扫描':
        for x,dx in [(8,1),(56,-1)]:
            for y,dy in [(5,1),(39,-1)]:
                line((x+dx*11,y),(x,y),(x,y+dy*9),c=w,t=3)
        for y in (12,17,27,32):line((16,y),(48,y),c='#258579',t=1.6)
        line((3,22),(61,22),c=a,t=4)
    elif label in ('聚焦加','聚焦减'):
        circle(27,19,16,w,3)
        line((38,30),(52,42),t=5)
        line((18,19),(36,19),c=a,t=3.5)
        if label=='聚焦加':line((27,10),(27,28),c=a,t=3.5)
    elif label=='腕机':
        box(22,1,42,43,a,4)
        box(12,6,52,38,NAVY,8)
        box(14,7,50,37,w,6,3)
        for x in (21,30,39):
            for y in (15,23):box(x,y,x+5,y+5,a,1)
        box(51,15,54,25,w)
    elif label=='星图':
        line((32,2),(48,11),(48,32),(32,42),(16,32),(16,11),(32,2),c=a,t=2.7)
        poly((32,7),(35,18),(46,22),(35,25),(32,37),(29,25),(18,22),(29,18))
        circle(32,22,3,NAVY)
    elif label=='手电':
        box(23,6,32,38,c=w,r=2)
        poly((33,9),(41,15),(56,15),(56,29),(41,29),(33,35),c=a)
        box(42,20,49,24,NAVY)
        for y in (7,22,37):line((7,y),(19,15+(y-7)*.45),t=3,c=YELLOW)
    elif label=='飞行员':
        circle(32,13,11,w)
        box(24,9,40,15,NAVY,r=2)
        line((25,11),(38,11),c=a,t=2)
        poly((11,40),(12,32),(23,26),(32,33),(41,26),(52,32),(53,40),c=a)
    elif label=='任务':
        box(15,5,49,42,w,4,3)
        box(23,1,41,10,a,3)
        for y in (17,24,31):
            line((21,y),(25,y),t=3,c=a);line((29,y),(42,y),t=2.5)
    elif label=='心率':
        line((2,23),(15,23),(21,12),(30,39),(38,4),(44,23),(62,23),t=4,c=a)
    elif label.startswith('耗材'):
        box(4,10,13,34,w,2)
        box(13,5,34,39,a,4)
        box(16,10,24,34,NAVY,2)
        for y in (12,21,30):line((16,y),(23,y),c=w,t=2)
        box(32,11,38,33,a,2)
        _label(d,51,22,label[-1],21,33,w,True)
    elif label=='采矿改件':
        box(24,2,40,12,a,2)
        poly((26,12),(38,12),(35,21),(29,21),c=w)
        line((32,22),(32,32),c=a,t=3)
        for x,y in ((16,19),(12,29),(48,19),(52,29)):
            line((x,y),((x+32)/2,(y+33)/2),c=w,t=2.6)
        poly((5,42),(12,35),(23,32),(29,37),(37,35),(45,31),(58,42),c=a)
    elif label=='复位云台':
        circle(32,22,4,c=w)
        arc(32,22,18,25,322,c=a,t=3.2)
        poly((49,20),(36,15),(49,6),c=a)
        line((4,22),(22,22),t=2.5);line((42,22),(60,22),t=2.5)
        line((32,1),(32,13),t=2.5);line((32,31),(32,43),t=2.5)
    elif label=='导弹':
        poly((32,1),(38,12),(38,33),(26,33),(26,12),c=a)
        poly((26,20),(17,31),(17,40),(26,33))
        poly((38,20),(47,31),(47,40),(38,33))
        line((28,14),(36,14),c=NAVY,t=3)
        line((28,38),(36,38),c=a,t=3)
    return im

@lru_cache(maxsize=256)
def _tile(label,kind,value,sub,accent,armed):
    danger=kind=='danger'
    offline=kind=='wait'
    inactive=offline or value in ('不支持','无数据','不可用','—','已关','已收起') or sub in ('不支持','离线','数据过期','未开放')
    urgent=accent.lower() in ('#ff6068','#ffbf4a')
    col=GRAY if inactive else TINT.get(label,SKY)
    if danger:col=YELLOW if armed else RED
    if (kind=='annunciator' or label=='心率') and not inactive:col=accent
    data=kind in ('gauge','annunciator') or label in ('飞行员','任务')
    bg=('#49270c' if armed else '#300f1b') if danger else ('#071421' if data else '#0b1f32')
    img=Image.new('RGB',(100*S,100*S),'#050c15')
    d=ImageDraw.Draw(img)
    def box(x0,y0,x1,y1,fill,r=3):
        d.rounded_rectangle(_xy(x0,y0,x1,y1),radius=r*S,fill=fill)
    box(2,2,98,98, col if danger else '#27435b',9)
    box(5 if armed else 3,5 if armed else 3,95 if armed else 97,95 if armed else 97,bg,8)
    for x,sx in ((5,1),(95,-1)):
        for y,sy in ((5,1),(95,-1)):
            d.line((_xy(x,y+sy*10),_xy(x,y+sy*3),_xy(x+sx*3,y),_xy(x+sx*10,y)),fill=col,width=2*S)
    def paste(cx,cy,h):
        shape=_draw(label,value if label in ('门锁','舱门') else '',col)
        if h!=44:shape=shape.resize(_xy(64*h/44,h),Image.Resampling.LANCZOS)
        img.paste(shape,(round(cx*S-shape.width/2),round(cy*S-shape.height/2)),shape)
    title=TITLE.get(label,label)
    if danger:
        paste(50,23,33)
        _label(d,50,51,title,85,20)
        box(10,65,90,91,col,4)
        if armed:caption='再按确认'
        elif inactive:caption=sub or value
        else:caption='已锁'
        _label(d,50,78,caption,76,18,NAVY)
    elif data and not offline:
        paste(21,21,21)
        _label(d,65,21,title,54,17)
        numeric=all(ch in '0123456789./' for ch in value)
        _label(d,50,54,value,86,31,accent if urgent or inactive or label=='心率' else PALE,numeric)
        _label(d,50,83,sub or ('告警' if kind=='annunciator' else '只读'),84,15,col)
    elif kind=='trigger' and value=='就绪' and sub=='短按':
        paste(50,32,44)
        _label(d,50,74,title,85,24)
    else:
        paste(50,25,36)
        _label(d,50,55,title,86,21)
        if sub=='不支持':caption='不支持'
        elif value=='按住中':caption='松开发送'
        elif value=='就绪':caption=sub
        else:caption=value
        band=GRAY if inactive else (accent if urgent or kind=='toggle' else col)
        box(10,70,90,93,band,5)
        _label(d,50,81.5,caption,75,18,NAVY)
    return img.resize((100,100),Image.Resampling.LANCZOS)

def render_symbol(vis):
    label=vis.get('label')
    kind=vis.get('kind')
    if label not in REF or vis.get('emote') or kind not in ('toggle','danger','trigger','special','gauge','annunciator','wait'):
        return None
    return _tile(label,kind,str(vis.get('value') or '—'),str(vis.get('sub') or ''),
                 vis.get('color') or SKY,bool(vis.get('armed'))).copy()

