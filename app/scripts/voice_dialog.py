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

import hub_style as ui

MUTED=ui.DIM
BG=ui.BG
_pack_install=threading.Lock()

class VoiceDialog:
    def __init__(self,root,voice):
        self.voice=voice
        ui.install(root)
        self.w=w=tk.Toplevel(root,bg=BG)
        w.withdraw()
        w.title('星桥 · 语音副驾驶')
        w.transient(root)
        w.bind('<Escape>',lambda _:w.destroy())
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
        self.import_results=queue.SimpleQueue()
        self.pack_ready=pm.available()
        self._layout()
        fields=(self.mode,self.trigger,self.wake,self.speaker,self.alerts,self.engine,self.auth,
                self.vol,self.rate,self.score,*self.flags.values())
        self._watched=[(v,v.trace_add('write',self._edited)) for v in fields]
        self.last=None
        self._job=None
        threading.Thread(target=self.detect,daemon=True).start()
        self.refresh()
        ui.place(w,root,892,786 if not self.pack_ready else 718,minimum=(632,420))
        w.deiconify()

    def _layout(self):
        w=self.w
        p=lambda n:ui.px(w,n)
        top=tk.Frame(w,bg=BG)
        top.pack(fill='x',padx=p(22),pady=(p(17),p(15)))
        ui.label(top,image=ui.icon(w,'voice',29,ui.AMBER)).pack(side='left')
        ui.label(top,'语音副驾驶',size=21,bold=True).pack(side='left',padx=p(12))
        ui.flow(top,var=self.status,color=ui.BLUE).pack(side='left',fill='x',expand=True)
        bottom=tk.Frame(w,bg=BG)
        bottom.pack(side='bottom',fill='x',padx=p(22),pady=p(15))
        self.apply_btn=ui.btn(bottom,'保存并应用',self.save,'Primary')
        self.apply_btn.pack(side='right')
        self.off_btn=ui.btn(bottom,'关闭副驾语音',self.off,'Danger')
        self.off_btn.pack(side='right',padx=p(10))
        self.feedback=tk.StringVar(w,value='保存后生效，仅保留在本机。导航语音在地图中单独设置。')
        ui.flow(bottom,var=self.feedback,color=MUTED,size=13).pack(side='left',fill='x',expand=True)
        style=ttk.Style(w)
        style.configure('Pilot.TNotebook',background=BG,borderwidth=0,bordercolor=BG,
                        lightcolor=BG,darkcolor=BG,tabmargins=(0,0,0,p(10)))
        style.configure('Pilot.TNotebook.Tab',background=BG,foreground=MUTED,borderwidth=0,
                        lightcolor=BG,darkcolor=BG,bordercolor=BG,padding=(p(15),p(8)),font=ui.font(w,14,True))
        style.map('Pilot.TNotebook.Tab',background=[('selected',ui.PANEL),('active','#162942')],
                  foreground=[('selected',ui.AMBER),('active',ui.TEXT)],
                  bordercolor=[('selected',ui.EDGE)],lightcolor=[('selected',ui.PANEL)],
                  darkcolor=[('selected',ui.PANEL)])
        style.configure('Pilot.Treeview',background=ui.DEEP,fieldbackground=ui.DEEP,foreground=ui.TEXT,
                        bordercolor=ui.EDGE,lightcolor=ui.DEEP,darkcolor=ui.DEEP,
                        rowheight=p(31),font=ui.font(w,14),borderwidth=0)
        style.configure('Pilot.Treeview.Heading',background='#1b3554',foreground=ui.TEXT,
                        bordercolor=ui.EDGE,lightcolor=ui.EDGE,darkcolor=ui.EDGE,
                        font=ui.font(w,14,True),padding=(p(4),p(6)))
        style.map('Pilot.Treeview',background=[('selected','#224573')],foreground=[('selected',ui.TEXT)])
        self.tabs=tabs=ttk.Notebook(w,style='Pilot.TNotebook')
        tabs.pack(fill='both',expand=True,padx=p(20))
        tabs.enable_traversal()
        self.areas=[]
        def tab(title):
            area=ui.Scroll(tabs)
            tabs.add(area.outer,text=title)
            self.areas.append(area)
            return area.body
        def panel(parent,pad=16):
            frame=ui.card(parent,pad)
            frame.pack(fill='x',pady=(0,p(10)))
            return frame.panel
        def row(parent,top=0):
            f=tk.Frame(parent,bg=parent.cget('background'))
            f.pack(fill='x',pady=(p(top),0))
            return f
        def tip(parent,text,color=MUTED):
            ui.flow(parent,text,color=color,size=13).pack(fill='x',pady=(p(6),0))
        def combo(parent,var,values):
            c=ttk.Combobox(parent,textvariable=var,values=values,state='readonly',width=8,font=ui.font(w))
            c.pack(side='left',expand=True,fill='x')
            return c
        basic=tab('驾驶设置')
        if not self.pack_ready:
            info=panel(basic,13)
            self.import_btn=ui.btn(info,'导入语音包',self.install_pack,'Secondary')
            self.import_btn.pack(side='right',padx=(p(10),0))
            self.pack_message=tk.StringVar(w,value='增强语音指令和声纹需要离线模型。可直接导入语音包，或将包内的 app 文件夹合并到星桥目录，再打开此页。导航播报和自动提醒可单独使用。')
            self.pack_note=ui.flow(info,var=self.pack_message,color=ui.AMBER,size=13)
            self.pack_note.pack(side='left',expand=True,fill='x')
        general=panel(basic)
        ui.label(general,'驾驶口令',bold=True,size=16).pack(anchor='w')
        tip(general,'演练只回读，实飞才执行。请使用默认麦克风，建议戴耳机并录入声纹。')
        def field(group,r,c,title):
            cell=tk.Frame(group,bg=ui.PANEL)
            cell.grid(row=r,column=c,sticky='ew',padx=(0,p(14) if not c else 0),pady=(0,p(10)))
            ui.label(cell,title,width=8).pack(side='left')
            return cell
        form=row(general,12)
        for c in range(2):
            form.columnconfigure(c,weight=1,uniform='controls')
        self.mode_box=combo(field(form,0,0,'语音指令'),self.mode,MODES)
        combo(field(form,0,1,'触发方式'),self.trigger,TRIGGERS)
        self.engine_box=combo(field(form,1,0,'识别引擎'),self.engine,list(self.options))
        wake=field(form,1,1,'唤醒词')
        ui.btn(wake,'恢复星桥',lambda:self.wake.set('星桥')).pack(side='right',padx=(p(8),0))
        ttk.Entry(wake,textvariable=self.wake,width=5,font=ui.font(w)).pack(side='left',fill='x',expand=True)
        self.example=tk.StringVar(w)
        ui.flow(general,var=self.example,color=ui.BLUE,size=14).pack(fill='x')
        tip(general,'唤醒词用二至八个汉字。SenseVoice 不可用时自动尝试 Paraformer。')
        sound=panel(basic)
        ui.label(sound,'播报与复核',bold=True,size=16).pack(anchor='w')
        r=row(sound,9)
        ui.label(r,'朗读声音',width=10).pack(side='left')
        ui.btn(r,'试听提醒',self.listen).pack(side='right',padx=(p(8),0))
        self.voices=combo(r,self.speaker,['系统中文语音']+pilot_sound.voices())
        for title,var,start,end in [('朗读音量',self.vol,1,100),('朗读语速',self.rate,-4,5),
                                    ('复核门槛',self.score,55,98)]:
            r=row(sound,9)
            ui.label(r,title,width=10).pack(side='left')
            ui.label(r,var=var,width=4,color=ui.BLUE,bold=True).pack(side='right',padx=(p(14),0))
            tk.Scale(r,variable=var,from_=start,to=end,orient='horizontal',showvalue=False,
                     bg=ui.BLUE,troughcolor='#29496a',activebackground=ui.AMBER,sliderlength=p(21),
                     width=p(13),borderwidth=0,highlightthickness=1,highlightcolor=ui.AMBER,
                     highlightbackground=ui.PANEL,relief='flat',sliderrelief='flat',takefocus=True).pack(
                     side='left',fill='x',expand=True)
        tip(sound,'门槛用于 Windows 识别和应急复核。应急操作须在九秒内说对应确认词，如“星桥确认弹射”，也可说“星桥取消”。')
        ui.flow(sound,var=self.device,color=ui.BLUE,size=13).pack(fill='x',pady=(p(8),0))

        commands=tab('指令与别名')
        r=row(commands,3)
        r.pack_configure(pady=(p(3),p(11)))
        ui.label(r,'查找口令',bold=True).pack(side='left',padx=(0,p(12)))
        self.count=ui.label(r,color=ui.BLUE)
        self.count.pack(side='right',padx=(p(14),p(6)))
        self.search=tk.StringVar(w)
        ttk.Entry(r,textvariable=self.search,width=15,font=ui.font(w)).pack(side='left',fill='x',expand=True)
        edit=panel(commands)
        # Keep editing actions next to the selected command, above the independently scrolling list.
        self.how=ui.flow(edit,color=ui.BLUE)
        self.how.pack(fill='x')
        r=row(edit,8)
        ui.label(r,'自定义说法').pack(side='left',padx=(0,p(10)))
        self.alias=tk.StringVar(w)
        ui.btn(r,'更新别名',self.edit,'Secondary').pack(side='right',padx=(p(10),0))
        entry=ttk.Entry(r,textvariable=self.alias,width=12,font=ui.font(w))
        entry.pack(side='left',fill='x',expand=True)
        entry.bind('<Return>',lambda _:self.edit())
        tip(edit,'每条二至十四字，最多五条，用逗号分隔。点「更新别名」后再保存。')
        r=row(commands)
        self.table=t=ttk.Treeview(r,columns=('word','action','alias'),show='headings',height=9,
                                  style='Pilot.Treeview',selectmode='browse')
        for col,title in zip(t['columns'],('这样说','功能','自定义说法')):
            t.heading(col,text=title)
            t.column(col,width=p(168),minwidth=p(80),anchor='w')
        sb=ttk.Scrollbar(r,command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side='right',fill='y')
        t.pack(fill='both',expand=True)
        t.bind('<<TreeviewSelect>>',self.select_word)
        self.search.trace_add('write',self.populate)
        self.populate()

        reminders=tab('自动提醒')
        settings=panel(reminders)
        self.reminder_toggle=ui.switch(settings,self.alerts,self._sync_reminders,'启用自动语音提醒',glass=True)
        self.reminder_toggle.pack(anchor='w')
        tip(settings,'可独立使用，无需开启麦克风。飞行警报优先。日志提醒只播报新事件，可在「连接代码」里选择或关闭日志。')
        self.reminder_items=[]
        grid=panel(reminders,14)
        for i,(key,title) in enumerate(ALERTS.items()):
            grid.columnconfigure(i%2,weight=1,uniform='alerts')
            title+=dict(hp=' ≤ 40%',shield=' ≤ 20%',h2=' ≤ 15%',qf=' ≤ 15%',decoy=' ≤ 3',noise=' ≤ 1').get(key,'')
            toggle=ui.switch(grid,self.flags[key],None,title,glass=True)
            toggle.grid(row=i//2,column=i%2,sticky='w',padx=p(7),pady=p(7))
            self.reminder_items.append(toggle)
        self._sync_reminders()

        enroll=tab('声纹')
        auth=panel(enroll)
        ui.label(auth,'驾驶员声纹',size=18,bold=True).pack(anchor='w',pady=(0,p(12)))
        ui.switch(auth,self.auth,None,'每条口令都验证驾驶员，包括应急确认',glass=True).pack(anchor='w')
        self.auth_note=tk.StringVar(w,value=self.auth_hint())
        ui.flow(auth,var=self.auth_note,color=MUTED,size=13).pack(fill='x',pady=(p(9),0))
        train=panel(enroll)
        ui.flow(train,var=self.train_msg,color=ui.BLUE,size=16,bold=True).pack(fill='x')
        r=row(train,15)
        self.train_button=ui.btn(r,'开始录入',self.start_enroll,'Secondary')
        self.train_button.pack(side='left')
        if not self.pack_ready:self.train_button.state(['disabled'])
        ui.btn(r,'取消录入',self.abort).pack(side='left',padx=p(8))
        ui.btn(r,'删除本机声纹',self.forget,'Danger').pack(side='right')
        tip(train,'开始后暂停指令和提醒，使用默认麦克风。只保存经当前 Windows 用户加密的声纹特征，不保存原始录音。重录后点保存才覆盖原声纹。')
        tip(train,'声纹可能受回放、相似声音及噪声影响，不能防录音冒用。建议先在演练中测试。关闭语音或取消录入会丢弃未保存的样本。')

        recent=tab('最近记录')
        history=panel(recent)
        r=row(history)
        self.clear_history=ui.btn(r,'清空记录',lambda:setattr(self.voice,'history',[]))
        self.clear_history.pack(side='right',padx=(p(10),0))
        ui.flow(r,'仅保留本次运行中最近十条口令、演练与提醒，不保存录音。',color=MUTED).pack(side='left',fill='x',expand=True)
        self.log=tk.Listbox(history,font=ui.font(w),bg=ui.DEEP,fg=ui.TEXT,borderwidth=0,height=12,
                            highlightthickness=0,selectbackground='#254c77',activestyle='none',
                            exportselection=False)
        self.log.pack(fill='both',expand=True,pady=(p(10),0))
        self.empty=tk.Frame(history,bg=ui.DEEP)
        ui.label(self.empty,image=ui.icon(w,'voice',36)).pack(pady=(0,p(12)))
        ui.label(self.empty,'暂无语音记录',color=ui.DIM).pack()
        sc=ttk.Scrollbar(history,orient='horizontal',command=self.log.xview)
        self.log.configure(xscrollcommand=sc.set)
        sc.pack(fill='x')

    def _sync_reminders(self):
        for item in self.reminder_items:
            item.state(['!disabled' if self.alerts.get() else 'disabled'])

    def auth_hint(self):
        return ('已找到 CAM++ 声纹模型。' if self.pack_ready else '请先在驾驶设置中导入语音包。')+'声纹在本机逐句验证，切换识别引擎无需重新录入。'

    def install_pack(self):
        from tkinter import filedialog
        if _pack_install.locked():
            self.pack_message.set('已有语音包正在导入，请稍候。')
            return
        path=filedialog.askopenfilename(parent=self.w,title='选择星桥离线语音包',
                                         filetypes=[('星桥语音包','*.zip')])
        if not path or not _pack_install.acquire(blocking=False):return
        self.pack_message.set('正在本机校验并导入语音资源…')
        self.import_btn.state(['disabled'])
        def work():
            try:
                pm.install_voice_pack(path)
            except ValueError as exc:
                note=str(exc) or '语音包校验未通过。'
            except Exception:
                note='无法导入，请检查语音包文件和当前用户目录的写入权限。'
            else:
                note=''
            finally:
                _pack_install.release()
            self.import_results.put(note)
        threading.Thread(target=work,name='voice-pack-import',daemon=False).start()

    def finish_import(self):
        try:note=self.import_results.get_nowait()
        except queue.Empty:return
        self.pack_ready=pm.available()
        self.auth_note.set(self.auth_hint())
        if note or not self.pack_ready:
            self.pack_message.set(note or '语音资源不完整，请检查版本后重试。')
            self.import_btn.state(['!disabled'])
            return
        self.train_button.state(['!disabled'])
        self.pack_message.set('语音包导入成功。请选择识别模式并保存，即可使用。')
        self.pack_note.configure(fg=ui.BLUE)
        self.import_btn.configure(text='已导入')

    def detect(self):
        try:self.detection=probe({'probe':True})[0]
        except Exception:self.detection={}
    def refresh(self):
        self.finish_import()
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
        if self.status.get()!=self.voice.status:self.status.set(self.voice.status)
        tip={'唤醒词':'    '.join(self.wake.get()+'，'+t for t in ['开灯','收轮子','还剩多少油']),'按住右 Ctrl':'按住右 Ctrl，等半秒说“开灯”，说完再松开','连续识别':'直接说“开灯”或“还剩多少油”'}[self.trigger.get()]
        example='试说    '+tip
        if self.example.get()!=example:self.example.set(example)
        if self.last!=self.voice.history:
            self.last=self.voice.history[:]
            self.log.delete(0,'end')
            self.clear_history.state(['!disabled' if self.last else 'disabled'])
            if self.last:self.empty.place_forget()
            else:self.empty.place(in_=self.log,relx=.5,rely=.5,anchor='center')
            for v in self.last:self.log.insert('end',v)
        self._job=self.w.after(250,self.refresh)
    def dispose(self,event):
        if event.widget==self.w:
            if getattr(self,'_job',None):self.w.after_cancel(self._job)
            for v,key in getattr(self,'_watched',()):
                v.trace_remove('write',key)
            if self.training:self.training.cancel()
    def _edited(self,*_):
        self.feedback.set('有未保存的调整，点「保存并应用」后生效。')
    def start_enroll(self):
        if not pm.available():
            self.train_msg.set('未找到完整的离线模型，请重新打开语音设置并导入语音包。')
            return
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
        if self.aliases!=tmp:self._edited()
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
        self._sync_reminders()
        self.voice.close()
        try:
            cfg=dict(self.voice.cfg,mode=0,alerts=False)
            save_settings(cfg)
            self.voice.apply(cfg)
            self.feedback.set('语音指令与自动提醒已关闭')
        except OSError:
            messagebox.showwarning('语音','本次已关闭，但无法保存设置。',parent=self.w)
    def save(self):
        try:
            cfg=self.settings()
            if self.training and not pm.available():
                raise ValueError('语音包不可用，请取消录入后重新导入。原声纹未改动。')
            if cfg['mode'] and cfg['enhanced'] and not pm.available():
                raise ValueError('请先导入语音包，或在识别引擎选择 Windows 中文识别。关闭语音指令后，可单独启用自动提醒。')
            if self.training:
                if not self.training.done:raise ValueError('请完成录入，或先点取消录入')
                pm.save_signature(self.training.samples)
                self.training.samples.clear()
                self.training=None
                cfg['auth']=True
                self.auth.set(True)
                self.train_msg.set('声纹已加密保存。')
            if cfg['mode'] and cfg['auth'] and (not pm.TEMPLATE.is_file() or not pm.available()):
                raise ValueError('请先在声纹页录入五句，并检查模型资源')
            save_settings(cfg)
            self.voice.apply(cfg)
            self.feedback.set('设置已保存并应用')
        except (OSError,ValueError) as exc:messagebox.showwarning('无法保存',str(exc),parent=self.w)
