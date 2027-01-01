"""Passive next-hop indicator. All geometry is in the selected client's viewport."""
import ctypes as C
from ctypes import wintypes as W
import math
import time

def project(cam,fov,vector,w,h,edge=False):
    # XYZ Euler angles, positive Y forward. Invert the camera rotation,
    # including roll, before the perspective divide. FOV is vertical.
    x,y,z=map(math.radians,cam)
    cx,cy,cz=map(math.cos,(x,y,z))
    sx,sy,sz=map(math.sin,(x,y,z))
    a,b,c=vector
    a,b=a*cz+b*sz,b*cz-a*sz
    a,c=a*cy-c*sy,c*cy+a*sy
    front,up=b*cx+c*sx,c*cx-b*sx
    angle=math.degrees(math.atan2(math.hypot(a,up),front))
    size=max(.80,min(h/1000,w/1000,1.55))
    xlim,ylim=w*.5-36*size,h*.5-36*size
    lens=h*.5/math.tan(math.radians(fov)*.5)
    # A one-degree CamDir step at a screen edge can span many pixels in 4K.
    # Keep the arrow at the rim until the target is comfortably back in view.
    margin=min(.09*h,max(12*size,lens*math.tan(math.radians(1.4))*(1+(max(xlim,ylim)/lens)**2))) if edge else 0
    if front>0:
        u,v=a*lens/front,-up*lens/front
        if abs(u)<=xlim-margin and abs(v)<=ylim-margin:
            return w/2+u,h/2+v,None,angle,size
    if angle>178:a,up=1,0
    factor=min(xlim/max(abs(a),1e-8),ylim/max(abs(up),1e-8))
    return w/2+a*factor,h/2-up*factor,math.atan2(-up,a),angle,size

user=C.WinDLL('user32')
user.GetForegroundWindow.restype=W.HWND
user.GetAncestor.restype=W.HWND
user.SetWindowPos.argtypes=[W.HWND,W.HWND,C.c_int,C.c_int,C.c_int,C.c_int,W.UINT]

def viewport(selected):
    if not selected:return
    hwnd,pid=selected
    h=W.HWND(hwnd)
    if user.GetForegroundWindow()!=hwnd or user.IsIconic(h) or not user.IsWindowVisible(h):return
    owner=W.DWORD()
    user.GetWindowThreadProcessId(h,C.byref(owner))
    p,r=W.POINT(),W.RECT()
    if pid!=owner.value or not user.GetClientRect(h,C.byref(r)) or not user.ClientToScreen(h,C.byref(p)):return
    if r.right>=680 and r.bottom>=400:return p.x,p.y,r.right,r.bottom

# A native layered popup presents a complete premultiplied icon atomically.
# No colour key, background erase, text layout or per-frame child windows.
from functools import lru_cache
import struct
from PIL import Image, ImageDraw, ImageFilter

gdi=C.WinDLL('gdi32',use_last_error=True)
def api(lib,name,result,*args):
    fn=getattr(lib,name)
    fn.restype=result
    fn.argtypes=args
    return fn

P=C.c_void_p
I=C.c_int
U=W.DWORD
create=api(user,'CreateWindowExW',P,U,W.LPCWSTR,W.LPCWSTR,U,I,I,I,I,P,P,P,P)
destroy=api(user,'DestroyWindow',I,P)
update=api(user,'UpdateLayeredWindow',I,P,P,P,P,P,P,U,P,U)
createDC=api(gdi,'CreateCompatibleDC',P,P)
dib=api(gdi,'CreateDIBSection',P,P,P,U,P,P,U)
select=api(gdi,'SelectObject',P,P,P)
delete=api(gdi,'DeleteObject',I,P)
deleteDC=api(gdi,'DeleteDC',I,P)

@lru_cache(maxsize=64)
def icon(size,heading):
    # Two tones distinguish a bearing from the game's own marker. Keep an
    # open central aperture. Draw into one premultiplied, cached bitmap only.
    large=size*4
    unit=large/64
    def pt(x,y):return round(large/2+x*unit),round(large/2+y*unit)
    stroke=Image.new('L',(large,large))
    accent=Image.new('L',stroke.size)
    ice=ImageDraw.Draw(stroke)
    gold=ImageDraw.Draw(accent)
    if heading is None:
        # Alternating short gold tangents and ice-blue corner arcs leave
        # the central icon and space for its outer text unobstructed.
        for a in range(0,360,90):
            ice.arc([pt(-18,-18),pt(18,18)],a+17,a+73,255,width=max(1,round(2*unit)))
            rad=math.radians(a)
            co,si=math.cos(rad),math.sin(rad)
            gold.line([pt(21*co+y*si,21*si-y*co) for y in (-3,3)],255,width=round(2*unit))
            gold.line([pt(k*co,k*si) for k in (14,21)],255,width=round(2*unit))
    else:
        rad=math.radians(heading)
        co,si=math.cos(rad),math.sin(rad)
        def rotated(x,y):return pt(x*co-y*si,x*si+y*co)
        ice.line([rotated(-13,-9),rotated(-4,0),rotated(-13,9)],255,width=round(2.6*unit),joint='curve')
        gold.polygon([rotated(17,0),rotated(-2,13),rotated(4,0),rotated(-2,-13)],fill=255)
    mask=stroke.copy()
    mask.paste(255,mask=accent)
    image=Image.new('RGBA',stroke.size)
    for color,alpha in [((75,193,211),mask.filter(ImageFilter.GaussianBlur(2.05*unit))),
                        ((2,12,19),mask.filter(ImageFilter.GaussianBlur(.98*unit)).point(lambda n:min(238,7*n))),
                        ((146,231,242),stroke),((255,209,104),accent)]:
        layer=Image.new('RGBA',stroke.size,color)
        layer.putalpha(alpha)
        image=Image.alpha_composite(image,layer)
    return image.resize((size,size),Image.Resampling.LANCZOS).convert('RGBa').tobytes('raw','BGRa')

def present(handle,x,y,size,pixels):
    width,height=size if isinstance(size,tuple) else (size,size)
    if not (0 < width <= 4096 and 0 < height <= 4096 and len(pixels)==4*width*height):
        raise ValueError('invalid HUD bitmap')
    dc=createDC(None)
    if not dc:raise OSError('HUD memory DC')
    buf=P()
    info=struct.pack('<IiiHHIIiiII',40,width,-height,1,32,0,0,0,0,0,0)
    bitmap=dib(dc,info,0,C.byref(buf),None,0)
    try:
        if not bitmap or not buf.value:raise OSError('HUD bitmap')
        C.memmove(buf,pixels,len(pixels))
        previous=select(dc,bitmap)
        try:
            dst=W.POINT(x,y)
            extent=W.SIZE(width,height)
            src=W.POINT(0,0)
            blend=(C.c_ubyte*4)(0,0,255,1)
            if not update(handle,None,C.byref(dst),C.byref(extent),dc,C.byref(src),0,C.byref(blend),2):
                raise OSError('HUD present')
        finally:select(dc,previous)
    finally:
        if bitmap:delete(bitmap)
        deleteDC(dc)

# Only these two predefined actions can replace a direction ring. Text and
# size are chosen here so a browser cannot draw arbitrary content in-game.
MARK_LABELS={'near':'接近轰炸点', 'arrive':'已到达轰炸点'}

@lru_cache(maxsize=12)
def mark_icon(size,kind):
    from PIL import ImageFont
    from pathlib import Path
    import os
    w,h=size
    s=h/52
    color=(104,237,214,255) if kind=='near' else (255,209,108,255)
    img=Image.new('RGBA',(w,h))
    ink=ImageDraw.Draw(img)
    fonts=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
    label=MARK_LABELS[kind]
    try:font=ImageFont.truetype(str(fonts/'msyhbd.ttc'),round(20*s))
    except OSError:
        label='NEAR MARK' if kind=='near' else 'MARK REACHED'
        font=ImageFont.load_default(size=round(17*s))
    ink.rounded_rectangle((1,1,w-2,h-2),radius=round(5*s),fill=(4,16,23,223),
                          outline=color[:3]+(208,),width=max(1,round(1.25*s)))
    left=(w-ink.textlength(label,font=font)-34*s)*.5
    x=left+11*s
    y=h/2
    def line(pts):
        ink.line([(round(x+dx*s),round(y+dy*s)) for dx,dy in pts],fill=color,
                 width=max(2,round(2.1*s)),joint='curve')
    if kind=='near':
        line([(0,-10),(10,0),(0,10),(-10,0),(0,-10)])
        ink.ellipse((x-2*s,y-2*s,x+2*s,y+2*s),fill=color)
    else:
        line([(-9,0),(-3,6),(9,-7)])
    box=ink.textbbox((0,0),label,font=font)
    ink.text((round(left+34*s),round((h-box[1]-box[3])/2)),label,fill=color,font=font)
    return img.convert('RGBa').tobytes('raw','BGRa')

def mark_box(rect):
    left,top,w,h=rect
    height=round(max(40,min(88,h*.049,w*.073)))
    width=round(height*4.2)
    return (left+(w-width)//2,top+round(h*.165)),(width,height)

class Aim:
    """Stabilise the display only. Never change a navigation vector or distance."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.packet=self.last_time=self.goal=self.smooth=self.target=None
        self.rect=self.raw=self.previous=self.heading=None
        self.edge=self.pending=False

    def position(self,rect,packet,now):
        left,top,w,h=rect
        title,cam,fov,vector,_,via=packet
        target=(title,via)
        reset=(self.target!=target or self.rect!=rect or
               self.last_time is None or now-self.last_time>.48)
        dt=.03 if reset else min(.12,max(0,now-self.last_time))
        self.last_time=now
        s=max(.80,min(h/1000,w/1000,1.55))
        if reset or packet is not self.packet:
            # Repaints may outnumber captures. Count a measurement only once.
            self.packet=packet
            x,y,d,angle,s=project(cam,fov,vector,w,h,self.edge and not reset)
            lens=h*.5/math.tan(math.radians(fov)*.5)
            offset=math.hypot(x-w*.5,y-h*.5)
            unit=min(.055*h,max(3*s,lens*math.radians(1)*(1+(offset/lens)**2)))
            point=(x,y)
            jump=math.inf if reset else math.dist(self.raw,point)
            # Suppress a single bad OCR frame. A confirmed turn snaps to the
            # second sample instead of sweeping the icon across the screen.
            if not reset and not self.pending and jump>max(9*unit,.19*h):
                self.pending=True
            else:
                self.pending=False
                self.target=target
                self.rect=rect
                self.angle=angle
                self.edge=d is not None
                direction=None if d is None else math.degrees(d)%360
                if reset or direction is None or self.heading is None or abs((direction-self.heading+180)%360-180)>4:
                    self.heading=None if direction is None else round(direction/5)*5%360
                if reset or jump>4*unit:
                    self.goal=self.smooth=point
                    self.previous=None
                else:
                    # When CamDir alternates between two adjacent whole angles,
                    # stabilise at their midpoint. Sustained motion stays live.
                    if (self.previous and .25*unit<jump<1.9*unit and
                            math.dist(self.previous,point)<.25*unit):
                        point=tuple((a+b)*.5 for a,b in zip(self.raw,point))
                    error=math.dist(self.goal,point)
                    if error>max(1.2*s,.07*unit):
                        gain=min(1,.26+.29*max(0,error/unit-.9))
                        self.goal=tuple(a+(b-a)*gain for a,b in zip(self.goal,point))
                    self.previous=self.raw
                self.raw=(x,y)
        gap=math.dist(self.goal,self.smooth)
        tau=.035 if gap>35*s else .075
        gain=1-math.exp(-dt/tau)
        self.smooth=self.goal if gap<.6 else tuple(a+(b-a)*gain for a,b in zip(self.smooth,self.goal))
        size=2*round(29*s)
        xy=(left+round(self.smooth[0])-size//2,top+round(self.smooth[1])-size//2)
        return xy,size,self.heading

class Overlay:
    def __init__(self,root):
        self.handle=None
        self.shown=False
        self.flight=None
        self.aim=Aim()
        self.reset()

    def reset(self):
        self.last=None
        self.aim.reset()

    def hide(self):
        if self.flight:self.flight.hide()
        self._hide_route()

    def _hide_route(self):
        if self.shown:
            user.ShowWindow(self.handle,0)
            self.shown=False
            self.reset()

    def close(self):
        self.hide()
        if self.flight:
            self.flight.close()
            self.flight=None
        if self.handle:
            destroy(self.handle)
            self.handle=None

    def paint(self,rect,packet):
        if len(packet)==7 and packet[0]=='surface-flight':
            self._hide_route()
            if self.flight is None:
                from surface_hud import Layers
                self.flight=Layers()
            self.flight.paint(rect,packet,time.monotonic())
            return
        if self.flight:self.flight.hide()
        marker=len(packet)==2 and packet[0]=='surface-mark'
        if marker:
            self.aim.reset()
            sig=(*mark_box(rect),packet[1])
        else:
            sig=self.aim.position(rect,packet,time.monotonic())
        xy,size,heading=sig
        if sig==self.last:return
        if not self.handle:
            # NOACTIVATE | LAYERED | TOOLWINDOW | TRANSPARENT | TOPMOST
            extent=size if marker else (size,size)
            hnd=create(0x80800a8,'STATIC','',0x80000000,*xy,*extent,None,None,None,None)
            if not hnd:raise OSError('HUD window')
            self.handle=W.HWND(hnd)
        if not self.last or sig[1:]!=self.last[1:]:
            pixels=mark_icon(size,heading) if marker else icon(size,heading)
            present(self.handle,*xy,size,pixels)
        elif not user.SetWindowPos(self.handle,None,*xy,0,0,0x15):
            raise OSError('HUD move')
        if not self.shown:
            user.ShowWindow(self.handle,4)
            self.shown=True
        self.last=sig



def parse(row):
    import json,urllib.parse
    if len(row)>1800:raise ValueError()
    seq,data=json.loads(urllib.parse.unquote(row))
    if type(seq)!=int or seq<=0:raise ValueError()
    if data is None:return seq,None
    if type(data) is not list:raise ValueError()
    if len(data)==2 and data[0]=='surface-mark' and isinstance(data[1],str) and data[1] in MARK_LABELS:
        return seq,data
    def finite(v):return type(v) in (int,float) and math.isfinite(v)
    if len(data)==7 and data[0]=='surface-flight':
        _,stage,arc,instruments,nav,age,name=data
        if stage not in ('track','near','arrive','passed'):raise ValueError()
        if type(arc)!=int or not 0<=arc<=100000000 or type(age)!=int or not 0<=age<=60000:raise ValueError()
        if not isinstance(name,str) or not name.isprintable() or not 0<len(name)<=18:raise ValueError()
        if not isinstance(instruments,list) or len(instruments)!=3:raise ValueError()
        for item,limit in zip(instruments,(99999,9999999,360)):
            if item is not None and (type(item)!=int or not 0<=item<=limit):raise ValueError()
        if nav is not None:
            if not isinstance(nav,list) or len(nav)!=4:raise ValueError()
            data[4]=[name,*nav,False]
            _validate_route(data[4],finite)
        return seq,data
    _validate_route(data,finite)
    return seq,data

def _validate_route(data,finite):
    title,cam,fov,vec,meters,via=data
    if not isinstance(title,str) or not title.isprintable() or not 0<len(title)<=54:raise ValueError()
    if not isinstance(cam,list) or len(cam)!=3 or not all(finite(n) and abs(n)<=180 for n in cam):raise ValueError()
    if not isinstance(vec,list) or len(vec)!=3 or not all(finite(n) and abs(n)<1e12 for n in vec):raise ValueError()
    if not finite(fov) or not 1<=fov<=179 or type(via)!=bool:raise ValueError()
    if not finite(meters) or meters<50 or abs(math.hypot(*vec)-meters)>1:raise ValueError()
