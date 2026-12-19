"""Masked, write-only connection code dialog for a local Star Citizen telemetry session."""
import tkinter as tk
from tkinter import ttk,messagebox
import connection_code as codes

class CodeDialog:
    def __init__(self,parent,hub):
        self.hub=hub
        self.win=w=tk.Toplevel(parent)
        w.title('连接代码')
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

