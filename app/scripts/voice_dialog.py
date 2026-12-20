"""Desktop-only settings for the local flight assistant."""
import tkinter as tk
from tkinter import ttk, messagebox
import threading
import queue
import pilot_models as pm
import pilot_sound
from pilot_enroll import Enrollment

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
        self.options={'SenseVoice Small · CPU':'sensevoice','Paraformer · CPU':'paraformer','Windows 中文识别':'windows'}
        self.engine=tk.StringVar(value=next(t for t,k in self.options.items() if k==(cfg['engine'] if cfg['enhanced'] else 'windows')))
        self.auth=tk.BooleanVar(value=cfg['auth'])
        self.training=None
        self.train_msg=tk.StringVar(value='本机已录入声纹' if pm.TEMPLATE.exists() else '尚未录入，请在安静环境戴耳机，按提示读五句。')
        w.bind('<Destroy>',self.dispose,add='+')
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
        r=row(basic);label(r,'识别引擎');combo(r,self.engine,list(self.options),25)
        ttk.Label(r,text='SenseVoice 不可用时自动切至 Paraformer',foreground=MUTED,font=('Microsoft YaHei UI',9)).pack(side='left')
        r=row(basic);label(r,'语音指令');combo(r,self.mode,MODES);label(r,'触发方式');combo(r,self.trigger,TRIGGERS,15)
        r=row(basic);label(r,'我的唤醒词');ttk.Entry(r,textvariable=self.wake,width=15,font=('Microsoft YaHei UI',10)).pack(side='left',padx=(0,12))
        ttk.Button(r,text='恢复星桥',command=lambda:self.wake.set('星桥')).pack(side='left')
        ttk.Label(r,text='  任选二至八个汉字，和口令一起说',foreground=MUTED,font=('Microsoft YaHei UI',9)).pack(side='left')
        self.example=tk.StringVar()
        ttk.Label(basic,textvariable=self.example,foreground=AQUA,wraplength=640).pack(anchor='w',pady=5)
        tip(basic,'演练只回读，实飞才执行。使用电脑默认麦克风，建议戴耳机并到「声纹」录入自己的声音。')
        r=row(basic);label(r,'朗读声音');self.voices=combo(r,self.speaker,['系统中文语音']+pilot_sound.voices(),29)
        ttk.Button(r,text='试听提醒',command=self.listen).pack(side='left')
        for title,var,start,end in [('朗读音量',self.vol,1,100),('语速',self.rate,-4,5),('系统复核门槛',self.score,55,98)]:
            r=row(basic);label(r,title)
            ttk.Label(r,textvariable=var,width=5,foreground=AQUA).pack(side='right')
            tk.Scale(r,variable=var,from_=start,to=end,orient='horizontal',showvalue=False,highlightthickness=0,
                bg=BG,troughcolor='#245069',activebackground=AQUA,sliderlength=20,borderwidth=1).pack(side='left',fill='x',expand=True,padx=4)
        tip(basic,'门槛用于 Windows 识别和应急复核。应急操作须在九秒内说对应确认词，如“星桥确认弹射”，可说“星桥取消”。')
        commands=tab('指令与别名')
        r=row(commands);label(r,'查找口令');self.search=tk.StringVar()
        ttk.Entry(r,textvariable=self.search,width=26,font=('Microsoft YaHei UI',10)).pack(side='left')
        self.count=ttk.Label(r,foreground=AQUA);self.count.pack(side='right')
        tip(commands,'选一行查看全部说法。可填二至十四字的口语短句，用逗号分隔，最多五个。点「更新别名」再保存。')
        self.how=ttk.Label(commands,foreground=AQUA,wraplength=630,font=('Microsoft YaHei UI',9))
        self.how.pack(anchor='w',pady=3)
        r=ttk.Frame(commands);r.pack(side='bottom',fill='x',pady=7)
        label(r,'自定义说法')
        self.alias=tk.StringVar()
        ttk.Entry(r,textvariable=self.alias,width=24,font=('Microsoft YaHei UI',10)).pack(side='left')
        ttk.Button(r,text='更新别名',command=self.edit).pack(side='left',padx=8)
        self.table=t=ttk.Treeview(commands,columns=('word','action','alias'),show='headings',style='Pilot.Treeview',selectmode='browse')
        for col,title in zip(t['columns'],('这样说','功能','自定义说法')):
            t.heading(col,text=title);t.column(col,width=182,minwidth=95)
        sb=ttk.Scrollbar(commands,command=t.yview);t.configure(yscrollcommand=sb.set)
        sb.pack(side='right',fill='y');t.pack(fill='both',expand=True)
        t.bind('<<TreeviewSelect>>',self.select_word)
        self.search.trace_add('write',self.populate);self.populate()
        reminders=tab('自动提醒')
        ttk.Checkbutton(reminders,text='开启自动语音提醒，可独立使用，无需打开麦克风',variable=self.alerts).pack(anchor='w',pady=(5,13))
        grid=ttk.Frame(reminders);grid.pack(fill='x')
        for i,(key,title) in enumerate(ALERTS.items()):
            grid.columnconfigure(i%2,weight=1)
            title+=dict(hp=' ≤ 40%',shield=' ≤ 20%',h2=' ≤ 15%',qf=' ≤ 15%',decoy=' ≤ 3',noise=' ≤ 1').get(key,'')
            ttk.Checkbutton(grid,text=title,variable=self.flags[key],padding=(7,3)).grid(row=i//2,column=i%2,sticky='ew',padx=4,pady=1)
        tip(reminders,'飞行警报优先。改装、装备保险、合约和战斗来自本机日志，仅播报新事件。可在「连接代码」里选择或关闭日志。')
        enroll=tab('声纹')
        ttk.Label(enroll,text='驾驶员声纹',font=('Microsoft YaHei UI',12,'bold'),foreground=AQUA).pack(anchor='w',pady=(2,6))
        ttk.Checkbutton(enroll,text='每条口令都验证驾驶员，包括应急确认',variable=self.auth).pack(anchor='w',pady=3)
        tip(enroll,('已找到 CAM++ 声纹模型。' if pm.available() else '声纹资源不完整。')+'声纹在本机逐句验证，切换识别引擎无需重新录入。')
        ttk.Label(enroll,textvariable=self.train_msg,foreground=AQUA,wraplength=625,font=('Microsoft YaHei UI',11,'bold')).pack(anchor='w',pady=11)
        r=row(enroll)
        self.train_button=ttk.Button(r,text='开始录入',style='Preview.TButton',command=self.start_enroll)
        self.train_button.pack(side='left')
        if not pm.available():self.train_button.state(['disabled'])
        ttk.Button(r,text='取消录入',command=self.abort).pack(side='left',padx=8)
        ttk.Button(r,text='删除本机声纹',command=self.forget).pack(side='right')
        tip(enroll,'点开始后暂停指令和提醒，使用默认麦克风。只保存经当前 Windows 用户加密的声纹特征，不保存原始录音。重录后点保存才覆盖原声纹。')
        tip(enroll,'声纹可能受回放、相似声音及噪声影响，不能防录音冒用。建议先在演练中测试。关闭语音或取消录入会丢弃未保存的样本。')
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
            voices=pilot_sound.voices()+voices
            self.voices['values']=['系统中文语音']+voices
            self.device.set('Windows 中文识别'+('就绪' if d.get('asr') else '不可用')+'    ·    中文声音 '+str(len(voices))+' 个    ·    本机离线')
        if self.training:
            try:
                while True:
                    stage,text=self.training.messages.get_nowait()
                    self.train_msg.set(text)
                    if stage=='done':self.auth.set(True)
                    if stage in ('done','error'):self.train_button.state(['!disabled'])
            except queue.Empty:pass
        self.status.set('当前  ·  '+self.voice.status)
        tip={'唤醒词':'    '.join(self.wake.get()+'，'+t for t in ['开灯','收轮子','还剩多少油']),'按住右 Ctrl':'按住右 Ctrl，等半秒说“开灯”，说完再松开','连续识别':'直接说“开灯”或“还剩多少油”'}[self.trigger.get()]
        self.example.set('试说    '+tip)
        if self.last!=self.voice.history:
            self.last=self.voice.history[:]
            self.log.delete(0,'end')
            for v in self.last:self.log.insert('end',v)
        self.w.after(250,self.refresh)
    def dispose(self,event):
        if event.widget==self.w and self.training:self.training.cancel()
    def start_enroll(self):
        self.voice.close()
        if self.training:self.training.cancel()
        self.train_msg.set('正在准备麦克风，请等第一句出现后再读…')
        self.train_button.state(['disabled'])
        self.training=Enrollment()
    def abort(self):
        if not self.training:return
        self.training.cancel()
        self.training=None
        self.train_button.state(['!disabled'])
        self.auth.set(self.voice.cfg['auth'])
        self.train_msg.set('录入已停止，未改动原声纹。点保存恢复所选语音模式。')
    def forget(self):
        if not pm.TEMPLATE.exists():return
        if not messagebox.askyesno('星桥','删除当前用户的星桥声纹，并关闭语音指令？',default='no',parent=self.w):return
        self.off()
        try:pm.TEMPLATE.unlink(missing_ok=True)
        except OSError:
            messagebox.showwarning('声纹','无法删除，请检查文件权限。',parent=self.w);return
        self.auth.set(False)
        self.train_msg.set('已删除星桥声纹。')
        self.save()
    def select_word(self,*_):
        word=self.table.focus()
        if not word:return
        self.alias.set(self.aliases.get(word,''))
        self.how.configure(text='还可以说    '+'、'.join(self.forms[word]) if len(self.forms[word])>1 else '口令    '+word)
    def populate(self,*_):
        q=self.search.get().strip()
        self.table.delete(*self.table.get_children())
        self.forms={}
        groups={}
        for word,it in COMMANDS.items():groups.setdefault(it,[]).append(word)
        for it,items in groups.items():
            word=next((item for item in items if item in self.aliases),items[0])
            self.forms[word]=items
            label=NAMES.get(it.key,it.key)
            if it.key in DANGER:label=('确认 · ' if it.kind=='confirm' else '应急 · ')+label
            alias=self.aliases.get(word,'')
            if q in ''.join(items)+label+alias:self.table.insert('','end',iid=word,values=(items[0],label,alias))
        self.count.configure(text=str(len(self.table.get_children()))+' 组')
        self.how.configure(text='选择一行，查看这组口令的其他说法')
        self.alias.set('')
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
               auth=self.auth.get(),enhanced=self.options[self.engine.get()]!='windows',
               engine=self.options[self.engine.get()] if self.options[self.engine.get()]!='windows' else self.voice.cfg['engine'],
               logOptions=1,fitOptions=1,fieldOptions=1,insuranceOptions=1,enabled=[k for k,v in self.flags.items() if v.get()],aliases=self.aliases.copy()))
    def listen(self):
        if self.training:return
        try:
            cfg=self.settings()
            self.voice.preview_line('星桥就绪。请检查起落架。',cfg)
        except ValueError as exc:messagebox.showwarning('设置',str(exc),parent=self.w)
    def off(self):
        self.abort()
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
            if self.training:
                if not self.training.done:raise ValueError('请完成录入，或先点取消录入')
                pm.save_signature(self.training.samples)
                self.training.samples.clear()
                self.training=None
                cfg['auth']=True
                self.auth.set(True)
                self.train_msg.set('声纹已加密保存。')
            if cfg['auth'] and (not pm.TEMPLATE.is_file() or not pm.available()):
                raise ValueError('请先在声纹页录入五句，并检查模型资源')
            save_settings(cfg)
            self.voice.apply(cfg)
        except (OSError,ValueError) as exc:messagebox.showwarning('无法保存',str(exc),parent=self.w)
