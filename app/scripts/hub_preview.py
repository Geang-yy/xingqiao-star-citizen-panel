"""Live local, read-only key display. Never exposes a clickable game action."""
import io
import tkinter as tk
import hub_style as ui
from PIL import Image, ImageTk
from deck_profiles import META

def composite(spec, images):
    meta=META[spec['profile']]
    w,h=int(meta['columns']),int(meta['rows'])
    im=Image.new('RGB',(w*108+12,h*108+12),ui.BG)
    for k,raw in images.items():
        row,col=divmod(k-1,w)
        if raw and 0<=row<h:
            with Image.open(io.BytesIO(raw)) as tile:
                im.paste(tile,(10+col*108,10+row*108))
    return im

class ScreenPreview:
    def __init__(self, app, identity):
        self.center=app.center
        self.id=identity
        self.window=win=tk.Toplevel(app.root)
        win.configure(bg=ui.BG)
        win.resizable(False,False)
        self.head=ui.label(win,bg=ui.PANEL,color=ui.MINT,size=15,bold=True)
        self.head.configure(padx=ui.px(win,14),pady=ui.px(win,9))
        self.head.pack(fill='x')
        self.pic=tk.Label(win,bg=ui.BG,fg=ui.TEXT,borderwidth=0)
        self.pic.pack()
        ui.label(win,'只读预览    ·    请在实体面板上操作',color=ui.DIM,size=13).pack(pady=ui.px(win,8))
        self.stamp=None
        self.tick()
    def tick(self):
        win=self.window
        if not win.winfo_exists():return
        session=self.center._session(self.id)
        if not session or not session.online:
            self.pic.configure(image='',text='等待设备连接')
            self.head.configure(text='设备已断开')
            self.stamp=None
        else:
            info=session.status_dict()
            win.title(info['alias']+' · 键面预览')
            self.head.configure(text=info['alias']+'   /   '+info['page_label'])
            snapshot=session.preview_frame
            if snapshot and self.stamp is not snapshot:
                self.stamp=snapshot
                img=composite(session.spec,snapshot)
                if img.width>win.winfo_screenwidth()-40 or img.height>win.winfo_screenheight()-150:
                    img.thumbnail((max(win.winfo_screenwidth()-40,200),max(win.winfo_screenheight()-150,160)),Image.Resampling.LANCZOS)
                self.photo=ImageTk.PhotoImage(img,master=win)
                self.pic.configure(image=self.photo,text='')
        win.after(300,self.tick)

