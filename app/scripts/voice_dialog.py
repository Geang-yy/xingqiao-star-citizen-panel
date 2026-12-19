"""Desktop-only settings for the local flight assistant."""
import tkinter as tk
from tkinter import ttk, messagebox
import threading

from bridge_voice import MODES, TRIGGERS, save_settings, checked
from bridge_audio import probe
from bridge_commands import ALERTS, COMMANDS, DANGER, vocabulary
from cockpit import NAMES

AQUA='#67e5cd'
MUTED='#9ebbd0'
BG='#0b1622'

class VoiceDialog:
    def __init__(self,root,voice):
        self.voice=voice
        self.w=w=tk.Toplevel(root)
        w.title('星桥  ·  语音副驾驶')
        w.configure(bg=BG)
        w.geometry(f'{min(810,w.winfo_screenwidth()-55)}x{min(640,w.winfo_screenheight()-95)}')
        w.minsize(680,540)
        w.transient(root)
        self.status=tk.StringVar()
        self.device=tk.StringVar(value='正在检查本机中文语音…')
        cfg=voice.cfg
        self.aliases=cfg['aliases'].copy()
        self.mode=tk.StringVar(value=MODES[cfg['mode']])
        self.trigger=tk.StringVar(value=TRIGGERS[cfg['trigger']])
        self.wake=tk.StringVar(value=cfg['wake'])
        self.speaker=tk.StringVar(value=cfg['voice'] or '系统中文语音')
        self.alerts=tk.BooleanVar(value=cfg['alerts'])
        self.flags={k:tk.BooleanVar(value=k in cfg['enabled']) for k in ALERTS}
        self.vol=tk.IntVar(value=cfg['volume'])
        self.rate=tk.IntVar(value=cfg['rate'])
        self.score=tk.IntVar(value=cfg['threshold'])
        self.detection=None
        top=ttk.Frame(w);top.pack(fill='x',padx=15,pady=(13,8))
        ttk.Label(top,text='语音副驾驶',font=('Microsoft YaHei UI',15,'bold')).pack(side='left')
        ttk.Label(top,textvariable=self.status,foreground=AQUA).pack(side='right')
        bottom=ttk.Frame(w);bottom.pack(side='bottom',fill='x',padx=15,pady=12)
        ttk.Button(bottom,text='保存并应用',command=self.save,style='Preview.TButton').pack(side='right')
        ttk.Button(bottom,text='关闭语音',command=self.off).pack(side='right',padx=7)
        ttk.Label(bottom,text='保存后生效  ·  设置仅保留在本机',foreground=MUTED,font=('Microsoft YaHei UI',9)).pack(side='left')
        style=ttk.Style(w)
        style.configure('Pilot.TNotebook',background=BG,borderwidth=0)
        style.configure('Pilot.TNotebook.Tab',background='#173049',foreground=MUTED,padding=(15,8),font=('Microsoft YaHei UI',10))
        style.map('Pilot.TNotebook.Tab',background=[('selected','#184842')],foreground=[('selected',AQUA)])
        style.configure('Pilot.Treeview',background='#102235',fieldbackground='#102235',foreground='#e8f3ff',
                        rowheight=29,font=('Microsoft YaHei UI',10),borderwidth=0)
        style.configure('Pilot.Treeview.Heading',background='#1b364f',foreground=MUTED,font=('Microsoft YaHei UI',10))
        style.map('Pilot.Treeview',background=[('selected','#216e70')],foreground=[('selected','white')])
        tabs=ttk.Notebook(w,style='Pilot.TNotebook');tabs.pack(fill='both',expand=True,padx=15)
        def tab(label):
            f=ttk.Frame(tabs,padding=(3,10));tabs.add(f,text=label);return f
        def row(parent):
            f=ttk.Frame(parent);f.pack(fill='x',pady=4);return f
        def label(parent,text):
            ttk.Label(parent,text=text,width=10).pack(side='left',padx=(2,4))
        def combo(parent,var,values,width=12):
            c=ttk.Combobox(parent,textvariable=var,values=values,state='readonly',width=width,font=('Microsoft YaHei UI',10))
            c.pack(side='left',padx=(0,12));return c
        def tip(parent,text):
            ttk.Label(parent,text=text,foreground=MUTED,font=('Microsoft YaHei UI',9),wraplength=630).pack(anchor='w',pady=4)
        basic=tab('驾驶设置')
        ttk.Label(basic,textvariable=self.device,foreground=AQUA).pack(anchor='w',pady=(1,7))
        r=row(basic);label(r,'语音指令');combo(r,self.mode,MODES);label(r,'触发方式');combo(r,self.trigger,TRIGGERS,15)
        r=row(basic);label(r,'唤醒词');ttk.Entry(r,textvariable=self.wake,width=15,font=('Microsoft YaHei UI',10)).pack(side='left',padx=(0,12))
        ttk.Label(r,text='用系统默认麦克风，建议佩戴耳机',foreground=MUTED).pack(side='left')
        self.example=tk.StringVar()
        ttk.Label(basic,textvariable=self.example,foreground=AQUA,wraplength=640).pack(anchor='w',pady=5)
        tip(basic,'演练可查舰况，操作只回读。实飞会向游戏发指令。连续识别会接收周围人声，不验证声纹。')
        r=row(basic);label(r,'朗读声音');self.voices=combo(r,self.speaker,['系统中文语音'],29)
        ttk.Button(r,text='试听提醒',command=self.listen).pack(side='left')
        for title,var,start,end in [('朗读音量',self.vol,1,100),('语速',self.rate,-4,5),('识别门槛',self.score,55,98)]:
            r=row(basic);label(r,title)
            ttk.Label(r,textvariable=var,width=5,foreground=AQUA).pack(side='right')
            tk.Scale(r,variable=var,from_=start,to=end,orient='horizontal',showvalue=False,highlightthickness=0,
                bg=BG,troughcolor='#245069',activebackground=AQUA,sliderlength=20,borderwidth=1).pack(side='left',fill='x',expand=True,padx=4)
        tip(basic,'门槛越高越不容易误触。应急操作需在九秒内说对应确认词，例如“星桥确认弹射”。说“星桥取消”可撤销待确认操作。')
        commands=tab('指令与别名')
        r=row(commands);label(r,'查找口令');self.search=tk.StringVar()
        ttk.Entry(r,textvariable=self.search,width=26,font=('Microsoft YaHei UI',10)).pack(side='left')
        self.count=ttk.Label(r,foreground=AQUA);self.count.pack(side='right')
        tip(commands,'下表省略唤醒词。选择普通动作可另加一个说法，留空后更新可删除别名。')
        r=ttk.Frame(commands);r.pack(side='bottom',fill='x',pady=7)
        label(r,'自定义说法')
        self.alias=tk.StringVar()
        ttk.Entry(r,textvariable=self.alias,width=24,font=('Microsoft YaHei UI',10)).pack(side='left')
        ttk.Button(r,text='更新别名',command=self.edit).pack(side='left',padx=8)
        self.table=t=ttk.Treeview(commands,columns=('word','action','alias'),show='headings',style='Pilot.Treeview',selectmode='browse')
        for col,title in zip(t['columns'],('标准口令','功能','自定义说法')):
            t.heading(col,text=title);t.column(col,width=182,minwidth=95)
        sb=ttk.Scrollbar(commands,command=t.yview);t.configure(yscrollcommand=sb.set)
        sb.pack(side='right',fill='y');t.pack(fill='both',expand=True)
        t.bind('<<TreeviewSelect>>',lambda e:self.alias.set(self.aliases.get(t.focus(),'')))
        self.search.trace_add('write',self.populate);self.populate()
        reminders=tab('自动提醒')
        ttk.Checkbutton(reminders,text='开启自动语音提醒，可独立使用，无需打开麦克风',variable=self.alerts).pack(anchor='w',pady=(5,13))
        grid=ttk.Frame(reminders);grid.pack(fill='x')
        for i,(key,title) in enumerate(ALERTS.items()):
            grid.columnconfigure(i%2,weight=1)
            title+=dict(hp=' ≤ 40%',shield=' ≤ 20%',h2=' ≤ 15%',qf=' ≤ 15%',decoy=' ≤ 3',noise=' ≤ 1').get(key,'')
            ttk.Checkbutton(grid,text=title,variable=self.flags[key],padding=(10,8)).grid(row=i//2,column=i%2,sticky='ew',padx=4,pady=4)
        tip(reminders,'仅使用本舰实时遥测。接近警报可能来自地面或障碍物。低速下降、离地不足 80 米且起落架收起时提示检查。相同警报持续期间不反复播报。')
        recent=tab('最近记录')
        tip(recent,'只在本次运行中保留最近十条匹配结果与提醒，不保存录音。语音演练也会显示在这里。')
        self.log=tk.Listbox(recent,font=('Microsoft YaHei UI',11),bg='#102235',fg='#e8f3ff',borderwidth=0,
                            highlightthickness=0,selectbackground='#216e70',activestyle='none')
        self.log.pack(fill='both',expand=True,pady=8)
        ttk.Button(recent,text='清空记录',command=lambda:setattr(voice,'history',[])).pack(anchor='e')
        self.last=None
        threading.Thread(target=self.detect,daemon=True).start()
        self.refresh()

    def detect(self):
        try:self.detection=probe({'probe':True})[0]
        except Exception:self.detection={}
    def refresh(self):
        if self.detection is not None:
            d,self.detection=self.detection,None
            voices=d.get('voices',[])
            self.voices['values']=['系统中文语音']+voices
            self.device.set('中文识别'+('就绪' if d.get('asr') else '不可用')+'    ·    中文声音 '+str(len(voices))+' 个    ·    本机离线')
        self.status.set('当前  ·  '+self.voice.status)
        tip={'唤醒词':self.wake.get()+'打开外灯','按住右 Ctrl':'按住右 Ctrl，等半秒说“打开外灯”，说完再松开','连续识别':'直接说“打开外灯”'}[self.trigger.get()]
        self.example.set('试说    '+tip)
        if self.last!=self.voice.history:
            self.last=self.voice.history[:]
            self.log.delete(0,'end')
            for v in self.last:self.log.insert('end',v)
        self.w.after(250,self.refresh)
    def populate(self,*_):
        q=self.search.get().strip()
        self.table.delete(*self.table.get_children())
        for word,it in COMMANDS.items():
            label=NAMES.get(it.key,it.key)
            if it.key in DANGER:label='应急 · '+label
            alias=self.aliases.get(word,'')
            if q in word+label+alias:self.table.insert('','end',iid=word,values=(word,label,alias))
        self.count.configure(text=str(len(self.table.get_children()))+' 条口令')
    def edit(self):
        key=self.table.focus()
        if not key:return
        tmp=self.aliases.copy()
        if self.alias.get().strip():tmp[key]=self.alias.get().strip()
        else:tmp.pop(key,None)
        try:vocabulary(tmp)
        except ValueError as exc:
            messagebox.showwarning('别名',str(exc),parent=self.w);return
        self.aliases=tmp;self.populate()
        if self.table.exists(key):self.table.selection_set(key);self.table.focus(key);self.table.see(key)
    def settings(self):
        return checked(dict(mode=MODES.index(self.mode.get()),trigger=TRIGGERS.index(self.trigger.get()),
               wake=self.wake.get().strip(),voice='' if self.speaker.get()=='系统中文语音' else self.speaker.get(),
               volume=self.vol.get(),rate=self.rate.get(),threshold=self.score.get(),alerts=self.alerts.get(),
               enabled=[k for k,v in self.flags.items() if v.get()],aliases=self.aliases.copy()))
    def listen(self):
        try:
            cfg=self.settings()
            self.voice.preview_line('星桥就绪。请检查起落架。',cfg)
        except ValueError as exc:messagebox.showwarning('设置',str(exc),parent=self.w)
    def off(self):
        self.mode.set(MODES[0]);self.alerts.set(False)
        self.voice.close()
        try:
            cfg=dict(self.voice.cfg,mode=0,alerts=False)
            save_settings(cfg)
            self.voice.apply(cfg)
        except OSError:
            messagebox.showwarning('语音','本次已关闭，但无法保存设置。',parent=self.w)
    def save(self):
        try:
            cfg=self.settings()
            save_settings(cfg)
            self.voice.apply(cfg)
        except (OSError,ValueError) as exc:messagebox.showwarning('无法保存',str(exc),parent=self.w)
