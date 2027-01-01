"""Native flight controls guide and consent for the optional local joystick."""
import ctypes as C
from queue import SimpleQueue, Empty
import threading
import tkinter as tk
from tkinter import messagebox, ttk
import flight_driver as driver
import hub_public
import hub_style as ui


def inspect_devices(host, result):
    if not result.path:
        return None, ''
    # Never inspect driver inputs during a live flight lease.
    try:
        cockpit = None
        if host is not None:
            with host.lock:
                cockpit = host.cockpit
        if cockpit is not None:
            with cockpit.lock:
                axis = cockpit.axis
                config = dict(axis.config or {})
                if axis.owner:
                    return ((),config,axis.occupancy), '油门已被接管。要修改设置，请先释放油门。'
                choices, text = driver.device_axes(result)
                return (choices,config,''), text
        choices, text = driver.device_axes(result)
        return (choices,{},''), text
    except (AttributeError, OSError, RuntimeError, ValueError):
        return None, '驱动已找到，暂时读不到设备。请在 Windows 中检查 vJoy。'


class FlightSetup:
    def __init__(self, owner):
        self.owner = owner
        self.gate = owner.flight_tools
        self.w = w = hub_public.panel(owner.root, '飞行操控', 'throttle')
        self.queue = SimpleQueue()
        self.progress = None
        self.job = None
        self.pending = False
        self.result = None
        self.ok = False
        self.mode = 'refresh'
        self.p = p = lambda n: ui.px(w, n)
        w.protocol('WM_DELETE_WINDOW', self.close)
        w.bind('<Escape>', self.close)
        top = tk.Frame(w.body, bg=ui.BG)
        top.pack(fill='x', pady=(0, p(10)))
        ui.label(top, '飞行仪表与电源', size=22, bold=True).pack(side='left')
        ui.label(top, '免安装', size=14, color=ui.MINT, bold=True).pack(side='left', padx=p(12))
        self.fly = ui.btn(top, '打开飞行面板', self.open_panel, 'Primary', 'throttle')
        self.fly.pack(side='right')
        ui.flow(w.body, '在「飞行」页查看航速、高度，切换 SCM / NAV 或控制供电。需要用推杆控制油门时，再配置下方的轴。', size=14, color=ui.DIM).pack(
                    fill='x', pady=(0, p(15)))
        desk=tk.Frame(w.body,bg=ui.BG)
        desk.pack(fill='x')
        settings=tk.Frame(desk,bg=ui.BG)
        guide=ui.card(desk,15)
        def arrange(event):
            wide=event.width>=p(800)
            if getattr(self,'_wide',None)==wide:return
            self._wide=wide
            desk.columnconfigure(0,weight=3,minsize=p(466) if wide else 0)
            desk.columnconfigure(1,weight=2 if wide else 0,minsize=p(300) if wide else 0)
            settings.grid(row=0,column=0,sticky='new',padx=(0,p(12) if wide else 0))
            guide.grid(row=0 if wide else 1,column=1 if wide else 0,sticky='new',
                       pady=(0 if wide else p(12),0))
        desk.bind('<Configure>',arrange)
        card = ui.card(settings, 15)
        card.pack(fill='x')
        box = card.panel
        caption=tk.Frame(box,bg=ui.PANEL)
        caption.pack(fill='x')
        ui.label(caption,'可选油门轴',size=16,bold=True).pack(side='left')
        ui.label(caption,'vJoy   2.2.2.0    x64',size=13,color=ui.MUTED).pack(side='right')
        ui.rule(box).pack(fill='x',pady=p(10))
        self.title = ui.label(box, '正在检查本机', size=17, color=ui.BLUE, bold=True)
        self.title.pack(fill='x')
        self.info = ui.flow(box, '', size=14, color=ui.DIM)
        self.info.pack(fill='x', pady=(p(6), p(10)))
        self.line = ui.flow(box, '', size=13, color=ui.BLUE)
        self.line.pack(fill='x')
        self.axes = tk.Frame(box, bg=ui.PANEL)
        self.device = tk.StringVar(w)
        self.axis = tk.StringVar(w)
        self.direction = tk.StringVar(w)
        self.remote = tk.BooleanVar(w, True)
        self.senses = {'最小值 → 最大值（中位零）':'full+', '最大值 → 最小值（中位零）':'full-',
                       '半程 · 中位 → 正向':'center+', '半程 · 中位 → 反向':'center-'}
        self.inputs = tk.Frame(self.axes, bg=ui.PANEL)
        self.boxes = []
        for i, (caption, var) in enumerate((('设备',self.device), ('油门轴',self.axis),
                                            ('零位与方向',self.direction))):
            self.inputs.columnconfigure(i, weight=(3,1,7)[i], minsize=0)
            pad = (0, p(8) if i<2 else 0)
            ui.label(self.inputs,caption,size=13,color=ui.DIM).grid(row=0,column=i,sticky='ew',padx=pad)
            combo = ttk.Combobox(self.inputs,textvariable=var,width=6,state='readonly',font=ui.font(w))
            combo.grid(row=1,column=i,sticky='ew',padx=pad,pady=(p(4),p(9)))
            self.boxes.append(combo)
        self.boxes[0].bind('<<ComboboxSelected>>',self.select_device)
        self.boxes[2].configure(values=tuple(self.senses))
        self.boxes[2].bind('<<ComboboxSelected>>',self.sense_hint)
        self.hint = ui.flow(self.inputs,'',size=13,color=ui.BLUE)
        self.hint.grid(row=2,column=0,columnspan=3,sticky='ew',pady=(0,p(7)))
        ui.switch(self.inputs,self.remote,text='允许已授权的手机或平板使用此配置',glass=True).grid(
            row=3,column=0,columnspan=3,sticky='w')
        self.actions = tk.Frame(self.axes,bg=ui.PANEL)
        self.actions.pack(fill='x',pady=(p(8),0))
        self.enable = ui.btn(self.actions,'本次启用',self.apply_axis,'Primary','throttle')
        self.disable = ui.btn(self.actions,'停用油门轴',lambda:self.apply_axis(True),'Secondary')
        self.toolbar = toolbar = tk.Frame(box, bg=ui.PANEL)
        toolbar.pack(fill='x', pady=(p(15), 0))
        self.main = ui.btn(toolbar, '正在检测', self.primary, 'Secondary', 'throttle')
        self.main.pack(side='left')
        self.check = ui.btn(toolbar, '重新检测', self.refresh, 'Secondary')
        self.check.pack(side='left', padx=p(8))
        self.done = ui.btn(toolbar, '关闭', self.close, 'Plain')
        self.done.pack(side='right')
        self.note = ui.flow(settings, '', color=ui.AMBER, size=13)
        self.note.pack(fill='x', pady=(p(9), p(2)))
        info=guide.panel
        ui.label(info, '首次使用 · 在游戏里绑定油门', size=16, bold=True).pack(fill='x')
        ui.rule(info).pack(fill='x',pady=(p(10),p(6)))
        steps = (
            ('01', '停稳并关闭巡航', '选独立的 vJoy 设备，推荐用 Z轴。\n保留「中位零」，点「本次启用」。'),
            ('02', '打开游戏按键绑定', '选项 → 按键绑定 → 高级控制自定义\n操控杆 / 油门杆 → 航行 - 移动'),
            ('03', '双击「节流阀 - 向前 / 向后」', '在电脑或授权平板上打开「飞行」。接管油门后轻推，识别到同一根轴就归零。注意区分「Z轴」与「Z轴旋转」。'),
            ('04', '检查方向和冲突', '解除这根轴的视角、俯仰、偏航和滚转绑定。回驾驶席轻推再归零。方向相反时，归零释放后选「最大值 → 最小值」。'),
        )
        for num, title, body in steps:
            row = tk.Frame(info, bg=ui.PANEL)
            row.pack(fill='x', pady=p(5))
            ui.label(row, num, size=15, color=ui.BLUE, bold=True).pack(
                side='left', anchor='n', padx=(0, p(13)))
            inner = tk.Frame(row, bg=ui.PANEL)
            inner.pack(side='left', fill='x', expand=True)
            ui.label(inner, title, size=14, bold=True).pack(fill='x')
            ui.flow(inner, body, color=ui.DIM, size=13).pack(fill='x', pady=(p(2), 0))
        ui.rule(info).pack(fill='x', pady=p(9))
        ui.flow(info, '每25%一挡，慢推吸附，快推跨挡。\n航速看表盘。归零不会关闭巡航。',
                size=13, color=ui.DIM).pack(fill='x')
        hub_public.present(w, 958, 680)
        self.refresh()

    def sense_hint(self, event=None):
        full = self.senses.get(self.direction.get(),'full+').startswith('full')
        self.hint.configure(text='上推前进 · 中间 0% · 下拉后退' if full else '仅使用半程 · 杆底 0% 对应设备中位')

    def select_device(self, event=None):
        axes = self.devices.get(self.device.get(), ())
        self.boxes[1].configure(values=axes)
        key = self.config.get('name') if self.device.get() == self.selected else None
        self.axis.set(key if key in axes else 'Z' if 'Z' in axes else axes[0] if axes else '')

    def show_axes(self, info):
        self.axes.pack_forget()
        for w in (self.inputs, self.enable, self.disable):
            w.pack_forget()
        devices, self.config, self.occupancy = info or ((),{},'')
        self.devices = {'vJoy %d'%i:axes for i,axes in devices}
        if not (self.devices or self.config):
            return
        self.axes.pack(fill='x', before=self.toolbar, pady=(self.p(12),0))
        if self.devices:
            self.inputs.pack(fill='x', before=self.actions)
            self.selected = 'vJoy %s'%self.config.get('device','')
            self.boxes[0].configure(values=tuple(self.devices))
            self.device.set(self.selected if self.selected in self.devices else next(iter(self.devices)))
            self.select_device()
            self.direction.set(next(k for k,v in self.senses.items() if v==self.config.get('sense','full+')))
            self.sense_hint()
            self.remote.set(self.config.get('remote',True))
            self.enable.configure(text='  应用设置' if self.config else '  本次启用')
            self.enable.pack(side='left',padx=(0,self.p(8)))
        if self.config:
            self.disable.pack(side='left')
            self.line.configure(text='vJoy %d · %s 轴 · %s'%(self.config['device'],self.config['name'],
                '已接管' if self.occupancy else '已启用，等待接管'))

    def apply_axis(self, disable=False):
        if self.pending or self.gate.busy:
            return
        if disable and self.occupancy and not messagebox.askokcancel('停用油门轴',
                '另一台屏幕正在使用油门，确定归零并释放吗？',default='cancel',parent=self.w):
            return
        from cockpit import for_display
        headers = {'X-Config-ID':self.config.get('id',''),'X-Stop-Owner':self.occupancy}
        if not disable:
            if self.axis.get() not in self.devices.get(self.device.get(),()):return
            headers['X-Axis-Config'] = ','.join((self.device.get().split()[1],self.axis.get(),
                                       self.senses[self.direction.get()],str(int(self.remote.get()))))
        try:
            cockpit = for_display(self.owner._display())
            with cockpit.lock:
                result = cockpit.axis.setup('disable' if disable else 'configure',headers,True,lambda:True)
        except (OSError, RuntimeError, ValueError):
            self.note.configure(text='未能打开飞行操控，请重新检测。')
            return
        self.refresh()
        self.receipt = result['feedback']

    def open_panel(self):
        if self.gate.busy:
            return
        self.close()
        self.owner.open_mfd(flight=True)

    def primary(self):
        if self.pending or self.gate.busy:
            return
        if self.mode == 'install' and self.ok and self.result and self.result.installable:
            self.confirm()
        elif self.mode == 'controllers':
            try:
                driver.controllers()
            except OSError:
                self.note.configure(text='请在 Windows 中搜索「设置 USB 游戏控制器」。')
        elif self.mode == 'mfd':
            self.close()
            self.owner.open_mfd()
        else:
            self.refresh()

    def close(self, event=None):
        if self.gate.busy:
            self.note.configure(text='请先在系统安装窗口中完成或取消安装。')
            return
        if self.job:
            self.w.after_cancel(self.job)
            self.job = None
        self.w.destroy()

    def confirm(self):
        if self.pending or self.gate.busy or self.gate.confirming:
            return
        self.gate.confirming = True
        try:
            accepted = messagebox.askokcancel(
                '启用模拟油门',
                '要在这台电脑安装 vJoy 2.2.2.0 吗？\n\n'
                '将打开内置的 Brunner Elektronik AG 安装程序，Windows 可能要求管理员确认。'
                '建议先退出游戏，保留默认安装位置。如需重启，请自行安排。\n\n'
                '星桥不会自动接管油门或修改游戏按键。如遇禁用系统防护的要求，请取消安装。',
                default='cancel', parent=self.w)
        finally:
            self.gate.confirming = False
        if not accepted:
            self.note.configure(text='已取消，未启动安装程序。')
            return
        if not self.gate.begin(self.owner.mfd_host):
            self.note.configure(text='请先停用油门轴，或完成正在进行的安装。')
            return
        self.refresh(True)

    def refresh(self, installing=False):
        if self.pending or (self.gate.busy and not installing):
            return
        self.pending = True
        self.axes.pack_forget()
        self.receipt = ''
        if installing:
            self.fly.state(['disabled'])
        for b in (self.main, self.check):
            b.state(['disabled'])
        self.title.configure(text='正在安装 vJoy' if installing else '正在检测本机', fg=ui.BLUE)
        self.info.configure(text='请在 Windows 安装窗口确认，完成后会重新检测。' if installing
                            else '核对本机驱动、设备和星桥内置安装包。')
        self.note.configure(text='本次操作不会自动重启电脑。' if installing else '')
        self.line.configure(text='')
        self.main.configure(text='  安装中' if installing else '  检测中')
        hwnd = self.w.winfo_id()
        host = self.owner.mfd_host

        def work():
            msg = detail = ''
            choices = None
            valid = False
            result = driver.UNKNOWN
            try:
                if installing:
                    ole = C.WinDLL('ole32', winmode=0x800)
                    if ole.CoInitializeEx(None, 2) not in (0, 1):
                        raise OSError()
                    try:
                        msg = driver.install(hwnd)
                    finally:
                        ole.CoUninitialize()
                result = driver.detect()
                if result.installable:
                    valid, detail = driver.verify_package()
                elif result.path and msg != driver.REBOOT.info:
                    choices, detail = inspect_devices(host, result)
            except Exception:
                msg = '本次操作未确认完成，请核对系统提示后重新检测。'
            self.queue.put((result, valid, detail, msg, choices))

        try:
            threading.Thread(target=work, name='XQ flight setup', daemon=True).start()
        except RuntimeError:
            self.queue.put((driver.UNKNOWN, False, '', '未能启动检测，请稍后再试。', None))
        self.job = self.w.after(75, self.receive)

    def receive(self):
        self.job = None
        try:
            result, valid, detail, msg, hint = self.queue.get_nowait()
        except Empty:
            self.job = self.w.after(150, self.receive)
            return
        self.pending = False
        choices = hint[0] if hint else ()
        self.gate.hint = (choices[0][0], 'Z' if 'Z' in choices[0][1] else choices[0][1][0]) if choices else None
        result = self.result = self.gate.record(result, msg)
        self.fly.state(['!disabled'])
        self.ok = valid
        if self.gate.restart:
            detail = msg = ''
        self.title.configure(text=result.title, fg=ui.MINT if result.path else ui.AMBER)
        self.info.configure(text=result.info)
        self.line.configure(text=detail or '飞行仪表和电源开关可独立使用。',
                            fg=ui.RED if result.installable and not valid else ui.BLUE)
        self.check.state(['!disabled'])
        self.main.state(['!disabled'])
        if result.installable and valid:
            self.mode, label = 'install', '安装 vJoy'
            help_text = '本机离线安装  ·  Brunner Elektronik AG  ·  5.06 MiB  ·  需要管理员确认'
        elif result.path:
            self.mode, label = 'controllers', '打开游戏控制器'
            help_text = '平板可在「飞行 → 轴设置」直接启用，电脑无需打开仪表。'
        else:
            self.mode, label = 'mfd', '打开舰载仪表'
            help_text = '你也可以在「演示模式」中先体验飞行操控。'
        self.main.configure(text='  ' + label)
        self.show_axes(hint if result.path else None)
        self.note.configure(text=self.receipt or msg or help_text)
