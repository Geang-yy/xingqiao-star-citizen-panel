"""Masked connection code entry and read-only local telemetry verification."""
import math
import queue
import time
import tkinter as tk
from tkinter import ttk,messagebox
import connection_code as codes
import hub_style as ui
import telemetry_check

class CodeDialog:
    def __init__(self,parent,hub,verify=False):
        self.hub=hub
        self._job=None
        self._request=None
        self._result=None
        self._next_check=0.
        ui.install(parent)
        self.win=w=tk.Toplevel(parent,bg=ui.BG)
        w.withdraw()
        w.title('星桥 · 连接代码和游戏日志')
        w.transient(parent)
        w.protocol('WM_DELETE_WINDOW',self.cancel)
        w.bind('<Escape>',self.cancel)
        p=lambda n:ui.px(w,n)
        bottom=tk.Frame(w,bg=ui.BG)
        bottom.pack(side='bottom',fill='x',padx=p(20),pady=(p(10),p(17)))
        self.clear_btn=ui.btn(bottom,'清除代码',self.clear,'Danger')
        self.clear_btn.pack(side='left')
        self.submit_btn=ui.btn(bottom,'保存并连接',self.submit,'Primary')
        self.submit_btn.pack(side='right')
        ui.btn(bottom,'取消',self.cancel).pack(side='right',padx=p(8))
        self.scroll=area=ui.Scroll(w)
        area.outer.pack(fill='both',expand=True)
        body=tk.Frame(area.body,bg=ui.BG)
        body.pack(fill='x',padx=p(20),pady=(p(19),0))
        title=tk.Frame(body,bg=ui.BG)
        title.pack(fill='x',pady=(0,p(13)))
        ui.label(title,image=ui.icon(w,'key',24,ui.AMBER)).pack(side='left',padx=(0,p(10)))
        ui.label(title,'验证游戏遥测' if verify else '连接星际公民',size=21,bold=True).pack(side='left')
        ui.label(title,getattr(hub,'target','127.0.0.1:2942'),size=13,color=ui.DIM).pack(side='right')
        ui.rule(body).pack(fill='x',pady=(0,p(10)))
        ui.flow(body,'从游戏设置复制遥测代码。请勿输入账号密码、小队码或副屏配对码。').pack(fill='x')
        ui.flow(body,'Options  /  Comms, FOIP, VR & Head Tracking  /  Game Telemetry Passphrase',
                color=ui.DIM,size=13).pack(fill='x',pady=(p(6),p(16)))
        card=ui.card(body,15)
        card.pack(fill='x')
        ui.label(card.panel,'遥测连接代码',bold=True,size=15).pack(anchor='w')
        self.code=tk.StringVar(w)
        edit=tk.Frame(card.panel,bg=ui.PANEL)
        edit.pack(fill='x',pady=(p(8),p(7)))
        self.check_btn=ui.btn(edit,'验证连接',self.verify,'Secondary')
        self.check_btn.pack(side='right',padx=(p(10),0))
        self.entry=ttk.Entry(edit,textvariable=self.code,show='●',font=ui.font(w,17),
                             exportselection=False)
        self.entry.pack(side='left',fill='x',expand=True)
        self.entry.bind('<<Copy>>',lambda _: 'break')
        self.entry.bind('<<Cut>>',lambda _: 'break')
        self.entry.bind('<Button-3>',lambda e:self.entry.event_generate('<<Paste>>'))
        self.entry.bind('<Return>',self.submit)
        self.info=tk.StringVar(w)
        self.notice=ui.flow(card.panel,var=self.info,color=ui.DIM,size=13)
        self.notice.pack(fill='x')
        self.info.trace_add('write',lambda *_:self.notice.configure(fg=ui.AMBER))
        ui.rule(card.panel).pack(fill='x',pady=p(12))
        statuses=tk.Frame(card.panel,bg=ui.PANEL)
        statuses.pack(fill='x')
        self.fields=[]
        for col,name in enumerate(('本机端口','连接代码','遥测数据')):
            statuses.columnconfigure(col,weight=1,uniform='checks')
            unit=tk.Frame(statuses,bg=ui.DEEP,padx=p(12),pady=p(7))
            unit.grid(row=0,column=col,sticky='ew',padx=(p(4) if col else 0,p(4) if col<2 else 0))
            ui.label(unit,name,size=13,color=ui.DIM).pack(fill='x')
            field=ui.label(unit,size=16,bold=True)
            field.pack(fill='x',pady=(p(3),0))
            self.fields.append(field)
        self.outcome=ui.flow(card.panel,color=ui.DIM,size=13)
        self.outcome.pack(fill='x',pady=(p(8),0))
        self.code.trace_add('write',self._edited)
        self._edited()
        if hasattr(hub,'log_reader'):
            from tkinter import filedialog
            self.loginfo=tk.StringVar(w,value='游戏日志  ·  '+hub.log_reader.view['state'])
            logs=ui.card(body,15)
            logs.pack(fill='x',pady=(p(12),0))
            ui.flow(logs.panel,var=self.loginfo,bold=True,size=15).pack(fill='x')
            ui.flow(logs.panel,'日志选项立即生效，取消更换连接代码不会撤回日志设置。',color=ui.DIM,size=13).pack(fill='x',pady=(p(5),p(10)))
            options=tk.Frame(logs.panel,bg=ui.PANEL)
            options.pack(fill='x')
            def change(choice):
                try:
                    if choice=='file':
                        choice=filedialog.askopenfilename(parent=w,title='选择 LIVE 下的 Game.log',filetypes=[('游戏日志','Game.log')])
                        if not choice:return
                    hub.log_reader.select(choice)
                    self.loginfo.set('游戏日志  ·  '+('已关闭' if choice=='off' else '自动查找' if not choice else '已选择 Game.log'))
                except (OSError,ValueError):
                    self.loginfo.set('请选择本机 LIVE 目录下的 Game.log')
            for text,choice in [('自动查找',''),('选择 Game.log','file'),('关闭日志','off')]:
                ui.btn(options,text,lambda c=choice:change(c)).pack(side='left',padx=(0,p(8)))
        ui.place(w,parent,606,614 if hasattr(hub,'log_reader') else 465,minimum=(488,350))
        w.deiconify()
        w.grab_set()
        self.entry.focus_set()
        if verify:self.verify()

    def _show(self,values,hint,tone=ui.DIM):
        for field,value in zip(self.fields,values):
            color=ui.MINT if value in ('已连通','已通过','接收中') else (
                ui.DIM if value in ('待验证','未验证','未检查','待连接') else tone)
            field.configure(text=value,fg=color)
        self.outcome.configure(text=hint,fg=tone)

    def _edited(self,*_):
        self._result=None
        self.submit_btn.configure(text='保存并连接')
        self.submit_btn.state(['!disabled'])
        self.info.set('可先验证新代码。点击「保存并连接」后才会替换原代码。' if self.code.get()
                      else '留空可验证已存代码。原代码不会回显，仅当前 Windows 用户可用。')
        self.notice.configure(fg=ui.DIM)
        self._show(('待验证','待验证','未检查'),'验证只查询游戏接口，不会触发游戏操作。')

    def verify(self):
        if self._request or time.monotonic()<self._next_check:return
        text=self.code.get()
        if text:
            try:text=codes.validate(text)
            except ValueError as exc:
                self.info.set(str(exc))
                return
        self._result=None
        self._show(('检查中','待验证','未检查'),'正在检查本机端口和游戏遥测接口…',ui.AMBER)
        self._request=telemetry_check.checker.start(self.hub,text)
        self.check_btn.configure(text='验证中…')
        for widget in (self.entry,self.submit_btn,self.clear_btn,self.check_btn):
            widget.state(['disabled'])
        self._job=self.win.after(60,self._poll_check)

    def _poll_check(self):
        self._job=None
        try:result,self._next_check=self._request[0].get_nowait()
        except queue.Empty:
            self._job=self.win.after(60,self._poll_check)
            return
        self._request=None
        self._result=result
        tone={'ok':ui.BLUE,'error':ui.RED}.get(result.tone,ui.AMBER)
        self._show((result.port,result.code,result.data),result.hint,tone)
        self.entry.state(['!disabled'])
        self.clear_btn.state(['!disabled'])
        self.submit_btn.configure(text='重新连接' if result.reconnect else '保存并连接')
        if result.reconnect or (self.code.get() and result.code!='被拒绝'):
            self.submit_btn.state(['!disabled'])
        self._job=self.win.after_idle(self._reveal_result)

    def _reveal_result(self):
        # On a short screen the fixed footer can otherwise hide the remedy.
        self.scroll.see(self.outcome)
        self._cooldown()

    def _cooldown(self):
        self._job=None
        remaining=math.ceil(self._next_check-time.monotonic())
        if remaining>0:
            self.check_btn.configure(text=f'验证连接 ({remaining})')
            self._job=self.win.after(200,self._cooldown)
        else:
            self.check_btn.configure(text='验证连接')
            self.check_btn.state(['!disabled'])

    def cancel(self,event=None):
        if self._job is not None:self.win.after_cancel(self._job)
        if self._request:self._request[1].set()
        self.code.set('')
        self.win.destroy()
    def submit(self,event=None):
        if self.submit_btn.instate(['disabled']):return
        if self._result and self._result.reconnect and not self.code.get():
            self.hub.reconnect()
            self.cancel()
            return
        try:self.apply(codes.validate(self.code.get()))
        except ValueError as e:self.info.set(str(e))
    def clear(self):
        if messagebox.askyesno('清除连接代码','清除本机保存的连接代码并断开遥测？设备布局会保留。',parent=self.win,default='no'):
            self.apply(None)
    def apply(self,value):
        try:codes.write_code(value)
        except OSError:
            self.info.set('无法保存代码。请检查本机用户目录是否可以写入。')
            return
        self.hub.reconnect()
        self.cancel()

