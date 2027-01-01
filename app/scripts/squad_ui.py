"""Squad controls live in the native control centre. No web create/join endpoint."""
import tkinter as tk
from tkinter import ttk

import hub_style as ui
import squad_client as link
import squad_hud as hud


class Section:
    def __init__(self, app, parent):
        self.app, self.root = app, app.root
        self.client = link.Client(lambda enabled: link.read_state(app.center.telemetry,app.mfd_host,enabled))
        self.overlay = hud.Overlay(self.root)
        self.p = p = lambda n:ui.px(parent,n)
        self.name = tk.StringVar(parent)
        self.entry = tk.StringVar(parent)
        self.location = tk.BooleanVar(parent,False)
        self.info = tk.StringVar(parent)
        self.error = ''
        self.state = ''
        self.show_join = False
        self.prev = None
        self.code = ''
        self.jobs = None
        self.card = ui.card(parent,15)
        self.card.pack(fill='x',pady=(p(13),0))
        box=self.card.panel
        self.top=tk.Frame(box,bg=ui.PANEL)
        self.top.pack(fill='x')
        ui.label(self.top,image=ui.icon(self.root,'squad',24)).pack(side='left',padx=(0,p(10)))
        self.title=ui.label(self.top,'小队协同',size=17,bold=True)
        self.title.pack(side='left')
        self.idle=tk.Frame(self.top,bg=ui.PANEL)
        self.name_label=ui.label(self.idle,'呼号',size=13,color=ui.DIM)
        self.name_label.pack(side='left')
        self.alias=ttk.Entry(self.idle,textvariable=self.name,width=12,font=ui.font(box,14))
        self.alias.pack(side='left',padx=(p(7),p(16)))
        self.create=ui.btn(self.idle,'创建小队',self.create_team,'Secondary')
        self.create.pack(side='left',padx=(0,p(9)))
        self.join=ui.btn(self.idle,'加入小队',self.toggle_join,'Normal')
        self.join.pack(side='left')
        self.pending=ui.btn(self.top,'取消',self.leave)
        self.live=tk.Frame(self.top,bg=ui.PANEL)
        self.copy_button=ui.btn(self.live,'复制队码',self.copy,'Secondary','copy')
        self.copy_button.pack(side='left',padx=(0,p(11)))
        self.exit=ui.btn(self.live,'退出小队',self.leave,'Danger')
        self.exit.pack(side='left')
        self.form=tk.Frame(box,bg=ui.PANEL)
        ui.label(self.form,'六位小队码',size=14,bold=True).pack(side='left')
        self.input=ttk.Entry(self.form,textvariable=self.entry,width=10,justify='center',
                             font=('Consolas',-p(20),'bold'))
        self.input.pack(side='left',padx=p(12))
        self.input.bind('<Return>',self.submit)
        self.input.bind('<Escape>',lambda event:self.toggle_join())
        self.accept=ui.btn(self.form,'确认加入',self.submit,'Primary')
        self.accept.pack(side='left')
        self.bottom=tk.Frame(box,bg=ui.PANEL)
        self.bottom.pack(fill='x',pady=(p(8),0))
        self.share=ui.switch(self.bottom,self.location,self.change_location,'共享位置',glass=True)
        self.share.pack(side='right')
        self.note=ui.flow(self.bottom,var=self.info,size=13,color=ui.DIM)
        self.note.pack(side='left',fill='x',expand=True,padx=(0,p(9)))
        self.tick()

    def change_location(self):
        self.client.share_location(self.location.get())
        self.prev=None

    def toggle_join(self):
        self.show_join=not self.show_join
        self.error=''
        self.entry.set('')
        self.prev=None
        self.update()
        if self.show_join:
            self.input.focus_set()
        return 'break'

    def create_team(self):
        self.begin(None)

    def submit(self,event=None):
        self.begin(self.entry.get().strip())
        return 'break'

    def begin(self,code):
        self.error=''
        try:
            if self.client.start(self.name.get(),code,self.location.get()):
                self.entry.set('')
                self.prev=None
        except ValueError as exc:
            self.error=str(exc)
        self.update()

    def leave(self):
        self.client.leave()
        self.entry.set('')
        self.location.set(False)
        self.error=''
        self.code=''
        self.show_join=False
        self.prev=None
        self.overlay.close()
        self.update()

    def copy(self):
        live=self.client.view
        if live.phase!='online' or not live.code:
            return
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(live.code)
        except tk.TclError:
            self.error='复制失败，请手动复制队码。'
            return
        self.copy_button.configure(text='已复制')
        self.root.after(1700,lambda:self.copy_button.configure(text='复制队码'))

    def controls(self,view):
        p=self.p
        phase=view.phase
        if phase!=self.state:
            if phase=='online':
                self.show_join=False
            if phase=='error' and self.state in ('online','retry'):
                self.location.set(False)
            self.state=phase
        key=(phase,view.code,self.show_join)
        if self.prev==key:
            return
        self.prev=key
        for w in (self.live,self.idle,self.pending,self.form):
            w.pack_forget()
        self.title.configure(text='小队协同',fg=ui.TEXT)
        if phase in ('idle','error'):
            self.idle.pack(side='right')
            self.join.configure(text='取消加入' if self.show_join else '加入小队')
            if self.show_join:
                self.form.pack(fill='x',pady=(p(10),0),before=self.bottom)
            self.code=''
        elif phase in ('connecting','retry'):
            self.pending.pack(side='right')
            self.code=''
        else:
            self.code=view.code
            self.title.configure(text=f'小队码  {view.code}',fg=ui.AMBER)
            self.live.pack(side='right')

    def update(self):
        view=self.client.view
        # The desk and a paired MFD operate on a single live connection.
        # Only the Tk thread updates its variables.
        sharing=self.client.sharing
        if self.location.get()!=sharing:
            self.location.set(sharing)
        if view.phase in ('online','connecting','retry'):
            self.error=''
            if self.show_join:
                self.entry.set('')
                self.show_join=False
        self.controls(view)
        rows=hud.describe(view) if view.phase=='online' else ()
        warn=False
        enabled, right = self.client.hud
        if rows and enabled:
            rect=self.overlay.viewport(self.app.mfd_host)
            if rect:
                self.overlay.draw(rect,rows,view.slot,right)
            else:
                self.overlay.hide()
        else:
            self.overlay.hide()
        if self.error or view.phase=='error':
            text=self.error or view.message
            warn=True
        elif view.phase=='online':
            text='小队码仅发给队友'
            me=next((p for p in view.people if p.slot==view.slot),None)
            if not me or not me.state.mode:
                left=max(0,view.seconds)
                text=f'等待游戏数据 · {left//60:02}:{left%60:02} 后自动退出'
                warn=left<=60
            elif self.location.get() and not me.state.area:
                text='等待坐标，请开启游戏随动和 r_displayinfo 3'
            else:
                text='已连接 · 在 MFD「小队」查看成员和地图'
            if self.location.get() and me and me.state.area:
                text+='  ·  位置已共享'
        elif view.phase in ('retry','connecting'):
            text=view.message
        else:
            text='入队后共享体征、药物等级、伤情和行动。位置可选。无游戏数据 10 分钟后自动退出。'
        if text!=self.info.get():
            self.info.set(text)
            self.note.configure(fg=ui.AMBER if warn else ui.DIM)

    def tick(self):
        if self.app._closed:
            return
        try:
            self.update()
        except (OSError,ValueError,RuntimeError,tk.TclError):
            self.overlay.close()
            self.client.set_hud(False,self.client.hud[1])
            self.error='小队显示暂不可用，请重新开启 HUD。'
        finally:
            self.jobs=self.root.after(150 if self.state=='online' else 320,self.tick)

    def close(self):
        if self.jobs:
            self.root.after_cancel(self.jobs)
        self.overlay.close()
        self.client.close()
