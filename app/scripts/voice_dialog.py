"""Desktop-only settings for the local flight assistant."""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading
import queue
import pilot_models as pm
import pilot_sound
import custom_voice
from pilot_enroll import Enrollment

from bridge_voice import MODES, TRIGGERS, save_settings, checked
from bridge_audio import probe
from bridge_commands import ALERTS, COMMANDS, DANGER, vocabulary
from cockpit import NAMES

import hub_style as ui

MUTED=ui.DIM
BG=ui.BG
_pack_install=threading.Lock()
_wav_install=threading.Lock()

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
        self.pack_busy=False
        self.devices=None
        self.wav_results=queue.SimpleQueue()
        self.pack_ready=pm.available()
        self._layout()
        fields=(self.mode,self.trigger,self.wake,self.speaker,self.alerts,self.engine,self.auth,
                self.vol,self.rate,self.score,*self.flags.values())
        self._watched=[(v,v.trace_add('write',self._edited)) for v in fields]
        self.last=None
        self._job=None
        threading.Thread(target=self.detect,daemon=True).start()
        self.refresh()
        ui.place(w,root,892,786,minimum=(632,420))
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
        self.feedback=tk.StringVar(w,value='驾驶设置保存后生效。播报录音可单独启用或恢复。')
        ui.flow(bottom,var=self.feedback,color=MUTED,size=13).pack(side='left',fill='x',expand=True)
        style=ttk.Style(w)
        style.configure('Pilot.TNotebook',background=BG,borderwidth=0,bordercolor=BG,
                        lightcolor=BG,darkcolor=BG,tabmargins=(0,0,0,p(10)))
        style.configure('Pilot.TNotebook.Tab',background=ui.PANEL,foreground=MUTED,borderwidth=0,
                        lightcolor=ui.PANEL,darkcolor=ui.PANEL,bordercolor=ui.BG,padding=(p(13),p(9)),font=ui.font(w,14,True))
        style.map('Pilot.TNotebook.Tab',background=[('selected',ui.AMBER),('active','#1b4151')],
                  foreground=[('selected',ui.BG),('active',ui.TEXT)],
                  expand=[('selected',(0,0,0,0))],padding=[('selected',(p(13),p(9)))],
                  bordercolor=[('selected',ui.AMBER)],lightcolor=[('selected',ui.AMBER)],
                  darkcolor=[('selected',ui.AMBER)])
        style.configure('Pilot.Treeview',background=ui.DEEP,fieldbackground=ui.DEEP,foreground=ui.TEXT,
                        bordercolor=ui.EDGE,lightcolor=ui.DEEP,darkcolor=ui.DEEP,
                        rowheight=p(31),font=ui.font(w,14),borderwidth=0)
        style.configure('Pilot.Treeview.Heading',background='#1c3946',foreground=ui.TEXT,
                        bordercolor=ui.EDGE,lightcolor=ui.EDGE,darkcolor=ui.EDGE,
                        font=ui.font(w,14,True),padding=(p(4),p(6)))
        style.map('Pilot.Treeview',background=[('selected','#23546a')],foreground=[('selected',ui.TEXT)])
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
        info=panel(basic,13)
        self.import_btn=ui.btn(info,'导入语音包 ZIP',self.install_pack,'Secondary')
        self.import_btn.pack(side='right',padx=(p(10),0))
        self.pack_message=tk.StringVar(w,value=self.pack_hint())
        self.pack_note=ui.flow(info,var=self.pack_message,color=ui.BLUE if self.pack_ready else ui.AMBER,size=13)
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
        ui.label(r,'默认声音',width=10).pack(side='left')
        ui.btn(r,'试听提醒',self.listen).pack(side='right',padx=(p(8),0))
        self.voices=combo(r,self.speaker,['系统中文语音']+pilot_sound.voices())
        for title,var,start,end in [('朗读音量',self.vol,1,100),('朗读语速',self.rate,-4,5),
                                    ('复核门槛',self.score,55,98)]:
            r=row(sound,9)
            ui.label(r,title,width=10).pack(side='left')
            ui.label(r,var=var,width=4,color=ui.BLUE,bold=True).pack(side='right',padx=(p(14),0))
            tk.Scale(r,variable=var,from_=start,to=end,orient='horizontal',showvalue=False,
                     bg=ui.BLUE,troughcolor='#284a59',activebackground=ui.AMBER,sliderlength=p(21),
                     width=p(13),borderwidth=0,highlightthickness=1,highlightcolor=ui.AMBER,
                     highlightbackground=ui.PANEL,relief='flat',sliderrelief='flat',takefocus=True).pack(
                     side='left',fill='x',expand=True)
        tip(sound,'门槛用于 Windows 识别和应急复核。应急操作须在九秒内说对应确认词，如“星桥确认弹射”，也可说“星桥取消”。')
        ui.flow(sound,var=self.device,color=ui.BLUE,size=13).pack(fill='x',pady=(p(8),0))

        recordings=tab('播报录音')
        make=panel(recordings)
        r=row(make)
        ui.label(r,'制作自定义声音',bold=True,size=16).pack(side='left')
        ui.btn(r,'导出台词和 AI 说明',self.export_lines,'Secondary').pack(side='right')
        tip(make,'把制作说明交给能离线配音的 AI 工具，也可自行录制。先试听三句，满意后按常用表或完整表挑选。只用获授权的声音。')
        tip(make,'每句一个 WAV，建议 24 kHz、16 位 PCM、单声道。按清单命名，放在同一文件夹。')
        bank=panel(recordings)
        r=row(bank)
        self.wav_state=tk.StringVar(w)
        self.wav_import=ui.btn(r,'导入 WAV 文件夹',self.install_recordings,'Secondary')
        self.wav_import.pack(side='right',padx=(p(10),0))
        self.wav_add=ui.btn(r,'添加或替换 WAV',lambda:self.install_recordings(True))
        self.wav_add.pack(side='right',padx=(p(10),0))
        ui.flow(r,var=self.wav_state,color=ui.BLUE,bold=True,size=15).pack(side='left',fill='x',expand=True)
        r=row(bank,10)
        self.wav_find=tk.StringVar(w)
        ui.label(r,'查找录音').pack(side='left',padx=(0,p(12)))
        ttk.Entry(r,textvariable=self.wav_find,width=12,font=ui.font(w)).pack(side='left',fill='x',expand=True)
        self.wav_find.trace_add('write',self.show_recordings)
        r=row(bank,9)
        self.wav_table=t=ttk.Treeview(r,columns=('group','line','file'),show='headings',height=5,
                                    style='Pilot.Treeview',selectmode='browse')
        for col,title,width in [('group','用途',87),('line','完整台词',260),('file','文件名',210)]:
            t.heading(col,text=title)
            t.column(col,width=p(width),minwidth=p(74),anchor='w',stretch=col!='group')
        sb=ttk.Scrollbar(r,command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side='right',fill='y')
        t.pack(fill='both',expand=True)
        t.bind('<Double-1>',self.preview_recording)
        r=row(bank,12)
        self.wav_preview=ui.btn(r,'试听选中',self.preview_recording)
        self.wav_preview.pack(side='left')
        self.wav_enable=ui.btn(r,'启用这组录音',lambda:self.enable_recordings(True),'Primary')
        self.wav_enable.pack(side='right')
        self.wav_reset=ui.btn(r,'恢复默认',lambda:self.enable_recordings(False))
        self.wav_reset.pack(side='right',padx=p(10))
        self.wav_note=tk.StringVar(w,value='这里的启用和恢复立即生效。未录的句子使用原来的声音。')
        ui.flow(bank,var=self.wav_note,color=ui.AMBER,size=13).pack(fill='x',pady=(p(10),0))
        tip(bank,'启用后，配对设备可能收到导航录音。地图选系统语音或静音时仍按原设置。副驾音量和语速可在驾驶设置中调整。')
        self.load_recordings()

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
        groups=[
            ('飞行风险','missile hit near hp shield gear'.split()),
            ('燃料与航行','h2 qf qtReady qt land'.split()),
            ('人员与装备','groundVitals groundDown weaponCheck loadoutCover'.split()),
            ('战斗与任务','decoy noise combatLog missionLog rewardLog'.split()),
        ]
        # A new event remains configurable before it has a dedicated group.
        known={k for _,keys in groups for k in keys}
        extra=[k for k in ALERTS if k not in known]
        if extra:groups.append(('其他提醒',extra))
        board=row(reminders)
        limits=dict(hp='≤ 40%',shield='≤ 20%',h2='≤ 15%',qf='≤ 15%',decoy='≤ 3',noise='≤ 1')
        for index,(caption,keys) in enumerate(groups):
            board.columnconfigure(index%2,weight=1,uniform='alerts')
            group=ui.card(board,12)
            group.grid(row=index//2,column=index%2,sticky='nsew',
                       padx=(p(5),0) if index%2 else (0,p(5)),pady=(0,p(10)))
            ui.label(group.panel,caption,size=15,bold=True).pack(fill='x')
            ui.rule(group.panel).pack(fill='x',pady=(p(7),p(4)))
            for key in keys:
                if key not in ALERTS:continue
                line=row(group.panel)
                line.pack_configure(pady=p(4))
                toggle=ui.switch(line,self.flags[key],None,ALERTS[key],glass=True)
                toggle.pack(side='left')
                if key in limits:
                    ui.label(line,limits[key],size=13,color=ui.DIM).pack(side='right')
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
                            highlightthickness=0,selectbackground='#215464',activestyle='none',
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
        return ('已找到 CAM++ 声纹模型。' if self.pack_ready else '请先在驾驶设置中导入语音包 ZIP。')+'声纹在本机逐句验证，切换识别引擎无需重新录入。'

    def load_recordings(self):
        self.wav_active,self.wav_files=custom_voice.status()
        self.wav_busy=_wav_install.locked()
        total=len(self.wav_files)
        nav=sum(name.startswith('nav_') for name in self.wav_files)
        state='自定义声音已启用' if self.wav_active else '使用默认声音'
        self.wav_state.set(f'{state}    ·    导航 {nav} 句    副驾 {total-nav} 句' if total else '尚未导入    ·    下表为三句示例')
        self.wav_import.state(['disabled' if self.wav_busy else '!disabled'])
        self.wav_add.state(['disabled' if self.wav_busy else '!disabled'])
        self.wav_enable.state(['!disabled' if total and not self.wav_active and not self.wav_busy else 'disabled'])
        self.wav_reset.state(['!disabled' if self.wav_active and not self.wav_busy else 'disabled'])
        self.show_recordings()

    def show_recordings(self,*_):
        key=self.wav_find.get().strip().casefold()
        table=self.wav_table
        table.delete(*table.get_children())
        table.tag_configure('alternate',background='#0b1e29')
        odd=False
        for name in self.wav_files or custom_voice.SAMPLES:
            group,line=custom_voice.catalog()[name]
            if key in (group+line+name).casefold():
                table.insert('','end',iid=name,values=(group,line,name),tags=('alternate',) if odd else ())
                odd=not odd
        items=table.get_children()
        if items:
            table.selection_set(items[0])
            table.focus(items[0])
        self.wav_preview.state(['!disabled' if self.wav_files and items and not self.wav_busy else 'disabled'])

    def export_lines(self):
        folder=filedialog.askdirectory(parent=self.w,title='选择文件夹，导出台词 CSV 和 AI 制作说明',mustexist=True)
        if not folder:return
        try:
            count=custom_voice.export_templates(folder)
        except ValueError as exc:self.wav_note.set(str(exc))
        except OSError:self.wav_note.set('无法导出，请选择有写入权限的新文件夹。')
        else:self.wav_note.set(f'已导出常用 {len(custom_voice.COMMON)} 句、完整 {count} 句和《{custom_voice.GUIDE}》。可先单独把说明交给配音工具。')

    def install_recordings(self,merge=False):
        if merge:
            source=filedialog.askopenfilenames(parent=self.w,title='选择要添加或替换的录音',filetypes=[('播报录音','*.wav')])
            action=custom_voice.update_files
            note='只添加或替换选中的文件，保留其余录音。'
        else:
            source=filedialog.askdirectory(parent=self.w,title='选择按清单命名的 WAV 文件夹',mustexist=True)
            action=custom_voice.install
            note='将替换整组录音。如要保留其他录音，请取消并选择「添加或替换 WAV」。'
        if not source:return
        if self.wav_files and not messagebox.askyesno('更换录音',note+'成功后会切回默认声音，试听后可重新启用。原始文件不变。',
                                                    default='no',parent=self.w):return
        if not _wav_install.acquire(blocking=False):return
        self.wav_note.set('正在本机检查录音，完成后请试听并启用。')
        self.load_recordings()
        def work():
            try:
                files=action(source)
                note=f'录音已更新，现有 {len(files)} 句。请先试听，确认后点「启用这组录音」。'
            except ValueError as exc:note='未导入。'+str(exc)
            except Exception:note='未导入。请检查文件、读写权限和磁盘空间。'
            finally:_wav_install.release()
            self.wav_results.put(note)
        threading.Thread(target=work,name='custom-voice-import',daemon=False).start()

    def preview_recording(self,*_):
        selected=self.wav_table.selection()
        if not selected or not self.wav_files or self.wav_busy:return
        if self.training:
            self.wav_note.set('录入声纹期间无法试听。')
            return
        name=selected[0]
        wav=custom_voice.audio(name,self.vol.get(),self.rate.get(),preview=True)
        if not wav:
            self.wav_note.set('录音缺失或受损，请重新导入。')
            return
        self.voice.preview_line(wav,self.voice.cfg)
        self.wav_note.set('试听    '+custom_voice.catalog()[name][1])

    def enable_recordings(self,on):
        if on and not messagebox.askyesno('启用自定义声音',
                '请确认录音内容正确且有使用授权。启用后配对设备可收到这组导航录音，副驾录音仅在本机播放。现在启用吗？',
                default='no',parent=self.w):return
        try:custom_voice.set_enabled(on)
        except (OSError,ValueError):
            self.wav_note.set('无法切换，请检查录音和本机目录写入权限。')
            return
        self.load_recordings()
        if on and not self.training and getattr(self.voice,'retry_recordings',False):
            self.voice.apply(self.voice.cfg)
        self.wav_note.set('已启用，缺句仍用原声音。' if on else '已恢复默认，保留录音供下次启用。')

    def pack_hint(self):
        if self.pack_ready:
            if pm.navigation_available():
                return '离线识别和双人导航已就绪。可在「全程导航」中试听。'
            return '已安装离线识别。导入新版语音包即可补齐双人导航，无需卸载旧包。'
        return '导入双人导航和离线识别，兼容旧版识别包。自定义 WAV 请到「播报录音」。'

    def install_pack(self):
        if _pack_install.locked():return
        path=filedialog.askopenfilename(parent=self.w,title='选择星桥语音包 ZIP（无需解压）',
                                         filetypes=[('星桥语音包','*.zip')])
        if not path or not _pack_install.acquire(blocking=False):return
        self.finish_import()
        results=self.import_results
        def work():
            try:
                added=pm.install_voice_pack(path)
            except ValueError as exc:
                results.put((None,str(exc) or '语音包校验未通过。'))
            except Exception:
                results.put((None,'无法导入，请检查语音包文件和当前用户目录的写入权限。'))
            else:
                results.put((added,''))
            finally:
                _pack_install.release()
        threading.Thread(target=work,name='voice-pack-import',daemon=False).start()

    def finish_import(self):
        # The settings window may be closed and reopened during an import.
        busy=_pack_install.locked()
        if self.pack_busy==busy and (busy or self.import_results.empty()):return
        self.pack_busy=busy
        if busy:
            self.pack_message.set('正在校验语音包，已有的模型和自定义录音将保留…')
            self.pack_note.configure(fg=ui.BLUE)
            self.import_btn.state(['disabled'])
            return
        self.import_btn.state(['!disabled'])
        try:added,error=self.import_results.get_nowait()
        except queue.Empty:added,error=None,''
        self.pack_ready=pm.available()
        self.auth_note.set(self.auth_hint())
        if not self.training:self.train_button.state(['!disabled' if self.pack_ready else 'disabled'])
        self.refresh_voices()
        note=self.pack_hint()
        if added==(True,True):
            note='离线识别和双人导航已导入。可在「全程导航」中试听。'
        elif added==(False,True):
            note='双人导航已补齐，原识别模型和声纹已保留。可在「全程导航」中试听。'
        elif added==(False,False):
            note='无需重复安装。'+note
        self.pack_message.set(error or note)
        self.pack_note.configure(fg=ui.AMBER if error else ui.BLUE)

    def refresh_voices(self):
        d=self.devices
        voices=pilot_sound.voices()+((d or {}).get('voices') or [])
        self.voices['values']=['系统中文语音']+voices
        if d is None:return
        self.device.set('Windows 中文识别'+('就绪' if d.get('asr') else '不可用')+'    ·    中文声音 '+str(len(voices))+' 个    ·    本机离线')
        if not d.get('voices'):
            self.device.set('未检测到 Windows 中文朗读。可试听自定义录音，启用后只播放已录的提醒。缺句静音，语音指令暂停。')

    def detect(self):
        try:self.detection=probe({'probe':True})[0]
        except Exception:self.detection={}
    def refresh(self):
        self.finish_import()
        if self.wav_busy!=_wav_install.locked() or not self.wav_results.empty():
            try:self.wav_note.set(self.wav_results.get_nowait())
            except queue.Empty:pass
            self.wav_find.set('')
            self.load_recordings()
        if self.detection is not None:
            self.devices,self.detection=self.detection,None
            self.refresh_voices()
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
        self.table.tag_configure('alternate',background='#0b1e29')
        self.table.tag_configure('caution',foreground=ui.AMBER)
        odd=False
        for it,items in groups.items():
            word=next((item for item in items if item in self.aliases),items[0])
            self.forms[word]=items
            label=NAMES.get(it.key,it.key)
            if it.key in DANGER:label=('确认 · ' if it.kind=='confirm' else '应急 · ')+label
            alias=self.aliases.get(word,'')
            if q.casefold() in (''.join(items)+label+alias).casefold():
                tags=('alternate',) if odd else ()
                if it.key in DANGER:tags+=('caution',)
                self.table.insert('','end',iid=word,values=(items[0],label,alias),tags=tags)
                odd=not odd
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
            self.voice.preview_line(custom_voice.TEST,cfg)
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
                raise ValueError('请先导入语音包 ZIP，或在识别引擎选择 Windows 中文识别。关闭语音指令后，可单独启用自动提醒。')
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
