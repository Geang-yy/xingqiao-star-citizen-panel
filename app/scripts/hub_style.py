"""Desktop design system. All drawing is local, at window DPI and never over a live game."""
import math
import random
import tkinter as tk
from functools import lru_cache
from tkinter import ttk

from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageTk

BG = '#070e1c'
PANEL = '#101e35'
DEEP = '#0b172a'
EDGE = '#263b58'
BLUE = '#59b5ff'
AMBER = '#ffca5c'
RED = '#ff5c69'
TEXT = '#edf5ff'
DIM = '#a7bbd5'
MUTED = '#95abc8'
FONT = 'Microsoft YaHei UI'


def px(w, number):
    return round(number * getattr(w._root(), '_xq_scale', 1.0))


def font(w, number=14, bold=False):
    return FONT, -px(w, number), 'bold' if bold else 'normal'


def symbol(name, size, color=BLUE):
    """Draw a vector glyph at 4x for smooth edges, then fit to the widget."""
    n = size * 4
    image = Image.new('RGBA', (n, n))
    d = ImageDraw.Draw(image)
    p = lambda x: round(x * n / 24)
    def line(*points, width=1.75, fill=color):
        d.line(tuple(map(p, points)), fill, p(width), joint='curve')
    def box(a,b,c,e,r=2):
        d.rounded_rectangle(tuple(map(p,(a,b,c,e))),p(r),outline=color,width=p(1.7))
    def circle(a,b,c,e,solid=False,fill=color):
        d.ellipse(tuple(map(p,(a,b,c,e))),fill if solid else None,outline=fill,width=p(1.6))
    if name == 'mark':
        d.arc(tuple(map(p,(1,2.75,23,24))),158,242,BLUE,p(1.2))
        d.arc(tuple(map(p,(1,2.75,23,24))),298,382,BLUE,p(1.2))
        d.polygon(tuple(map(p,(12,1,21,21,12,16.5,3,21))),AMBER)
        line(12,8,12,16,width=1.1,fill='#694313')
        circle(10.7,19,13.3,21.6,True,TEXT)
    elif name == 'mfd':
        box(2,3,22,17,2.5)
        line(7,21,17,21);line(12,17,12,21);line(5,10,8,10,10,7,13,13,15,10,19,10)
    elif name == 'mobile':
        box(2,3,16,18,2)
        d.rectangle(tuple(map(p,(9.5,7,17,19))),fill=(0,0,0,0))
        box(11,8,22,22,2)
        line(15,19,18,19,width=1.4)
        line(5,15,8,15,width=1.4)
    elif name == 'locate':
        circle(4,4,20,20)
        for q in ((12,1,12,6),(12,18,12,23),(1,12,6,12),(18,12,23,12)):
            line(*q)
        circle(10,10,14,14,True)
    elif name == 'squad':
        circle(7.4,3.4,14.6,10.6)
        d.arc(tuple(map(p,(2.8,13,19.2,26))),180,360,fill=color,width=p(1.75))
        d.arc(tuple(map(p,(12,4.3,19.2,11.5))),-74,80,fill=color,width=p(1.75))
        d.arc(tuple(map(p,(11.5,13.2,23,25))),280,357,fill=color,width=p(1.75))
    elif name == 'voice':
        for x,y in [(3,4),(7.5,10),(12,18),(16.5,12),(21,6)]:
            line(x,12-y/2,x,12+y/2,width=2)
    elif name == 'hud':
        line(2,8,2,3,7,3);line(17,3,22,3,22,8)
        line(2,16,2,21,7,21);line(17,21,22,21,22,16)
        line(7,14,12,8,17,14);line(12,9,12,18)
    elif name == 'device':
        box(1,3,23,21)
        for x in (6,12,18):
            for y in (9,15):
                d.rounded_rectangle(tuple(map(p,(x-1.6,y-1.6,x+1.6,y+1.6))),p(.6),fill=color)
    elif name == 'hide':
        line(3,14,3,20,21,20,21,14);line(7,10,12,15,17,10);line(12,14,12,3)
    elif name == 'power':
        d.arc(tuple(map(p,(2,3,22,23))),305,595,color,p(2));line(12,1,12,11,width=2)
    elif name == 'arrow':
        line(8,5,15,12,8,19)
    elif name == 'key':
        circle(2,2,14,14);line(12,12,22,22);line(16,16,19,13);line(19,19,22,16)
    elif name == 'lock':
        box(4,9,20,22);d.arc(tuple(map(p,(7,1,17,16))),180,360,color,p(1.8))
        line(12,14,12,18,width=2)
    elif name == 'heart':
        line(12,21,3,12,2,8,3,5,6,3,9,3,12,6,15,3,18,3,21,5,22,8,21,12,12,21)
    elif name == 'copy':
        box(8,8,21,21);line(5,16,3,16,3,3,16,3,16,5)
    elif name == 'external':
        line(13,3,21,3,21,11);line(21,3,10,14);line(10,5,4,5,4,20,19,20,19,14)
    elif name == 'check':
        line(4,12,10,18,21,6,width=2.5)
    else:
        raise ValueError(name)
    return image.resize((size,size), Image.Resampling.LANCZOS)


def icon(w, name, size=18, color=BLUE):
    root = w._root()
    key = name, px(w,size), color
    if key not in root._xq_icons:
        root._xq_icons[key] = ImageTk.PhotoImage(symbol(*key), master=root)
    return root._xq_icons[key]


def _skin(scale, bg, border, switch=None):
    # Generate the corner treatment once. Tk tiles (rather than scales) an image
    # element's interior, so the flat middle needs to be wide enough for big cards.
    unit = max(1, round(4 * scale))
    w, h = (38, 22) if switch is not None else (32, 32)
    img = Image.new('RGBA', (w*unit,h*unit))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((1,1,w*unit-2,h*unit-2), (h//2 if switch is not None else 8)*unit,
                           bg, border, unit)
    if bg==PANEL and border==EDGE and switch is None:
        # Tk child windows cannot sample the windows behind them. Bake a soft
        # reflection into the nine-slice border instead of making text translucent.
        ref=Image.new('RGBA',img.size)
        ink=ImageDraw.Draw(ref)
        ink.line((5*unit,unit,27*unit,unit),fill=(114,179,255,64),width=unit*3)
        ink.arc((unit,unit,18*unit,18*unit),133,253,fill=(137,202,255,54),width=unit*4)
        ink.line((w*unit-1,h*unit-8*unit,w*unit-9*unit,h*unit-1),fill=(89,181,255,55),width=unit*2)
        ref=ref.filter(ImageFilter.GaussianBlur(unit*2))
        alpha=img.getchannel('A')
        img=Image.alpha_composite(img,ref)
        img.putalpha(alpha)
        draw=ImageDraw.Draw(img)
        draw.line((7*unit,unit,25*unit,unit),fill='#38577b',width=unit)
        # ttk repeats the inner strip of each edge; give that strip a constant profile.
        width,height=img.size
        img.paste(img.crop((width//2,0,width//2+1,height)).resize((16*unit,height)),(8*unit,0))
        img.paste(img.crop((0,height//2,width,height//2+1)).resize((width,16*unit)),(0,8*unit))
    if switch is not None:
        x = (w-h if switch else 0)*unit
        draw.ellipse((x+4*unit,4*unit,x+18*unit-1,18*unit-1), BG if switch else TEXT)
    img=img.resize((round(w*scale),round(h*scale)), Image.Resampling.LANCZOS)
    if switch is not None:
        return img
    w,h=(408,194) if bg==PANEL and border==EDGE else (122,48)
    w,h=round(w*scale),round(h*scale)
    a=round(10*scale)
    result=Image.new('RGBA',(w,h))
    src=(0,a,img.width-a,img.width)
    for col,(x0,x1) in enumerate(((0,a),(a,w-a),(w-a,w))):
        for row,(y0,y1) in enumerate(((0,a),(a,h-a),(h-a,h))):
            block=img.crop((src[col],src[row],src[col+1],src[row+1]))
            result.paste(block.resize((x1-x0,y1-y0)),(x0,y0))
    return result


def install(root):
    root = root._root()
    if hasattr(root,'_xq_icons'):
        return
    root._xq_scale = max(.92, min(2.5, .75*float(root.tk.call('tk','scaling')),
                                     root.winfo_screenwidth()/680, root.winfo_screenheight()/495))
    root._xq_icons = {}
    root._xq_art = []
    root.configure(bg=BG)
    root.iconphoto(True,icon(root,'mark',48))
    style = ttk.Style(root)
    try:
        style.theme_use('clam')
    except tk.TclError:
        pass
    root.option_add('*TCombobox*Listbox.font',font(root))
    root.option_add('*TCombobox*Listbox.background',DEEP)
    root.option_add('*TCombobox*Listbox.foreground',TEXT)
    root.option_add('*TCombobox*Listbox.selectBackground','#22476c')
    root.option_add('*TCombobox*Listbox.selectForeground',TEXT)
    root.option_add('*TCombobox.font',font(root))
    style.configure('.',font=font(root),background=BG,foreground=TEXT,focuscolor=BLUE)
    style.configure('TFrame',background=BG)
    style.configure('TLabel',background=BG,foreground=TEXT)
    style.configure('TLabelframe',background=BG,bordercolor=EDGE,relief='solid')
    style.configure('TLabelframe.Label',background=BG,foreground=BLUE,font=font(root,14,True))
    for orientation in ('Horizontal','Vertical'):
        key=orientation+'.TScrollbar'
        style.configure(key,background='#284363',arrowcolor=MUTED,bordercolor=BG,
                        borderwidth=0,gripcount=0,troughcolor=BG,lightcolor=BG,darkcolor=BG,arrowsize=px(root,12))
        style.map(key,background=[('active','#416792')])
    for widget in ('TEntry','TCombobox'):
        style.configure(widget,fieldbackground=DEEP,foreground=TEXT,padding=px(root,7),arrowsize=px(root,14),
                        lightcolor=DEEP,darkcolor=DEEP,bordercolor='#345171',insertcolor=TEXT,
                        arrowcolor=BLUE,selectbackground='#21476c',selectforeground=TEXT)
        style.map(widget,fieldbackground=[('disabled',PANEL),('readonly',DEEP)],
                  foreground=[('disabled','#8196b1'),('readonly',TEXT)],bordercolor=[('focus',BLUE),('active','#4a77a6')],
                  selectbackground=[('readonly',DEEP)],selectforeground=[('readonly',TEXT)])
    def tile(bg, border, switch=None):
        photo = ImageTk.PhotoImage(_skin(root._xq_scale,bg,border,switch),master=root)
        root._xq_art.append(photo)
        return photo
    for name,base,stroke,active,fg,focus in (
        ('Normal','#182d47','#305071','#244369',TEXT,BLUE),
        ('Primary',AMBER,AMBER,'#ffdb88',BG,'#fff3c5'),
        ('Secondary','#1a3656','#37608b','#254c77','#a7d7ff',BLUE),
        ('Danger','#371d30','#713246','#53263c','#ff99a2',RED),
        ('Plain',BG,BG,'#152843',DIM,BLUE),
    ):
        element = 'Xq'+name
        style.element_create(element,'image',tile(base,stroke),
            ('disabled',tile('#162237',EDGE)),('pressed',tile(stroke,focus)),
            ('focus',tile(active,focus)),('active',tile(active,active)),
            border=px(root,10),width=0,height=0,sticky='nswe')
        button = name+'.TButton'
        style.layout(button,[(element,{'sticky':'nswe','children':[
            ('Button.padding',{'sticky':'nswe','children':[('Button.label',{'sticky':'nswe'})]})]})])
        style.configure(button,background=BG,foreground=fg,font=font(root,14,name=='Primary'),
                        padding=(px(root,8 if name!='Plain' else 3),px(root,2 if name!='Plain' else 0)),
                        anchor='center',width=0,borderwidth=0)
        style.configure('Glass.'+button,background=PANEL)
        style.map(button,foreground=[('disabled','#7489a7')])
    style.configure('TButton',width=0,padding=(12,6),background='#1c3552',foreground=TEXT)
    style.map('TButton',background=[('active','#254569')])
    style.layout('Preview.TButton',style.layout('Secondary.TButton'))
    style.configure('Preview.TButton',foreground=TEXT,padding=(8,2),width=0)
    style.element_create('XqGlass','image',tile(PANEL,EDGE),border=px(root,10),width=0,height=0,sticky='nswe')
    style.layout('Glass.TFrame',[('XqGlass',{'sticky':'nswe','children':[('Frame.padding',{'sticky':'nswe'})]})])
    style.configure('Glass.TFrame',background=BG)
    style.element_create('XqSwitch','image',tile('#344760','#405572',False),
        ('disabled','selected',tile('#415772','#506783',True)),('disabled',tile('#1a2a41',EDGE,False)),
        ('selected','focus',tile(AMBER,TEXT,True)),('focus',tile('#334b69',BLUE,False)),
        ('selected','active',tile('#ffdc91',AMBER,True)),('selected',tile(AMBER,AMBER,True)),
        ('active',tile('#405a79',BLUE,False)),sticky='w')
    style.layout('Switch.TCheckbutton',[('XqSwitch',{'side':'left','sticky':'w'}),
                                        ('Checkbutton.label',{'side':'left','sticky':'w'})])
    for name,bg in (('Switch',BG),('Glass.Switch',PANEL),('TCheckbutton',BG)):
        key = name if name=='TCheckbutton' else name+'.TCheckbutton'
        style.configure(key,background=bg,foreground=TEXT,indicatorbackground='#293f5d',indicatorforeground=AMBER,
                        font=font(root,14),padding=0)
        style.map(key,background=[('active',bg)],foreground=[('disabled','#7c8fac'),('active',TEXT)],
                  indicatorbackground=[('selected',AMBER)])
    # Keep Space activation and add Return without relying on window-wide defaults.
    def activate(event):
        if not event.widget.instate(['disabled']):
            event.widget.invoke()
        return 'break'
    for widget in ('TButton','TCheckbutton'):
        root.bind_class(widget,'<Return>',activate)
    # Scrolling through a long form should never change a control or a game action.
    root.unbind_class('TCombobox','<MouseWheel>')


def btn(parent, text, command, kind='Normal', glyph=None, **kw):
    glass=isinstance(parent,(tk.Frame,tk.Canvas)) and parent.cget('background')==PANEL
    options = dict(text=text,style=('Glass.' if glass else '')+kind+'.TButton',command=command,cursor='hand2')
    if glyph:
        options.update(image=icon(parent,glyph,18,BG if kind=='Primary' else DIM),compound='left')
        options['text']='  '+text
    return ttk.Button(parent,**dict(options,**kw))


def switch(parent, var, command=None, text='', glass=False):
    return ttk.Checkbutton(parent,text='  '+text if text else '',variable=var,command=command,
                           style=('Glass.' if glass else '')+'Switch.TCheckbutton',cursor='hand2')


def label(parent, text='', *, var=None, color=TEXT, bg=None, size=14, bold=False, **kw):
    if bg is None:
        bg=parent.cget('background')
    return tk.Label(parent,text=text,textvariable=var,bg=bg,fg=color,font=font(parent,size,bold),
                    anchor='w',justify='left',borderwidth=0,padx=0,pady=0,**kw)


def flow(parent, text='', **kw):
    obj=label(parent,text,wraplength=px(parent,300),width=1,**kw)
    def reflow(e):
        width=max(48,e.width-3)
        if int(obj.cget('wraplength'))!=width:
            obj.configure(wraplength=width)
    obj.bind('<Configure>',reflow)
    return obj


def card(parent,padding=18):
    inner=ttk.Frame(parent,style='Glass.TFrame',padding=px(parent,padding))
    inner.panel=tk.Frame(inner,bg=PANEL)
    inner.panel.pack(fill='both',expand=True)
    return inner


def rule(parent):
    return tk.Frame(parent,height=1,bg=EDGE)


def place(w, parent, width, height=None, minimum=(530,350)):
    """Center near the owner, including when the initial owner is withdrawn."""
    if height is None:w.update_idletasks()
    sw,sh=w.winfo_screenwidth(),w.winfo_screenheight()
    width=min(sw-24,px(w,width))
    height=min(sh-90,px(w,height) if height else w.winfo_reqheight())
    if parent is not None and parent.winfo_viewable():
        x=parent.winfo_rootx()+(parent.winfo_width()-width)//2
        y=parent.winfo_rooty()+(parent.winfo_height()-height)//2
    else:
        x,y=(sw-width)//2,(sh-height)//2-24
    w.minsize(min(width,px(w,minimum[0])),min(height,px(w,minimum[1])))
    w.geometry(f'{width}x{height}+{max(0,min(sw-width-10,x))}+{max(0,min(sh-height-64,y))}')


class Scroll:
    """One vertically scrollable frame with focus reveal. Mouse wheel stays in its window."""
    def __init__(self,parent,bg=BG):
        self.outer=tk.Frame(parent,bg=bg)
        self.bar=ttk.Scrollbar(self.outer,orient='vertical')
        self.canvas=c=tk.Canvas(self.outer,background=bg,highlightthickness=0,borderwidth=0,
                                width=10,height=10,yscrollcommand=self._scroll,yscrollincrement=1)
        self.bar.configure(command=c.yview)
        c.pack(side='left',expand=True,fill='both')
        self.body=body=tk.Frame(c,bg=bg)
        self.win=c.create_window(0,0,anchor='nw',window=body)
        c.bind('<Configure>',lambda e:c.itemconfigure(self.win,width=e.width))
        body.bind('<Configure>',lambda e:c.configure(scrollregion=c.bbox('all')))
        w=parent.winfo_toplevel()
        w.bind('<MouseWheel>',self._wheel,add='+')
        w.bind('<FocusIn>',self._focus,add='+')
        for key,step in [('Prior',-1),('Next',1)]:
            w.bind('<'+key+'>',lambda e,s=step:self._page(e,s),add='+')

    def _scroll(self,start,end):
        if float(start)<=0 and float(end)>=1:
            self.bar.pack_forget()
        elif not self.bar.winfo_manager():
            self.bar.pack(side='right',fill='y')

    def owns(self,widget):
        return str(widget).startswith(str(self.outer)+'.')

    def _page(self,e,step):
        if self.owns(e.widget) and not isinstance(e.widget,(ttk.Treeview,ttk.Combobox,tk.Listbox)):
            self.canvas.yview_scroll(step,'pages')

    def _wheel(self,e):
        if self.owns(e.widget) and not isinstance(e.widget,(ttk.Treeview,tk.Listbox)):
            self.canvas.yview_scroll(round(-e.delta/120*px(self.canvas,56)),'units')

    def _focus(self,e):
        if self.owns(e.widget):
            self.see(e.widget)

    def see(self,widget):
        c=self.canvas
        if not widget.winfo_ismapped() or c.winfo_height()<5:
            return
        y=widget.winfo_rooty()-c.winfo_rooty()
        bottom=y+widget.winfo_height()+8-c.winfo_height()
        if y<4 or bottom>0:
            c.yview_scroll(y-8 if y<4 or widget.winfo_height()>c.winfo_height() else bottom,'units')


@lru_cache(maxsize=1)
def _orbit():
    """Original orbital illustration shared by window backgrounds. No runtime image downloads."""
    k=2
    w,h=1000*k,224*k
    rand=random.Random(18)
    sky=Image.new('RGB',(w,h),'#081328')
    d=ImageDraw.Draw(sky)
    for _ in range(710):
        x,y=rand.randrange(w),rand.randrange(h)
        r=rand.choices((1,2,3),(93,6,1))[0]
        b=rand.randrange(26,111)+r*24
        d.ellipse((x-r,y-r,x+r,y+r),fill=(b//2,b*4//5,b))
    # Atmosphere fading into a blue night side.
    x,y,r=920*k,643*k,572*k
    def oval(radius):
        return x-radius,y-radius,x+radius,y+radius
    def glow(radius,blur,fill):
        mask=Image.new('L',(w,h))
        ImageDraw.Draw(mask).ellipse(oval(radius),255)
        sky.paste(fill,(0,0,w,h),mask.filter(ImageFilter.GaussianBlur(blur)))
    glow(r,112*k,'#345fb1')
    glow(r,32*k,'#3988e3')
    glow(r+3*k,6*k,'#4aa0ef')
    glow(r+1*k,2*k,'#aae4ff')
    d.ellipse(oval(r),fill='#b9e7ff')
    for depth in range(1,170):
        value=math.exp(-depth/55)
        color=tuple(round(a+(b-a)*value) for a,b in zip((7,16,36),(55,129,219)))
        d.ellipse(oval(r-depth*k),fill=color)
    # Layered variable-frequency haze, clipped to the limb.
    haze=Image.new('L',(w,h))
    for a,b,v in [(47,28,105),(84,66,55),(355,210,62),(915,340,60)]:
        noise=Image.frombytes('L',(a,b),rand.randbytes(a*b)).resize((w,h),Image.Resampling.BICUBIC)
        haze=Image.blend(haze,noise,v/256)
    haze=haze.point(lambda p:max(0,p-48)*.98)
    mask=Image.new('L',(w,h))
    ImageDraw.Draw(mask).ellipse(oval(r-2*k),255)
    haze=Image.composite(haze,Image.new('L',(w,h)),mask)
    sky.paste('#040c23',(0,0,w,h),haze)
    lit=Image.radial_gradient('L').point(lambda p:round(210*(1-p/255)**4))
    sky.paste('#ebf4ff',(651*k,-7*k,893*k,188*k),lit.resize((242*k,195*k)))
    # Inclined orbit, locator and distant waypoints.
    d=ImageDraw.Draw(sky,'RGBA')
    def point(a,b,r,fill):
        d.ellipse(((a-r)*k,(b-r)*k,(a+r)*k,(b+r)*k),fill=fill)
    for ox,oy,a,b,slope,opacity in [(817,100,330,60,.21,78),(820,105,298,99,-.36,130)]:
        def xy(i):
            xx=a*math.cos(i*math.pi/180)
            return (ox+xx,oy+b*math.sin(i*math.pi/180)+slope*xx)
        d.line([(u*k,v*k) for u,v in map(xy,range(361))],fill=(160,214,255,opacity),width=k)
        u,v=xy(225)
        point(u,v,2,'#d5ecff')
    d.line([(u*k,v*k) for u,v in map(xy,range(195,237))],fill=(255,205,96,220),width=k+1)
    u,v=xy(236)
    for rad,f in [(20,(255,202,92,18)),(10,(255,202,92,40)),(4,AMBER),(1.5,TEXT)]:
        point(u,v,rad,f)
    # Keep the left text area quiet on every width.
    fade=Image.linear_gradient('L').transpose(Image.Transpose.ROTATE_90)
    fade=fade.point(lambda p:min(255,max(0,round((p-50)*1.9)))).resize((w,h))
    return Image.composite(sky,Image.new('RGB',(w,h),PANEL),fade)


def panorama(width,height):
    scene=_orbit()
    image=Image.new('RGB',(width,height),PANEL)
    # Keep a true circle even in a very wide or narrow window.
    target=min(width,round(height*5.3))
    right=scene.resize((target,round(target*scene.height/scene.width)),Image.Resampling.LANCZOS)
    if right.height<height:
        right=scene.resize((round(height*scene.width/scene.height),height),Image.Resampling.LANCZOS)
        right=right.crop((right.width-width,0,right.width,height))
        mask=Image.linear_gradient('L').transpose(Image.Transpose.ROTATE_90)
        mask=mask.point(lambda p:min(255,max(0,round((p-108)*2)))).resize((width,height))
        right=Image.composite(right,image,mask)
    image.paste(right,(width-right.width,0))
    d=ImageDraw.Draw(image)
    d.rounded_rectangle((0,0,width-1,height-1),11,outline='#335077',width=1)
    matte=Image.new('L',(width,height))
    ImageDraw.Draw(matte).rounded_rectangle((0,0,width-1,height-1),11,fill=255)
    return Image.composite(image,Image.new('RGB',(width,height),BG),matte)

