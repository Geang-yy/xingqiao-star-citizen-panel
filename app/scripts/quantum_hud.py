"""Passive next-hop indicator. All geometry is in the selected client's viewport."""
import ctypes as C
from ctypes import wintypes as W
import math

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
    margin=12*size if edge else 0
    lens=h*.5/math.tan(math.radians(fov)*.5)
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
            ice.arc([pt(-18,-18),pt(18,18)],a+19,a+71,255,width=max(1,round(1.8*unit)))
            rad=math.radians(a)
            co,si=math.cos(rad),math.sin(rad)
            gold.line([pt(20*co+y*si,20*si-y*co) for y in (-3,3)],255,width=round(2*unit))
            gold.line([pt(k*co,k*si) for k in (15,20)],255,width=round(2*unit))
    else:
        rad=math.radians(heading)
        co,si=math.cos(rad),math.sin(rad)
        def rotated(x,y):return pt(x*co-y*si,x*si+y*co)
        ice.line([rotated(-11,-8),rotated(-3,0),rotated(-11,8)],255,width=round(2.1*unit),joint='curve')
        gold.polygon([rotated(16,0),rotated(-1,12),rotated(5,0),rotated(-1,-12)],fill=255)
    mask=stroke.copy()
    mask.paste(255,mask=accent)
    image=Image.new('RGBA',stroke.size)
    for color,alpha in [((73,168,255),mask.filter(ImageFilter.GaussianBlur(2.35*unit))),
                        ((3,13,31),mask.filter(ImageFilter.GaussianBlur(.88*unit)).point(lambda n:min(211,6*n))),
                        ((146,213,255),stroke),((255,208,96),accent)]:
        layer=Image.new('RGBA',stroke.size,color)
        layer.putalpha(alpha)
        image=Image.alpha_composite(image,layer)
    return image.resize((size,size),Image.Resampling.LANCZOS).convert('RGBa').tobytes('raw','BGRa')

def present(handle,x,y,size,pixels):
    dc=createDC(None)
    if not dc:raise OSError('HUD memory DC')
    buf=P()
    info=struct.pack('<IiiHHIIiiII',40,size,-size,1,32,0,0,0,0,0,0)
    bitmap=dib(dc,info,0,C.byref(buf),None,0)
    try:
        if not bitmap or not buf.value:raise OSError('HUD bitmap')
        C.memmove(buf,pixels,len(pixels))
        previous=select(dc,bitmap)
        try:
            dst=W.POINT(x,y)
            extent=W.SIZE(size,size)
            src=W.POINT(0,0)
            blend=(C.c_ubyte*4)(0,0,255,1)
            if not update(handle,None,C.byref(dst),C.byref(extent),dc,C.byref(src),0,C.byref(blend),2):
                raise OSError('HUD present')
        finally:select(dc,previous)
    finally:
        if bitmap:delete(bitmap)
        deleteDC(dc)

class Overlay:
    def __init__(self,root):
        self.handle=None
        self.shown=False
        self.reset()

    def reset(self):
        self.last=self.goal=self.smooth=self.target=None
        self.rect=None
        self.edge=False

    def hide(self):
        if self.shown:
            user.ShowWindow(self.handle,0)
            self.shown=False
            self.reset()

    def close(self):
        self.hide()
        if self.handle:
            destroy(self.handle)
            self.handle=None

    def paint(self,rect,packet):
        left,top,w,h=rect
        title,cam,fov,vector,_,_=packet
        reset=title!=self.target or rect!=self.rect
        x,y,d,angle,s=project(cam,fov,vector,w,h,self.edge and not reset)
        self.edge=d is not None
        self.target=title
        self.rect=rect
        # CamDir is quantised to degrees. Suppress subpixel noise, ease small
        # steps and snap on large moves. Never interpolate between two legs.
        if reset or math.hypot(x-self.goal[0],y-self.goal[1])>2*s:self.goal=(x,y)
        x,y=self.goal
        if reset or math.hypot(x-self.smooth[0],y-self.smooth[1])>65*s:
            self.smooth=(x,y)
        else:
            self.smooth=tuple(a+.56*(b-a) if abs(a-b)>1 else b for a,b in zip(self.smooth,self.goal))
        size=2*round(29*s)
        heading=None if d is None else round(math.degrees(d)/5)*5%360
        xy=(left+round(self.smooth[0])-size//2,top+round(self.smooth[1])-size//2)
        sig=(xy,size,heading)
        if sig==self.last:return
        if not self.handle:
            # NOACTIVATE | LAYERED | TOOLWINDOW | TRANSPARENT | TOPMOST
            hnd=create(0x80800a8,'STATIC','',0x80000000,*xy,size,size,None,None,None,None)
            if not hnd:raise OSError('HUD window')
            self.handle=W.HWND(hnd)
        if not self.last or sig[1:]!=self.last[1:]:
            present(self.handle,*xy,size,icon(size,heading))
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
    title,cam,fov,vec,meters,via=data
    def finite(v):return type(v) in (int,float) and math.isfinite(v)
    if not isinstance(title,str) or not title.isprintable() or not 0<len(title)<=54:raise ValueError()
    if not isinstance(cam,list) or len(cam)!=3 or not all(finite(n) and abs(n)<=180 for n in cam):raise ValueError()
    if not isinstance(vec,list) or len(vec)!=3 or not all(finite(n) and abs(n)<1e12 for n in vec):raise ValueError()
    if not finite(fov) or not 1<=fov<=179 or type(via)!=bool:raise ValueError()
    if not finite(meters) or meters<50 or abs(math.hypot(*vec)-meters)>1:raise ValueError()
    return seq,data
