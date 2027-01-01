"""Read-only cockpit navigation for the Star Citizen surface marker.
Logical coordinates use a 1672 x 940 design frame. Sprites stay small at 4K.
"""
from functools import lru_cache
import math
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import quantum_hud as q

MINT=(129,255,233,255)
GOLD=(255,209,74,255)
PALE=(218,255,250,255)
SHADE=(4,17,26,182)
FONT_DIR=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
FACES={'ui':('msyhbd.ttc','msyh.ttc','simhei.ttf','simsun.ttc','Dengb.ttf'),
       'fig':('segoeuisb.ttf','msyhbd.ttc','arialbd.ttf','segoeui.ttf')}

@lru_cache(64)
def face(size,style='ui'):
    for f in FACES[style]:
        try:return ImageFont.truetype(str(FONT_DIR/f),size,layout_engine=ImageFont.Layout.BASIC)
        except OSError:pass
    return ImageFont.load_default(size=size)

def fit(x,lo,hi):
    return max(lo,min(hi,x))

def distance(m):
    return f'{m} m' if m<1000 else (f'{m/1000:.2f} km' if m<100000 else f'{m/1000:,.1f} km')

class Pen:
    """Subpixel linework. Photometric keylines, no opaque card or backdrop."""
    def __init__(self,w,h,s,fine=2):
        self.s=s; self.k=fine
        self.width,self.height=round(w*s),round(h*s)
        self.im=Image.new('RGBA',(self.width*fine,self.height*fine))
        self.ink=ImageDraw.Draw(self.im)
    def n(self,x):return round(self.s*self.k*x)
    def xy(self,x,y):return self.n(x),self.n(y)
    def widthof(self,text,size,style='ui'):
        return face(self.n(size),style).getlength(text)/(self.s*self.k)
    def text(self,x,y,text,size,col=MINT,align='c',style='ui'):
        f=face(max(8,self.n(size)),style)
        box=f.getbbox(text)
        off=(box[0]+box[2])/2 if align=='c' else box[2] if align=='r' else box[0]
        point=self.n(x)-round(off),self.n(y)-round((box[1]+box[3])/2)
        self.ink.text(point,text,font=f,fill=col,stroke_width=max(1,self.n(.8)),stroke_fill=(2,18,25,140))
    def line(self,points,width=2,col=MINT):
        self.ink.line([self.xy(*p) for p in points],fill=col,width=max(1,self.n(width)),joint='curve')
    def disc(self,x,y,r,col=MINT,width=None):
        box=self.xy(x-r,y-r)+self.xy(x+r,y+r)
        if width:self.ink.ellipse(box,outline=col,width=max(1,self.n(width)))
        else:self.ink.ellipse(box,fill=col)
    def polygon(self,points,col=MINT):
        self.ink.polygon([self.xy(*p) for p in points],fill=col)
    def done(self):
        img=self.im if self.k==1 else self.im.resize((self.width,self.height),Image.Resampling.LANCZOS)
        # Small soft dark halo stays legible on sunlit snow and dark terrain.
        a=img.getchannel('A').filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(max(1,self.s*1.55)))
        shadow=Image.new('RGBA',img.size,SHADE)
        shadow.putalpha(a.point(lambda n:n*0.78))
        shadow.alpha_composite(img)
        return shadow

@lru_cache(5)
def wordmark(s):
    p=Pen(246,50,s)
    p.polygon([(8,37),(26,12),(44,37),(30,31),(26,25),(22,31)])
    p.text(58,25,'星 桥',24,align='l')
    p.line([(142,37),(150,13)],2.4)
    p.text(175,25,'轰 炸',24,align='l')
    return p.done()

@lru_cache(5)
def wings(s):
    p=Pen(112,66,s)
    p.line([(8,33),(46,33)],3);p.line([(66,33),(104,33)],3)
    p.line([(56,7),(56,18)],2.4);p.disc(56,33,11,width=3.1)
    return p.done()

def over(template,s):
    # Dynamic numbers are hinted by FreeType at pixel size. Reuse the
    # antialiased fixed chrome and never re-blur a full instrument per fix.
    pen=Pen.__new__(Pen)
    pen.s=s;pen.k=1
    pen.im=template.copy()
    pen.ink=ImageDraw.Draw(pen.im)
    return pen

@lru_cache(4)
def scale_tape(s):
    p=Pen(466,82,s)
    p.line([(225,10),(233,18),(241,10)],3.7)
    for i in range(-15,16):
        x=233+i*13
        if i%3==0:p.line([(x,60),(x,75 if i%15==0 else 69)],1.9 if i%15==0 else 1.5)
    return p.done()

@lru_cache(10)
def compass(s,heading):
    p=over(scale_tape(s),s)
    for i in (-15,0,15):
        p.text(233+i*13,41,f'{(heading+i)%360:03d}',23,style='fig')
    return p.im

@lru_cache(6)
def rail_chrome(s,left):
    p=Pen(225,88,s)
    for i in range(7):
        y=11+i*11;length=15 if i in (0,6) else 10
        p.line([(10,y),(10+length,y)] if left else [(215,y),(215-length,y)],1.8)
    x,a=(46,'l') if left else (179,'r')
    p.text(x,27,'航速' if left else '离地',20,align=a)
    return p.done()

@lru_cache(12)
def gauge(s,left,value):
    readout=f'{value} m/s' if left else distance(value)
    p=over(rail_chrome(s,left),s)
    x,a=(46,'l') if left else (179,'r')
    p.text(x,58,readout,27 if len(readout)<=10 else 24,align=a,style='fig')
    return p.im

@lru_cache(22)
def beacon(s,edge):
    p=Pen(90,90,s)
    if edge is None:
        p.line([(45,26),(64,45),(45,64),(26,45),(45,26),(47,28)],2.8,GOLD)
        for a,b in [(0,1),(0,-1),(-1,0),(1,0)]:
            p.line([(45+a*26,45+b*26),(45+a*36,45+b*36)],2.1,GOLD)
        p.disc(45,45,2.8,GOLD)
    else:
        theta=math.radians(edge)
        a,b=math.cos(theta),math.sin(theta)
        def turn(x,y):return 45+x*a-y*b,45+x*b+y*a
        p.polygon([turn(21,0),turn(-9,-17),turn(-2,0),turn(-9,17)],GOLD)
        p.line([turn(-17,-12),turn(-11,0),turn(-17,12)],2.3,GOLD)
    return p.done()

@lru_cache(8)
def wave(s,phase):
    p=Pen(166,166,s,1 if s>=1.7 else 2)
    r=24+51*(1-(1-phase/24)**2)
    p.disc(83,83,r+1,SHADE,width=4.5)
    p.disc(83,83,r,GOLD,width=2.8)
    img=p.im if p.k==1 else p.im.resize((p.width,p.height),Image.Resampling.LANCZOS)
    return fade(img,(24-phase)/24)

@lru_cache(6)
def leader(s,title,right,back):
    p=Pen(324,80,s)
    start=91 if right else 233
    align='l' if right else 'r'
    x=lambda x:x if right else 324-x
    p.line([(x(8),51),(x(34),34),(x(77),34)],1.8,GOLD)
    prefix='后方 · ' if back else ''
    shown=title
    while len(shown)>1 and p.widthof(prefix+shown+('…' if shown!=title else ''),20)>221:shown=shown[:-1]
    p.text(start,22,prefix+shown+('…' if shown!=title else ''),20,GOLD,align)
    return p.done()

@lru_cache(7)
def callout(s,title,meters,right,back):
    p=over(leader(s,title,right,back),s)
    p.text(91 if right else 233,55,distance(meters),30,GOLD,'l' if right else 'r','fig')
    return p.im

@lru_cache(12)
def caption(s,stage):
    label={'near':'接近标记点','arrive':'已到达','passed':'已飞越标记点'}[stage]
    col=GOLD if stage=='arrive' else MINT
    text=' '.join(label)
    p=Pen(384,72,s)
    x=192-(p.widthof(text,30)+82)/2
    if stage=='near':
        for i,h in enumerate([9,18,34,22,15,11,8]):
            p.line([(x+4+i*9,36-h/2),(x+4+i*9,36+h/2)],4,col)
    elif stage=='arrive':
        p.disc(x+35,36,19,col,width=2.6)
        p.line([(x+25,36),(x+32,43),(x+45,29)],3.1,col)
    else:
        for dx in (17,34):
            p.line([(x+dx,23),(x+dx+13,36),(x+dx,49)],3.5,col)
    p.text(x+82,36,text,30,col,'l')
    return p.done()

@lru_cache(12)
def fallback(s,meters,ready):
    p=Pen(372,43,s)
    label='地表距离  '+distance(meters) if ready else '等待投影  ·  '+distance(meters)
    p.text(186,21,label,19,GOLD)
    return p.done()

def fade(img,alpha):
    if alpha>=1:return img
    out=img.copy()
    out.putalpha(img.getchannel('A').point(lambda v:v*fit(alpha,0,1)))
    return out

@lru_cache(12)
def dim(s,stage,opacity):
    return fade(caption(s,stage),opacity/18)

@lru_cache(16)
def guide(dx,dy,s):
    # Subdivide long diagonals. No full-viewport bitmap is allocated.
    n=math.hypot(dx,dy)
    if n<72*s:return ()
    ux,uy=dx/n,dy/n
    margin=round(5*s)+2
    out=[]
    start=max(23*s,40*s*(1-abs(uy)))
    step=21*s
    while start<n-42*s:
        stop=min(n-42*s,start+max(1,int(320/step))*step)
        x=int(min(start*ux,stop*ux))-margin;y=int(min(start*uy,stop*uy))-margin
        w=int(abs((stop-start)*ux))+2*margin+2;h=int(abs((stop-start)*uy))+2*margin+2
        im=Image.new('RGBA',(w,h))
        ink=ImageDraw.Draw(im)
        t=start
        while t<stop-.25:
            end=min(n-42*s,t+10*s)
            line=[(round(v*ux)-x,round(v*uy)-y) for v in (t,end)]
            ink.line(line,fill=(7,23,27,123),width=max(2,round(3.2*s)))
            ink.line(line,fill=(144,255,233,224),width=max(1,round(1.5*s)))
            t+=step
        out.append((x,y,im))
        start=stop
    return tuple(out)

class Scene:
    """Identical sprite composition for the game window and the offline player."""
    def __init__(self):
        self.aim=q.Aim()
        self.reset()
    def reset(self):
        self.aim.reset()
        self.received=self.packet=None
        self.right=True
    def parts(self,rect,p,now):
        left,top,w,h=rect
        if min(w,h)<320:return []
        # Never grow on ultrawide displays just because the width changes.
        s=round(fit(min(w/1510,h/940),.50,2.35),2)
        _,stage,meters,(speed,radar,head),nav,age,name=p
        if self.packet is not p:
            self.received=now;self.packet=p
        elapsed=age+max(0,now-self.received)*1000
        out=[]
        def add(tag,img,x,y,center=False):
            if center:x-=img.width*.5;y-=img.height*.5
            xx,yy=round(fit(x,0,w-img.width)),round(fit(y,0,h-img.height))
            out.append((tag,left+xx,top+yy,img))
        mid=w*.50;origin=h*.398
        banner_y=h*.765
        pos=None
        if nav:
            self.aim.position(rect,nav,now)
            x,y=self.aim.smooth
            edge=self.aim.heading
            rear=edge is not None and getattr(self.aim,'angle',0)>90
            if edge is not None:
                # A point directly astern has no reliable left/right component.
                if self.aim.angle>176:edge=90;x=mid;y=h
                x=fit(x,w*.056,w*.944);y=fit(y,h*.112,h*.888)
                if abs(x-mid)<210*s:y=max(y,h*.18)
                if x<295*s:y=max(y,110*s)
            pos=x,y
            if abs(x-mid)<240*s and abs(y-banner_y)<95*s:banner_y=h*.65
            if abs(x-mid)<220*s and abs(y-banner_y)<80*s:banner_y=h*.83
            if edge is None:
                for i,(u,v,dash) in enumerate(guide(round(x-mid),round(y-origin),s)):
                    add('guide'+str(i),dash,mid+u,origin+v)
        else:
            self.aim.reset()
            self.right=True
        if not pos or pos[0]>286*s or pos[1]>113*s:
            add('title',wordmark(s),31*s,24*s)
        if head is not None and (not pos or abs(x-mid)>280*s or y>155*s):
            add('course',compass(s,head%360),mid,74*s,True)
        rail=min(w*.15,320*s)
        if speed is not None and (not pos or abs(y-.46*h)>92*s or x>rail+276*s):
            add('speed',gauge(s,True,speed),rail-10*s,.46*h-44*s)
        if radar is not None and (not pos or abs(y-.46*h)>92*s or x<w-rail-276*s):
            add('radar',gauge(s,False,radar),w-rail-215*s,.46*h-44*s)
        if not pos or math.hypot(x-mid,y-origin)>54*s:
            add('datum',wings(s),mid,origin,True)
        if pos:
            if stage=='arrive' and 0<=elapsed<1050:
                add('ripple',wave(s,min(23,int(elapsed*24/1050))),x,y,True)
            add('point',beacon(s,edge),x,y,True)
            # Face the available space, keeping leader lines clear of the datum.
            if x+365*s>w:self.right=False
            elif x<365*s:self.right=True
            elif x<mid-65*s and x>mid-365*s:self.right=False
            elif x>mid+65*s or x<mid-418*s:self.right=True
            right=self.right
            label=callout(s,name,meters,right,rear)
            add('label',label,x+(32*s if right else -32*s-label.width),y-label.height*.5)
        if stage!='track':
            fade_ms={'near':None,'arrive':3400,'passed':3000}[stage]
            alpha=18 if not fade_ms else round(fit((fade_ms-elapsed)/730,0,1)*18)
            if alpha:add('caption',dim(s,stage,alpha),mid,banner_y,True)
        if not pos:add('distance',fallback(s,meters,meters<50),mid,h*.825,True)
        return out

class Window:
    """One small click-through, no-activate alpha surface; no game process hooks."""
    def __init__(self):
        self.handle=self.at=self.image=None
    def hide(self):
        if self.at is not None:
            q.user.ShowWindow(self.handle,0)
            self.at=self.image=None
    def close(self):
        self.hide()
        if self.handle:q.destroy(self.handle)
        self.handle=None
    def put(self,x,y,img):
        if not self.handle:
            handle=q.create(0x80800a8,'STATIC','',0x80000000,x,y,*img.size,None,None,None,None)
            if not handle:raise OSError('HUD window')
            self.handle=q.W.HWND(handle)
        if self.image is not img:
            q.present(self.handle,x,y,img.size,img.convert('RGBa').tobytes('raw','BGRa'))
        elif self.at!=(x,y) and not q.user.SetWindowPos(self.handle,None,x,y,0,0,0x15):
            raise OSError('HUD positioning')
        if self.at is None:q.user.ShowWindow(self.handle,4)
        self.at=(x,y);self.image=img

class Layers:
    def __init__(self):
        self.scene=Scene()
        self.windows={}
        self.visible=False
    def paint(self,rect,p,now):
        active=set()
        self.visible=True
        for tag,x,y,img in self.scene.parts(rect,p,now):
            if tag not in self.windows:self.windows[tag]=Window()
            self.windows[tag].put(x,y,img)
            active.add(tag)
        for tag,window in self.windows.items():
            if tag not in active:window.hide()
    def hide(self):
        if not self.visible:return
        self.visible=False
        for w in self.windows.values():w.hide()
        self.scene.reset()
    def close(self):
        for w in self.windows.values():w.close()
        self.windows.clear()
        self.hide()
