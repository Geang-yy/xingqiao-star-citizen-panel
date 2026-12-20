"""Masked, write-only connection code dialog for a local Star Citizen telemetry session."""
import tkinter as tk
from tkinter import ttk,messagebox
import connection_code as codes

class CodeDialog:
    def __init__(self,parent,hub):
        self.hub=hub
        self.win=w=tk.Toplevel(parent)
        w.title('连接代码和游戏日志')
        w.configure(bg='#0b1622')
        w.transient(parent)
        w.resizable(False,False)
        w.protocol('WM_DELETE_WINDOW',self.cancel)
        w.bind('<Escape>',self.cancel)
        w.bind('<Return>',self.submit)
        body=ttk.Frame(w,padding=22)
        body.pack(fill='both',expand=True)
        def label(text,fg='#dfebf7',size=10,weight='normal',pad=4):
            ttk.Label(body,text=text,foreground=fg,font=('Microsoft YaHei UI',size,weight)).pack(anchor='w',pady=pad)
        label('连接《星际公民》','#72ead1',16,'bold')
        label('在游戏设置中复制遥测连接代码，粘贴到下方。')
        label('Options  →  Comms, FOIP, VR & Head Tracking\n→  Game Telemetry Passphrase','#9fb9d2')
        label('请勿输入账号密码。重新生成后，可在此更换。','#ffc575')
        self.code=tk.StringVar(w)
        self.entry=ttk.Entry(body,textvariable=self.code,show='●',font=('Microsoft YaHei UI',12),width=46,exportselection=False)
        self.entry.pack(fill='x',pady=(10,5))
        self.entry.bind('<<Copy>>',lambda _: 'break')
        self.entry.bind('<<Cut>>',lambda _: 'break')
        self.entry.bind('<Button-3>',lambda e:self.entry.event_generate('<<Paste>>'))
        self.info=tk.StringVar(w,value='原代码不会回显。保存后仅当前 Windows 用户可用。')
        ttk.Label(body,textvariable=self.info,foreground='#adbfda').pack(anchor='w',pady=(4,16))
        if hasattr(hub,'log_reader'):
            from tkinter import filedialog
            self.loginfo=tk.StringVar(w,value='游戏日志 · '+hub.log_reader.view['state']+'（下方操作立即生效）')
            ttk.Label(body,textvariable=self.loginfo,foreground='#72ead1').pack(anchor='w')
            options=ttk.Frame(body)
            options.pack(fill='x',pady=(6,14))
            def change(choice):
                try:
                    if choice=='file':
                        choice=filedialog.askopenfilename(parent=w,title='选择 LIVE 下的 Game.log',filetypes=[('游戏日志','Game.log')])
                        if not choice:return
                    hub.log_reader.select(choice)
                    self.loginfo.set('游戏日志 · '+('已关闭' if choice=='off' else '自动查找' if not choice else '已选择 Game.log'))
                except (OSError,ValueError):
                    self.loginfo.set('请选择本机 LIVE 目录下的 Game.log')
            for text,choice in [('自动查找',''),('选择 Game.log','file'),('关闭日志','off')]:
                ttk.Button(options,text=text,command=lambda c=choice:change(c)).pack(side='left',padx=2)
        row=ttk.Frame(body)
        row.pack(fill='x')
        ttk.Button(row,text='清除代码',command=self.clear).pack(side='left')
        ttk.Button(row,text='保存并连接',style='Preview.TButton',command=self.submit).pack(side='right')
        ttk.Button(row,text='取消',command=self.cancel).pack(side='right',padx=8)
        w.update_idletasks()
        x=parent.winfo_rootx()+(parent.winfo_width()-w.winfo_width())//2
        y=parent.winfo_rooty()+(parent.winfo_height()-w.winfo_height())//2
        w.geometry(f'+{max(x,0)}+{max(y,0)}')
        w.grab_set()
        self.entry.focus_set()
    def cancel(self,event=None):
        self.code.set('')
        self.win.destroy()
    def submit(self,event=None):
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

