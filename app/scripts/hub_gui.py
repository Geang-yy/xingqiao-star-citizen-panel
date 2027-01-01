"""星际公民多屏中文控制中心（Tkinter 中文窗口）。"""
import argparse
import sys
import time
from pathlib import Path

PROJ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(PROJ / 'StreamDock-Device-SDK-main' / 'Python-SDK' / 'src'))
sys.path.insert(0, str(PROJ / 'gen'))

import tkinter as tk
from tkinter import ttk, messagebox

from hub_core import ControlCenter
from hub_preview import ScreenPreview
from single_instance import acquire, release
from launcher import existing_bridge_pids
from connection_dialog import CodeDialog
from connection_code import PORTABLE
import hub_startup
import hub_tray
import game_window
import hub_public
import hub_style as ui

STATUS_CN = {
    'CONNECTED': '已连接', 'CONNECTING': '连接中', 'NO_GAME': '未连接',
    'NEED_PASS': '请填写连接代码', 'BAD_PASS': '请更换连接代码', 'COOLDOWN': '限流中',
    'ERROR': '出错',
}
MODE_CN = {'scenes': '多场景', 'common': '单页常用'}
MODE_BACK = {v: k for k, v in MODE_CN.items()}


class HubApp:
    def __init__(self, root, center, background=False):
        self.root = root
        self.center = center
        self.cards = {}
        self._sig = None
        self._closed = False
        self.tray = None
        self._retry_at = 0
        self._tray_misses = 0
        root.title('星桥 · 控制中心    |    适用于《星际公民》 · 非官方工具')
        ui.install(root)
        self.previews = {}
        self.mfd_host = None
        self.mobile_dialog = None
        from flight_driver import SetupGate
        self.flight_tools = SetupGate()
        self.driver_dialog = None
        self._mobile_count = None
        from bridge_voice import Voice
        self.pilot_voice = Voice(self.center.telemetry)
        import quantum_hud
        self.hud_display = quantum_hud.Overlay(root)
        self.hud_enabled = tk.BooleanVar(root, False)
        self.hud_label = tk.StringVar(root, '航向与飞越提醒，需原生随动')
        self.hud_host = None
        self.nav_state = 'idle'
        self.nav_choice = ''
        self.nav_requested = -100.
        self.nav_native = False
        self.nav_windows = []
        self.autorun = tk.BooleanVar(root, False)
        self.status_var = tk.StringVar(root, '正在连接游戏')
        self.age_var = tk.StringVar(root, '')
        self.unsup_var = tk.StringVar(root, '')
        self.device_var = tk.StringVar(root, '正在检查设备')
        self.voice_var = tk.StringVar(root, '已关闭')
        self.nav_text = tk.StringVar(root)
        self.nav_hint = tk.StringVar(root, '授权后识别游戏坐标与朝向')
        self._device_open = False
        self._status = None
        self._art_job = None
        self._layout = None
        self._build_home()
        self.sync_startup()
        self.hud_job = root.after(120,self.hud_tick)
        try:
            self.tray = hub_tray.Tray()
        except Exception:
            self.tray = None
        self.tray_hint()
        root.protocol('WM_DELETE_WINDOW', self.hide)
        if background and self.tray and self.tray.visible:
            root.withdraw()
        self.poll()

    def _build_home(self):
        root = self.root
        p = lambda n: ui.px(root,n)
        self.scroll = area = ui.Scroll(root)
        area.outer.pack(fill='both',expand=True)
        self.content = content = tk.Frame(area.body,bg=ui.BG)
        content.pack(fill='x',padx=p(24))
        top = tk.Frame(content,bg=ui.BG)
        top.pack(fill='x',pady=(p(14),p(16)))
        ui.label(top,image=ui.icon(root,'mark',36)).pack(side='left',padx=(0,p(10)))
        ui.label(top,'星桥',size=23,bold=True).pack(side='left')
        tk.Frame(top,bg=ui.EDGE,width=1,height=p(20)).pack(side='left',padx=p(14))
        ui.label(top,'控制中心',size=17,color=ui.DIM,bold=True).pack(side='left')
        ui.btn(top,'彻底退出',self.on_close,'Plain','power').pack(side='right')
        self.hide_button = ui.btn(top,'隐藏到托盘',self.hide,'Plain','hide')
        self.hide_button.pack(side='right',padx=(0,p(4)))
        tk.Frame(top,bg=ui.EDGE,width=1,height=p(20)).pack(side='right',padx=p(14))
        self.switch = ui.switch(top,self.autorun,self.toggle_startup,'开机自启')
        self.switch.pack(side='right')
        self.hint = ui.label(content,color=ui.AMBER,size=13)

        # Desktop and phone share one telemetry host. Pairing does not open a browser.
        self.hero = hero = tk.Canvas(content,height=p(214),width=1,bg=ui.PANEL,
                                     highlightthickness=0,bd=0)
        hero.pack(fill='x')
        self._hero_image = hero.create_image(0,0,anchor='nw')
        self._light = hero.create_oval(p(30),p(31),p(38),p(39),fill=ui.BLUE,outline='')
        hero.create_text(p(48),p(35),anchor='w',font=ui.font(hero,13,True),
                         fill=ui.DIM,text='游戏遥测')
        hero.create_line(p(116),p(28),p(116),p(42),fill='#466574',width=max(1,p(1)))
        self._title = hero.create_text(p(28),p(79),anchor='w',font=ui.font(hero,31,True),
                                       fill=ui.TEXT,text=self.status_var.get())
        self._age = hero.create_text(p(30),p(117),anchor='w',font=ui.font(hero,14),
                                    fill=ui.DIM,text='')
        self.status_var.trace_add('write',lambda *_:hero.itemconfigure(self._title,text=self.status_var.get()))
        self.age_var.trace_add('write',lambda *_:hero.itemconfigure(self._age,text=self.age_var.get()))
        self.mfd_button = ui.btn(hero,'打开舰载仪表 MFD',self.open_mfd,'Primary','mfd')
        self.mobile_button = ui.btn(hero,'手机 / 平板',self.open_mobile,'Secondary','mobile')
        self.throttle_button = ui.btn(hero,'飞行操控',self.open_driver,'Secondary','throttle')
        self._mobile_state = hero.create_text(p(134),p(35),anchor='w',font=ui.font(hero,13),
                                              fill=ui.MUTED,text='副屏共享未开启')
        self._action_rule=hero.create_line(0,0,0,0,fill='#406271',width=max(1,p(1)))
        self.connect_button = ui.btn(hero,'连接代码',lambda:CodeDialog(root,self.center.telemetry),
                                     'Normal','key')
        self.check_button = ui.btn(hero,'验证遥测',
                                   lambda:CodeDialog(root,self.center.telemetry,verify=True),
                                   'Secondary','check')
        self._actions = [(b,hero.create_window(p(30),p(169),anchor='w',window=b))
                         for b in (self.mfd_button,self.mobile_button,self.throttle_button,
                                   self.connect_button,self.check_button)]
        self._hero_compact=None
        hero.addtag_all('hero_info')
        hero.dtag(self._hero_image,'hero_info')
        self._hero_shift=0
        hero.bind('<Configure>',self._panorama)
        area.canvas.bind('<Configure>',self._viewport,add='+')

        from squad_ui import Section
        self.squad = Section(self,content)

        body = tk.Frame(content,bg=ui.BG)
        body.pack(fill='x',pady=(p(12),0))
        self._home = body
        self._nav = ui.card(body,16)
        self._services = ui.card(body,16)
        def feature(group,glyph,title,var):
            row = tk.Frame(group.panel,bg=ui.PANEL)
            row.pack(fill='both',expand=True,pady=p(5))
            row.columnconfigure(1,weight=1)
            ui.label(row,image=ui.icon(root,glyph,25)).grid(row=0,column=0,rowspan=2,
                    sticky='nw',padx=(0,p(12)),pady=(p(2),0))
            ui.label(row,title,size=17,bold=True).grid(row=0,column=1,sticky='sw')
            ui.flow(row,var=var,color=ui.DIM,size=13).grid(row=1,column=1,sticky='new',
                                                      pady=(p(6),0),padx=(0,p(10)))
            row.rowconfigure(0,weight=1)
            row.rowconfigure(1,weight=1)
            return row
        def action(row,widget):
            widget.grid(row=0,column=2,rowspan=2,sticky='e')
            return widget
        def divider(group):
            ui.rule(group.panel).pack(fill='x',pady=p(11))
        row = feature(self._nav,'locate','游戏随动',self.nav_hint)
        self.nav_button = action(row,ui.btn(row,'选择游戏窗口',self.follow,'Secondary'))
        divider(self._nav)
        row = feature(self._nav,'hud','导航 HUD',self.hud_label)
        self.hud_switch = action(row,ui.switch(row,self.hud_enabled,self.hud_toggle,glass=True))
        row = feature(self._services,'voice','语音副驾驶',self.voice_var)
        self.voice_button = action(row,ui.btn(row,'语音设置',self.open_voice))
        divider(self._services)
        row = feature(self._services,'device','妙联宝设备',self.device_var)
        self.device_button = action(row,ui.btn(row,'设备管理',self._toggle_devices))
        body.bind('<Configure>',self._columns)
        self.consent = ui.card(content,20)
        prompt = self.consent.panel
        self.privacy_title = ui.label(prompt,'游戏窗口读取授权',size=17,bold=True,color=ui.AMBER)
        self.privacy_title.pack(fill='x')
        self.nav_description = ui.flow(prompt,var=self.nav_text,color=ui.TEXT)
        self.nav_description.pack(fill='x',pady=(p(8),p(14)))
        self.nav_actions = tk.Frame(prompt,bg=ui.PANEL)
        self.nav_actions.pack(side='bottom',fill='x')
        self.nav_controls = tk.Frame(self.nav_actions,bg=ui.PANEL)
        self.nav_combo = ttk.Combobox(self.nav_controls,width=8,state='readonly',font=ui.font(root))
        self.nav_combo.pack(side='left',expand=True,fill='x')
        self.nav_refresh = ui.btn(self.nav_controls,'刷新',self.refresh_game)
        self.nav_refresh.pack(side='left',padx=p(8))
        self.nav_cancel = ui.btn(self.nav_actions,'取消',self.follow)
        self.nav_yes = ui.btn(self.nav_actions,'同意并开始随动',self.follow_agree,'Primary')
        self.nav_yes.pack(side='right')
        self.nav_cancel.pack(side='right',padx=(0,p(8)))
        root.bind('<Escape>',self._dismiss_prompt,add='+')
        self._nav_request = ui.label(prompt,var=self.nav_hint,color=ui.AMBER,size=13)
        self._nav_request.pack(side='bottom',anchor='w')
        self.device_area = tk.Frame(content,bg=ui.BG)
        devtop = tk.Frame(self.device_area,bg=ui.BG)
        devtop.pack(fill='x',pady=(0,p(6)))
        ui.label(devtop,'设备管理',size=18,bold=True).pack(side='left')
        ui.btn(devtop,'刷新设备',self._refresh).pack(side='right')
        ui.flow(self.device_area,'设置自动保存。启用跟随场景后，仅所选设备会随游戏状态切换页面。',
                color=ui.DIM,size=13).pack(fill='x')
        self.inner = ttk.Frame(self.device_area)
        self.inner.pack(fill='x',pady=(p(5),p(8)))
        self.note = ui.flow(content,var=self.unsup_var,color=ui.AMBER,size=13)
        self.note.pack(fill='x',pady=(p(7),0))
        self.public = hub_public.Footer(root,content,on_exit=self.on_close)
        ui.place(root,None,1040,705,minimum=(680,380))

    def _viewport(self,event):
        p=lambda n:ui.px(self.root,n)
        # The launcher is often maximized on ultrawide displays. Keep its paired
        # controls together, without sacrificing the scrolling area on laptops.
        gutter=max(p(24),(event.width-p(1300))//2)
        self.content.pack_configure(padx=gutter)
        height=min(p(290),max(p(204),event.height-p(505)))
        self.hero.configure(height=height)
        shift=(height-p(214))//2
        self.hero.move('hero_info',0,shift-self._hero_shift)
        self._hero_shift=shift

    def _arrange_actions(self,width):
        p=lambda n:ui.px(self.root,n)
        compact=width < p(804)
        self._hero_compact=compact
        self.mfd_button.configure(text='  舰载仪表' if compact else '  打开舰载仪表 MFD')
        self.throttle_button.configure(text='  飞行' if compact else '  飞行操控')
        self.check_button.configure(text='  验证' if compact else '  验证遥测')
        gap=p(8 if compact else 12)
        x=p(22 if compact else 30)
        spaces=len(self._actions)-1
        used=sum(b.winfo_reqwidth() for b,_ in self._actions)+spaces*gap
        if x+used>width-p(8):
            gap=max(p(3),gap-(x+used-width+p(8)+spaces-1)//spaces)
            x=max(p(6),min(x,(width-sum(b.winfo_reqwidth() for b,_ in self._actions)-spaces*gap)//2))
        for n,(button,item) in enumerate(self._actions):
            if n==3:
                right=width-p(22 if compact else 30)-sum(b.winfo_reqwidth() for b,_ in self._actions[3:])-gap
                split=max(x,right)
                line_x=split-p(16)
                self.hero.itemconfigure(self._action_rule,state='normal' if split-x>p(26) else 'hidden')
                self.hero.coords(self._action_rule,line_x,p(155)+self._hero_shift,line_x,p(183)+self._hero_shift)
                x=split
            self.hero.coords(item,x,p(169)+self._hero_shift)
            x+=button.winfo_reqwidth()+gap

    def _panorama(self,event):
        self._arrange_actions(event.width)
        # Coalesce resize storms. No animation or polling for the background.
        if self._art_job:
            self.root.after_cancel(self._art_job)
        self._art_job=self.root.after(65,self._draw_art)

    def _draw_art(self):
        self._art_job=None
        w,h=self.hero.winfo_width(),self.hero.winfo_height()
        if min(w,h)<20:return
        self.hero.photo=ui.ImageTk.PhotoImage(ui.panorama(w,h),master=self.root)
        self.hero.itemconfigure(self._hero_image,image=self.hero.photo)

    def _columns(self,event):
        wide=event.width>=ui.px(self.root,868)
        if wide==self._layout:return
        self._layout=wide
        self._home.columnconfigure(0,weight=6,uniform='main')
        self._home.columnconfigure(1,weight=5 if wide else 0,uniform='main' if wide else '')
        self._nav.grid(row=0,column=0,sticky='nsew',padx=(0,ui.px(self.root,8) if wide else 0))
        self._services.grid(row=0 if wide else 1,column=1 if wide else 0,sticky='nsew',
                            padx=(ui.px(self.root,8) if wide else 0,0),
                            pady=(0 if wide else ui.px(self.root,16),0))

    def _toggle_devices(self):
        self._device_open=not self._device_open
        self.device_button.configure(text='收起设备' if self._device_open else '设备管理')
        if self._device_open:
            self._refresh()
            self.device_area.pack(fill='x',before=self.note,pady=(ui.px(self.root,20),0))
            self.root.after_idle(lambda:self.scroll.see(self.device_area))
        else:self.device_area.pack_forget()

    def sync_startup(self):
        try:
            self.autorun.set(hub_startup.enabled())
            self.switch.state(['!disabled'])
        except OSError:
            self.switch.state(['disabled'])

    def toggle_startup(self):
        try:
            hub_startup.change(self.autorun.get(), lambda: messagebox.askyesno(
                '开机自启', '已有另一个位置的星桥启动项。改用当前版本吗？', parent=self.root, default='no'))
        except OSError:
            messagebox.showerror('开机自启', '无法保存启动项，请检查当前用户权限及安装路径。', parent=self.root)
        finally:
            self.sync_startup()

    def tray_hint(self):
        ok = bool(self.tray and self.tray.visible)
        self.hide_button.configure(state='normal' if ok else 'disabled')
        if ok:
            self.hint.pack_forget()
        else:
            self.hint.configure(text='托盘不可用，关闭窗口将最小化。')
            self.hint.pack(before=self.hero,anchor='w',pady=(0,8))

    def hide(self):
        if self._closed:
            return
        if self.root.grab_current():
            self.root.grab_current().lift()
            return
        for p in self.previews.values():
            if p.window.winfo_exists():
                p.window.destroy()
        self.previews.clear()
        if self.tray and self.tray.visible:
            self.root.withdraw()
        else:
            self.root.iconify()

    def show(self):
        self.sync_startup()
        self.root.deiconify()
        self.root.lift()
        w = self.root.grab_current() or self.root
        w.lift()
        w.focus_force()

    def open_voice(self):
        from voice_dialog import VoiceDialog
        w=self.pilot_voice.window
        if w is None or not w.winfo_exists():
            w=VoiceDialog(self.root,self.pilot_voice).w
            self.pilot_voice.window=w
        w.deiconify()
        w.lift()

    def show_existing_mfd(self):
        if not self.mfd_host or time.monotonic()-self.mfd_host.nav_seen>4:return False
        import ctypes
        from ctypes import wintypes
        user=ctypes.WinDLL('user32')
        user.FindWindowW.restype=wintypes.HWND
        user.FindWindowW.argtypes=[wintypes.LPCWSTR,wintypes.LPCWSTR]
        hwnd=user.FindWindowW('Chrome_WidgetWin_1','星桥 · 舰载多功能显示器')
        if not hwnd:return False
        window=wintypes.HWND(hwnd)
        if user.IsIconic(window):user.ShowWindow(window,9)
        user.SetForegroundWindow(window)
        return True

    def refresh_game(self):
        try:
            choices=game_window.windows()
        except OSError:
            choices={}
        self.nav_windows=list(choices)
        self.nav_combo.configure(values=[*choices.values(),'备用 · 在仪表使用浏览器选窗'])
        if len(choices)==1:
            self.nav_combo.current(0)
        else:
            self.nav_combo.set('选择 Star Citizen 窗口' if choices else '游戏未找到，请刷新或选备用')
        self.nav_hint.set('请选择游戏窗口' if not choices else '请核对所选游戏窗口')

    def follow_state(self,state,note=''):
        closing=self.nav_state in ('privacy','confirm') and state not in ('privacy','confirm')
        self.nav_state=state
        self.nav_controls.pack_forget()
        self.consent.pack_forget()
        prompt=state in ('privacy','confirm')
        self.nav_button.configure(text={'idle':'选择游戏窗口','privacy':'取消选择','pick':'取消选择',
                                        'confirm':'取消共享','on':'停止随动'}[state],
                                  style='Glass.Danger.TButton' if state in ('on','confirm') else 'Glass.Secondary.TButton')
        self._primary_action()
        if prompt:
            if state=='privacy':
                self.refresh_game()
                self.privacy_title.configure(text='授权读取游戏画面')
                self.nav_controls.pack(side='left',fill='x',expand=True)
                self.nav_text.set('星桥将持续读取所选游戏窗口的屏幕内容，切换应用后仍会读取。\n'
                                  '请开启 r_displayinfo 3。只分析窗口右上角最多 680 × 400 像素。\n'
                                  '画面仅在本机处理，不保存、不上传、不录音。局域网共享开启后，配对设备可查看位置。\n'
                                  '入队并开启「共享位置」后，星桥服务器会把位置转发给队友。\n'
                                  '点「停止随动」或关闭仪表即可结束。')
            else:
                self.privacy_title.configure(text='请再次确认所选窗口')
                self.nav_text.set('浏览器未提供可核实的标题，请确认选中的是 Star Citizen 游戏本体。'
                                  '确认前不分析画面，60 秒未确认会自动停止共享。')
                self.nav_hint.set('等待确认所选游戏窗口')
            self.nav_yes.configure(text='同意并开始随动' if state=='privacy' else '确认是游戏，开始识别')
            self.consent.pack(after=self._home,fill='x',pady=(ui.px(self.root,16),0))
            self.root.after_idle(self._show_consent)
        else:
            self.nav_hint.set(note or {'idle':'授权后识别游戏坐标与朝向',
                                       'pick':'请点仪表顶部「选游戏窗口」，仅选择 Star Citizen',
                                       'on':'随动已连接 · 关闭仪表会断开'}[state])
            if closing:
                self.nav_button.focus_set()

    def _dismiss_prompt(self,event):
        if self.nav_state in ('privacy','confirm'):
            self.follow()
            return 'break'

    def _show_consent(self):
        if self.nav_state in ('privacy','confirm'):
            self.scroll.see(self.consent)
            (self.nav_combo if self.nav_state=='privacy' else self.nav_cancel).focus_set()

    def _primary_action(self):
        prompt=self.nav_state in ('privacy','confirm')
        connect=getattr(self,'_need_code',False)
        for button,glyph,chosen in ((self.mfd_button,'mfd',not connect),(self.connect_button,'key',connect)):
            primary=chosen and not prompt
            button.configure(style='Glass.'+('Primary' if primary else 'Normal')+'.TButton',
                             image=ui.icon(self.root,glyph,18,ui.BG if primary else ui.DIM))
        if self._hero_compact is not None:self._arrange_actions(self.hero.winfo_width())

    def follow(self):
        if self.nav_state=='idle':
            self.follow_state('privacy')
            return
        host=self.mfd_host
        if self.nav_state!='privacy' and host:
            host.game_capture.stop()
            self.nav_native=False
            with host.nav_lock:host.nav_command=(time.monotonic()+5,'stop')
        self.nav_requested=-100.
        self.nav_choice=''
        self.follow_state('idle')

    def hud_toggle(self):
        self.hud_host=self.mfd_host
        if self.hud_host:self.hud_host.game_capture.enable_hud(self.hud_enabled.get())
        if not self.hud_enabled.get():
            self.hud_display.hide()
            self.hud_label.set('航向与飞越提醒，需原生随动')

    def hud_tick(self):
        if self._closed:return
        delay=240
        if self.hud_enabled.get():
            from quantum_hud import viewport
            if self.hud_host is not self.mfd_host:self.hud_toggle()
            sel,p=self.hud_host.game_capture.hud_packet() if self.hud_host else (None,None)
            rect=viewport(sel)
            if not p or not rect:self.hud_display.hide()
            if not sel:note='请先选择游戏窗口并开启原生随动'
            elif not p:note='等待航线和有效坐标 · 请开启 r_displayinfo 3'
            elif not rect:note='已就绪 · 切回游戏显示 HUD'
            else:
                try:self.hud_display.paint(rect,p)
                except OSError:
                    self.hud_display.close()
                    self.hud_enabled.set(False)
                    self.hud_toggle()
                    self.hud_label.set('HUD 暂不可用 · 请重新开启')
                    self.hud_job=self.root.after(240,self.hud_tick)
                    return
                if len(p)==7 and p[0]=='surface-flight':
                    note='飞越 HUD · '+{'track':'跟踪中','near':'接近标记点','arrive':'已到达','passed':'已飞越'}[p[1]]
                elif len(p)==2 and p[0]=='surface-mark':
                    from quantum_hud import MARK_LABELS
                    note='地表提醒 · '+MARK_LABELS[p[1]]
                else:note='导航目标 · '+p[0]+'   按镜头指向'
            if self.hud_label.get()!=note:self.hud_label.set(note)
            delay=25 if p and rect else 55 if sel else 200
        self.hud_job=self.root.after(delay,self.hud_tick)

    def follow_agree(self):
        now=time.monotonic()
        host=self.mfd_host
        if self.nav_state=='confirm':
            if not host:return
            with host.nav_lock:
                if not self.nav_choice or host.nav_choice!=self.nav_choice or now-host.nav_status[0]>=60:return
                host.nav_command=(now+4,'confirm:'+self.nav_choice)
            self.follow_state('pick','已确认，正在连接游戏窗口…')
            return
        if self.nav_state!='privacy':return
        index=self.nav_combo.current()
        if index<0:
            self.nav_hint.set('请先选择窗口')
            return
        selected=self.nav_windows[index] if index<len(self.nav_windows) else None
        if host is None or now-host.nav_seen>4:
            self.open_mfd()
            host=self.mfd_host
        if not host:return
        self.nav_choice=''
        self.nav_requested=time.monotonic()
        self.nav_native=selected is not None
        if self.nav_native:
            try:token=host.game_capture.start(selected)
            except (ValueError,OSError):
                self.nav_native=False
                self.refresh_game()
                self.nav_hint.set('请刷新或选备用')
                return
            with host.nav_lock:host.nav_command=(self.nav_requested+6,'native:'+token)
            self.follow_state('pick','正在连接 Star Citizen · 等待游戏画面')
            return
        with host.nav_lock:host.nav_command=(self.nav_requested+28,'bind')
        self.follow_state('pick')
        self.show_existing_mfd()

    def follow_poll(self,host,now):
        with host.nav_lock:
            stamp,status=host.nav_status
            active=host.nav_active and now-host.nav_seen<4
            choice=host.nav_choice
            expiry,command=host.nav_command
        if now<=expiry and command=='stop':return
        if self.nav_state=='privacy':return
        if self.nav_native:
            cap=host.game_capture
            if cap.fault or not cap.proc or (stamp>=self.nav_requested and status in ('stopped','ended','frame_error')):
                note=cap.fault or '随动已结束'
                self.follow()
                self.nav_hint.set(note)
            elif now-self.nav_requested>9 and not cap.frame_at:
                self.follow()
                self.nav_hint.set('没有收到画面，请还原游戏窗口，或选择备用浏览器选窗')
            elif cap.frame_at and active:
                if self.nav_state!='on':self.follow_state('on')
                self.nav_hint.set('画面暂停 · 请还原游戏窗口' if now-cap.frame_at>2 else
                                  '● Star Citizen · 正在识别坐标' if status in ('coords','coords_view') else
                                  '● Star Citizen · 已接通，请开启 r_displayinfo 3')
            return
        if stamp>=self.nav_requested and self.nav_requested>0:
            if status=='confirm' and choice and now-stamp<60:
                if choice!=self.nav_choice:
                    self.nav_choice=choice
                    self.follow_state('confirm')
                    self.show()
                return
            if status in ('choosing','starting') and now-stamp<90:
                if self.nav_state!='pick':self.follow_state('pick','正在选择游戏窗口…')
                return
            if status in ('playing','coords','coords_view','following','calibrate','stalled','low_detail','drift') and (active or now-stamp<3):
                if self.nav_state!='on':self.follow_state('on')
                return
            self.nav_requested=-100.
            self.follow_state('idle',{'stopped':'随动已停止','expired':'确认超时，已结束共享','wrong_title':'窗口不符，请选择 Star Citizen 游戏本体','not_window':'只能选择单个游戏窗口','ended':'共享已结束','denied':'共享未获准或已取消'}.get(status,'随动已断开，请重新选择游戏窗口'))
        elif self.nav_state=='pick' and now-self.nav_requested>30:
            self.nav_requested=-100.
            with host.nav_lock:host.nav_command=(now+4,'stop')
            self.follow_state('idle','选择超时，请重新启动随动')

    def _display(self):
        if self.mfd_host is None:
            import mfd
            host=mfd.Display(self.center.telemetry)
            host.flight_tools=self.flight_tools
            host.voice=self.pilot_voice
            host.squad=self.squad.client
            self.mfd_host=host
        return self.mfd_host

    def open_driver(self):
        if self.driver_dialog and self.driver_dialog.w.winfo_exists():
            self.driver_dialog.w.lift()
            return
        if self.root.grab_current():
            return
        from flight_setup import FlightSetup
        self.driver_dialog=FlightSetup(self)

    def open_mobile(self):
        if self.mobile_dialog is not None and self.mobile_dialog.w.winfo_exists():
            self.mobile_dialog.w.lift()
            return
        from mobile_dialog import MobileDialog
        try:
            share=self._display().share
        except Exception:
            messagebox.showerror('手机 / 平板','无法启动仪表服务，请检查星桥文件是否完整。',parent=self.root)
            return
        self.mobile_dialog=MobileDialog(self.root,share)

    def open_mfd(self,flight=False):
        try:
            host=self._display()
            if flight:
                with host.lock:
                    host.flight_until=time.monotonic()+12
            if not self.show_existing_mfd():host.open()
        except Exception as exc:
            if flight and self.mfd_host:
                self.mfd_host.flight_until=0.
            self.show()
            messagebox.showerror('舰载仪表','无法打开仪表，请检查星桥文件和浏览器。'+type(exc).__name__,parent=self.root)

    def service_tray(self):
        tray = self.tray
        if not tray:
            return
        request, tray.pending = tray.pending, None
        if request == hub_tray.QUIT:
            self.on_close()
            return
        if request == hub_tray.MFD:
            self.open_mfd()
        if request == hub_tray.SHOW:
            self.show()
        if not tray.visible and time.monotonic() >= self._retry_at:
            self._retry_at = time.monotonic() + 3
            if tray.install():
                self._tray_misses = 0
            else:
                self._tray_misses += 1
                if self._tray_misses >= 2 and self.root.state() == 'withdrawn':
                    self.show()
            self.tray_hint()

    def preview(self,uid):
        p=self.previews.get(uid)
        if p and p.window.winfo_exists():
            p.window.lift()
            return
        self.previews[uid]=ScreenPreview(self,uid)

    def _refresh(self):
        try:
            self.center.refresh_now()
        except Exception as e:
            self.unsup_var.set(f'刷新失败：{e}')

    def poll(self):
        if self._closed:
            return
        try:
            self.service_tray()
            if self._closed:
                return
            if self.flight_tools.requested.is_set() and not self.root.grab_current():
                self.flight_tools.requested.clear()
                self.show()
                self.open_driver()
            host=self.mfd_host
            if host:
                now=time.monotonic()
                self.follow_poll(host,now)
                # Also reflect pairing, closure and idle expiry initiated by the desktop MFD.
                count=len(host.share.clients) if host.share.listener else None
                if count!=self._mobile_count:
                    self._mobile_count=count
                    self.hero.itemconfigure(self._mobile_state,fill=ui.MUTED if count is None else ui.MINT,text=(
                        '副屏共享未开启' if count is None else f'副屏共享中    {count} / 6 台'))
            snap = self.center.snapshot()
            self._update(snap)
        except Exception as e:
            self.status_var.set(f'状态读取失败：{e}')
        self._polljob=self.root.after(300, self.poll)

    def _update(self, snap):
        t = snap['telemetry']
        status = t['status']
        shown = STATUS_CN.get(status, status)
        age = ''
        if status == 'CONNECTED' and t['last_frame']:
            age_s = max(0.0,time.monotonic()-t['last_frame'])
            age = f'遥测更新于 {age_s:.1f} 秒前'
            if not t['fresh']:
                shown = '数据过期'
        online = sum(1 for d in snap['devices'] if d.get('online'))
        total = len(snap['devices'])
        if self.tray:
            self.tray.update(f'星桥 · 游戏{shown} · 面板 {online}/{total}\n语音 · {self.pilot_voice.status}  ·  双击打开，右键退出')
        fresh=status=='CONNECTED' and shown!='数据过期'
        need_code=status in ('NEED_PASS','BAD_PASS')
        if need_code!=getattr(self,'_need_code',None):
            self._need_code=need_code
            self._primary_action()
        headline={'CONNECTED':'游戏已连接' if fresh else '遥测数据过期','CONNECTING':'正在连接游戏',
                  'NO_GAME':'等待游戏连接','NEED_PASS':'请填写连接代码','BAD_PASS':'连接代码无效',
                  'COOLDOWN':'连接暂缓','ERROR':'连接异常'}.get(status,shown)
        detail={'NO_GAME':'启动游戏后自动连接。可先打开仪表，使用演示模式。','NEED_PASS':'从游戏设置复制遥测代码，点击下方「连接代码」。',
                'BAD_PASS':'在游戏设置中重新复制代码，再保存并连接。','COOLDOWN':'请求过于频繁，稍后会自动重试。',
                'ERROR':'点「验证遥测」检查本机端口和连接代码。'}.get(status,'正在获取游戏遥测数据…')
        if self.status_var.get()!=headline:
            self.status_var.set(headline)
        if self.age_var.get()!=(age or detail):
            self.age_var.set(age or detail)
        tone=ui.MINT if fresh else ui.RED if status in ('ERROR','BAD_PASS') else ui.AMBER
        if tone!=self._status:
            self.hero.itemconfigure(self._light,fill=tone)
            self._status=tone
        for var,value in ((self.device_var,f'{online} / {total} 台在线' if total else '未连接设备'),
                          (self.voice_var,self.pilot_voice.status),
                          (self.unsup_var,('已忽略不支持的设备  '+'、'.join(sorted(set(snap['unsupported'])))) if snap.get('unsupported') else '')):
            if var.get()!=value:var.set(value)
        sig = tuple((d['identity'], d['mode'],
                     tuple((p['name'], p['label']) for p in d['pages']))
                    for d in snap['devices'])
        if sig != self._sig:
            self._sig = sig
            self._rebuild(snap)
        else:
            for d in snap['devices']:
                card = self.cards.get(d['identity'])
                if card:
                    if card['page_var'].get()!=d['page_label']:
                        card['page_var'].set(d['page_label'])
                    card['follow_var'].set(int(d['follow'] and d['can_follow']))
                    card['page'].configure(text=f"当前：{d['page_label']}    {'在线' if d['online'] else '离线'}")

    def _rebuild(self, snap):
        for w in list(self.inner.winfo_children()):
            w.destroy()
        self.cards = {}
        if not snap['devices']:
            ui.flow(self.inner,'未发现支持的设备。插上妙联宝后点「刷新设备」，不支持的型号不会打开或发送按键。',
                    bg=ui.BG,color=ui.DIM).pack(fill='x',pady=12)
            return
        for d in snap['devices']:
            ident = d['identity']
            channel='端口' if ident.startswith('port:') else '设备'
            model=d['model'].replace('妙联宝 StreamDock ','')
            box = ttk.LabelFrame(self.inner, text=f"  {model}    /    {channel} {ident[-6:].upper()}  ")
            box.pack(fill='x', expand=True, padx=2, pady=6)
            top = ttk.Frame(box)
            top.pack(fill='x', padx=10, pady=(8, 2))
            ttk.Label(top, text='名称', background='#0b1622', foreground='#8fd8ff').pack(side='left')
            alias = tk.StringVar(value=d['alias'])
            ent = ttk.Entry(top, textvariable=alias, width=22)
            ent.pack(side='left', padx=(6, 16))
            page_lbl = ttk.Label(top, text='', background='#102235', foreground='#4ce8b4',
                                 font=('Microsoft YaHei UI', 10, 'bold'), padding=(8, 4))
            page_lbl.pack(side='left')
            ttk.Button(top,text='预览键面',style='Preview.TButton',command=lambda i=ident:self.preview(i)).pack(side='right')
            row = ttk.Frame(box)
            row.pack(fill='x', padx=10, pady=(2, 4))
            ttk.Label(row, text='布局', background='#0b1622', foreground='#8fd8ff').pack(side='left')
            mode = tk.StringVar(value=MODE_CN.get(d['mode'], '多场景'))
            mode_box = ttk.Combobox(row, textvariable=mode, values=['多场景', '单页常用'],
                                    state='readonly' if d['can_scene_mode'] else 'disabled', width=10)
            mode_box.pack(side='left', padx=(6, 16))
            ttk.Label(row, text='指定场景', background='#0b1622', foreground='#8fd8ff').pack(side='left')
            labels = [p['label'] for p in d['pages']]
            name_by_label = {p['label']: p['name'] for p in d['pages']}
            cur_label = next((p['label'] for p in d['pages'] if p['name'] == d['page']), d['page_label'])
            page_var = tk.StringVar(value=cur_label)
            page_box = ttk.Combobox(row, textvariable=page_var, values=labels,
                                    state='readonly' if (d['mode'] == 'scenes' and d['can_scene_mode']) else 'disabled',
                                    width=16)
            page_box.pack(side='left', padx=(6, 12))
            follow_var = tk.IntVar(value=int(d['follow'] and d['can_follow']))
            follow = ttk.Checkbutton(row, text='跟随场景', variable=follow_var,
                                     state='normal' if d['can_follow'] else 'disabled')
            follow.pack(side='left')
            tip = ttk.Label(box, text=('按 USB 端口记忆，请尽量使用同一插口。' if ident.startswith('port:') else '按设备记忆，换插口后仍保留设置。') if d['can_scene_mode'] else '此型号使用固定常用单页。',
                            background='#0b1622', foreground='#90a7bd', font=('Microsoft YaHei UI', 8))
            tip.pack(fill='x', padx=10, pady=(0, 8))
            page_lbl.configure(text=f"当前：{d['page_label']}    {'在线' if d['online'] else '离线'}")
            self.cards[ident] = {'page': page_lbl, 'alias_var': alias, 'mode_var': mode,
                                 'page_var': page_var, 'follow_var': follow_var,
                                 'name_by_label': name_by_label}
            def on_alias(_e=None, i=ident, v=alias):
                val = v.get().strip()
                if val and self.center._session(i) and self.center._session(i).alias!=val:
                    self.center.set_alias(i, val)
            ent.bind('<FocusOut>', on_alias)
            ent.bind('<Return>', on_alias)
            def on_mode(_e=None, i=ident, v=mode):
                self.center.set_mode(i, MODE_BACK.get(v.get(), 'scenes'))
            mode_box.bind('<<ComboboxSelected>>', on_mode)
            def on_page(_e=None, i=ident, v=page_var, m=name_by_label):
                name = m.get(v.get())
                if name:
                    self.center.set_page(i, name)
            page_box.bind('<<ComboboxSelected>>', on_page)
            def on_follow(_e=None, i=ident, v=follow_var):
                self.center.set_follow(i, bool(v.get()))
            follow.configure(command=on_follow)

    def on_close(self):
        if self._closed:
            return
        if self.flight_tools.confirming:
            return
        if self.flight_tools.busy:
            self.show()
            self.open_driver()
            if not messagebox.askokcancel('安装仍在进行', '退出星桥后 Windows 安装程序可能继续运行。请在安装完成后再打开星桥。仍要退出吗？',
                                          default='cancel', parent=self.driver_dialog.w):
                return
        self._closed = True
        if self._art_job:self.root.after_cancel(self._art_job)
        self.root.after_cancel(self.hud_job)
        self.squad.close()
        self.hud_display.close()
        self.pilot_voice.close()
        if self.tray:
            self.tray.close()
        if hasattr(self,"_polljob"):self.root.after_cancel(self._polljob)
        try:
            self.center.stop()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass


def main(argv=None):
    ap = argparse.ArgumentParser(description='星际公民多屏中文控制中心')
    ap.add_argument('--config', default=None)
    ap.add_argument('--background', action='store_true')
    ap.add_argument('--mfd',action='store_true')
    args = ap.parse_args(argv)
    if args.mfd and hub_tray.wake_existing(True):return 0
    if args.mfd:args.background=True
    if not args.background and hub_tray.wake_existing():
        return 0
    pids = existing_bridge_pids()
    if args.background and not args.mfd and pids:
        return 0
    if pids and PORTABLE:
        r=tk.Tk();r.withdraw()
        messagebox.showinfo('多屏控制中心','请先关闭旧的单设备面板，再启动多屏控制中心。',parent=r)
        r.destroy()
        return 0
    mutex = acquire()
    if mutex is None:
        if args.background or hub_tray.wake_existing():
            return 0
        msg = '星际公民面板/多屏控制中心已经在运行，不会重复启动。'
        print(msg, flush=True)
        try:
            r = tk.Tk(); r.withdraw()
            messagebox.showinfo('星际公民多屏中文控制中心', msg)
            r.destroy()
        except Exception:
            pass
        return 0
    center = app = None
    try:
        root = tk.Tk()
        root.withdraw()
        hub_public.fit_desktop(root)
        if not hub_public.confirm(root):
            root.destroy()
            return 0
        if not args.background:root.deiconify()
        center = ControlCenter(config_path=args.config)
        center.start()
        app = HubApp(root, center, background=args.background)
        if args.background and not (app.tray and app.tray.visible):
            root.deiconify()
        if args.mfd:root.after(100,app.open_mfd)
        import xq_patch
        root.after_idle(xq_patch.confirm_start)
        root.mainloop()
    except KeyboardInterrupt:
        pass
    finally:
        if app:app.pilot_voice.close()
        if app and app.mfd_host:app.mfd_host.close()
        if app and app.tray:
            app.tray.close()
        if center is not None:
            try:
                center.stop()
            except Exception:
                pass
        release(mutex)
    return 0


if __name__ == '__main__':
    sys.exit(main())
