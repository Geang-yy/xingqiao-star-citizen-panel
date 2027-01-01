"""Native, on-demand pairing for the same LAN service used by the desktop MFD."""
from queue import Empty, SimpleQueue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

import hub_public
import hub_style as ui

MINT = ui.MINT


def qr_image(lines, target):
    """Keep the four-module quiet zone and an exact integer pixel grid."""
    n = len(lines)
    image = Image.new('RGB', (n + 8, n + 8), 'white')
    for y, row in enumerate(lines):
        for x, bit in enumerate(row):
            if bit == '1':
                image.putpixel((x + 4, y + 4), (4, 17, 31))
    edge = max(1, target // (n + 8)) * (n + 8)
    return image.resize((edge, edge), Image.Resampling.NEAREST)


class MobileDialog:
    def __init__(self, parent, share):
        self.share = share
        self.result = SimpleQueue()
        self.pending = None
        self.timer = None
        self.active = None
        self.layout = None
        self.options = []
        self.network_note = ''
        self.device_key = None
        self.code_key = None
        self.disposed = threading.Event()
        self.w = w = hub_public.panel(parent, '手机 / 平板', 'mobile')
        p = self.p = lambda n: ui.px(w, n)
        body = w.body
        top = tk.Frame(body, bg=ui.BG)
        top.pack(fill='x')
        self.title = ui.label(top, '连接手机或平板', bold=True, size=22)
        self.title.pack(side='left')
        self.badge = ui.label(top, '共享未开启', color=ui.DIM, size=14, bold=True)
        self.badge.pack(side='right')
        self.intro = ui.flow(body, '电脑和移动设备连接同一个可信局域网。无需打开电脑仪表。', color=ui.DIM)
        self.intro.pack(fill='x', pady=(p(7), p(15)))

        self.setup = ui.card(body, 17)
        setup = self.setup.panel
        self.net_title=ui.label(setup, '选择电脑网络', bold=True, size=16)
        self.net_title.pack(fill='x')
        form = tk.Frame(setup, bg=ui.PANEL)
        form.pack(fill='x', pady=(p(11), p(8)))
        self.manual = False
        self.typed_ip = tk.StringVar(w, '')
        self.manual_toggle = ui.btn(form, '手填 IP', self.switch_manual)
        self.manual_toggle.pack(side='right', padx=(p(7),0))
        self.input = ttk.Entry(form, font=ui.font(w), textvariable=self.typed_ip)
        self.input.bind('<Return>', lambda e:self.open_selected())
        self.typed_ip.trace_add('write', self.ip_edited)
        self.refresh = ui.btn(form, '刷新', lambda: self.request('info'))
        self.refresh.pack(side='right', padx=(p(9), 0))
        self.combo = ttk.Combobox(form, state='readonly', font=ui.font(w))
        self.combo.pack(side='left', fill='x', expand=True, ipady=p(2))
        self.combo.bind('<<ComboboxSelected>>', self.selected)
        self.caution = ui.flow(setup, color=ui.DIM, size=13)
        self.caution.pack(fill='x')
        self.setup.pack(fill='x')

        self.live = tk.Frame(body, bg=ui.BG)
        self.invite = ui.card(self.live, 14)
        card = self.invite.panel
        self.qr = ui.label(card)
        self.qr.pack(side='left', padx=(0, p(19)))
        info = tk.Frame(card, bg=ui.PANEL)
        info.pack(side='left', fill='both', expand=True)
        self.how = ui.label(info, size=16, bold=True)
        self.how.pack(fill='x', pady=(p(6), p(5)))
        self.address = ui.label(info, size=14, color=ui.BLUE)
        self.address.pack(fill='x')
        self.code_label = ui.label(info, '六位配对码', color=ui.DIM, size=13)
        self.code_label.pack(fill='x', pady=(p(10), 0))
        self.digits = ui.label(info, color=ui.AMBER, bold=True, size=29)
        self.digits.pack(fill='x')
        self.expiry = ui.flow(info, color=ui.DIM, size=13)
        self.expiry.pack(fill='x', pady=(p(3), 0))
        self.toolbar = tk.Frame(self.live, bg=ui.BG)
        self.toolbar.pack(fill='x', pady=(p(8), p(4)))
        self.summary = ui.label(self.toolbar, bold=True, size=16)
        self.summary.pack(side='left')
        self.renew = ui.btn(self.toolbar, '生成配对码', lambda: self.request('new'), 'Secondary')
        self.renew.pack(side='right')
        self.devices = tk.Frame(self.live, bg=ui.BG)
        self.devices.pack(fill='x')
        self.actions = []
        self.note = ui.flow(body, color=ui.AMBER, size=13)
        self.note.pack(fill='x', pady=(p(8), p(6)))
        bar = tk.Frame(body, bg=ui.BG)
        bar.pack(fill='x')
        self.close_button = ui.btn(bar, '返回', self.dismiss)
        self.close_button.pack(side='right')
        self.enable = ui.btn(bar, '开启局域网共享', self.open_selected, 'Primary')
        self.enable.pack(side='right', padx=(0, p(9)))
        self.stop = ui.btn(bar, '关闭共享', lambda: self.request('stop'), 'Danger')
        self.secret = ui.flow(body, '配对后默认只读，可查看位置和任务。HTTP 未加密，请勿开放公网端口。', color=ui.MUTED, size=13)
        self.secret.pack(fill='x', pady=(p(11), 0))

        w.protocol('WM_DELETE_WINDOW', self.dismiss)
        w.bind('<Escape>', self.dismiss)
        w.bind('<Destroy>', self.destroyed, add='+')
        # Reopening or visiting from the other entry never rotates a valid invitation.
        self.request('status' if share.listener else 'info')
        hub_public.present(w, 660, 520 if share.listener else 410)

    def destroyed(self, event):
        if event.widget is self.w:
            self.disposed.set()
            if self.timer is not None:
                self.w.after_cancel(self.timer)
                self.timer = None
            self.qr.photo = None
            self.code_key = None

    def dismiss(self, event=None):
        self.disposed.set()
        self.w.destroy()
        return 'break'

    def ip_edited(self, *_):
        if self.manual and not self.pending:
            self.note.configure(text='')

    def switch_manual(self):
        if self.pending or self.active:
            return
        self.manual = not self.manual
        self.note.configure(text='')
        self.manual_toggle.configure(text='选网卡' if self.manual else '手填 IP')
        self.net_title.configure(text='填写电脑的局域网 IPv4 地址' if self.manual else '选择电脑网络')
        self.combo.pack_forget()
        self.input.pack_forget()
        control = self.input if self.manual else self.combo
        control.pack(side='left', fill='x', expand=True, ipady=self.p(2))
        if self.manual:
            self.input.focus_set()
            self.input.selection_range(0, 'end')
        self.selected()
        self.controls()

    def selected(self, event=None):
        if self.manual:
            self.caution.configure(text='请输入 Windows 网络属性中这台电脑的 IPv4 地址，不带端口。',fg=ui.DIM)
            return
        idx = self.combo.current()
        if idx < 0:
            text = self.network_note or '未找到可用的局域网 IPv4 地址。请连接 Wi-Fi 或网线后刷新。'
        elif self.options[idx]['public']:
            text = self.options[idx]['caution'] + '请勿在公共 Wi-Fi 上开启共享。'
        else:
            text = '开启后用手机相机扫码，或在浏览器打开显示的地址，输入配对码。'
        self.caution.configure(text=text, fg=ui.AMBER if idx < 0 or self.options[idx]['public'] else ui.DIM)

    def open_selected(self):
        if self.pending or self.active: return
        if self.manual:
            import ipaddress
            value = self.typed_ip.get().strip()
            try: ipaddress.IPv4Address(value)
            except ValueError:
                self.note.configure(text='请填写电脑的 IPv4 地址，不含端口或网址。')
                return
            if messagebox.askyesno('确认电脑地址', f'只在 {value} 开启共享。请确认这是电脑当前连接的可信内网地址。共享内容未加密，是否继续？',
                                   parent=self.w, default='no'):
                self.request('manual', value)
            return
        i = self.combo.current()
        if self.pending or not 0 <= i < len(self.options): return
        opt = self.options[i]
        if opt['public'] and not messagebox.askyesno(
                '确认网络', opt['caution'] + '共享内容未加密，确认信任并开启共享？',
                parent=self.w, default='no'):
            return
        self.request('open', opt['ip'])

    def device_action(self, op, device):
        if self.pending: return
        if op == 'grant' and not messagebox.askyesno(
                '允许设备操作', f"已核对 {device['ip']} 是你的设备？授权后它可以发送游戏操作，包括应急按键。",
                parent=self.w, default='no'):
            return
        self.request(op, device['id'])

    def controls(self):
        busy = bool(self.pending)
        for button in (self.refresh, self.manual_toggle, self.stop, *self.actions):
            button.configure(state='disabled' if busy else 'normal')
        self.combo.configure(state='disabled' if busy else 'readonly')
        self.input.configure(state='disabled' if busy else 'normal')
        self.refresh.configure(state='disabled' if busy or self.manual else 'normal')
        self.enable.configure(state='disabled' if busy or (not self.manual and self.combo.current()<0) else 'normal')
        self.renew.configure(state='disabled' if busy or len(self.actions) >= 12 else 'normal')

    def schedule(self, fn, delay):
        if self.timer is not None:
            self.w.after_cancel(self.timer)
        self.timer = self.w.after(delay, fn)

    def request(self, op, arg=''):
        if self.pending or self.disposed.is_set(): return
        self.pending = op
        if op != 'status':
            self.note.configure(text={'info':'正在读取网卡…', 'open':'正在核对网卡并开启共享…',
                                      'manual':'正在核对本机地址…', 'stop':'正在关闭共享…'}.get(op, '正在更新…'))
            self.controls()
        # Network discovery starts PowerShell. Never block Tk or access Tk in a worker.
        share, result, cancel = self.share, self.result, self.disposed
        def worker():
            try:
                state = share.manage(op, arg, cancel=cancel if op in ('open','manual') else None)
                result.put((state, None))
            except Exception as exc:
                result.put((None, type(exc).__name__))
        threading.Thread(target=worker, daemon=True, name='mobile-pair').start()
        self.schedule(self.collect, 35)

    def collect(self):
        self.timer = None
        try:
            state, error = self.result.get_nowait()
        except Empty:
            self.schedule(self.collect, 60)
            return
        op, self.pending = self.pending, None
        if error:
            message = {'info':'读取网卡失败，请确认网络连接后刷新。',
                       'manual':'W3-09 · 地址已核对，请检查 TCP 29640 是否可用。',
                       'open':'无法开启。请刷新网卡，检查 TCP 29640 端口是否已被占用。'}.get(
                        op, '设备或共享状态已变化，请检查后重试。')
            if error == 'LocalAddressError':
                message = 'W3-08 · 这个地址无法在本机使用。请核对电脑当前的内网 IPv4。'
            if error == 'NetworkChanged':
                message = '网络已变化。请刷新后重新选择网卡。'
            self.note.configure(text=message)
            if op=='info' or error == 'NetworkChanged':
                self.options = []
                self.combo.configure(values=[])
                self.combo.set('')
                self.caution.configure(text='请确认电脑已连接到和手机相同的局域网。', fg=ui.AMBER)
        else:
            if op != 'status': self.note.configure(text='')
            self.render(state, op)
        self.controls()
        self.schedule(self.tick, 650 if self.active else 1300)

    def tick(self):
        self.timer = None
        if self.pending: return
        if self.active or self.share.listener:
            state = self.share.poll_local()
            if state is not None:
                self.render(state, 'status')
                self.controls()
        self.schedule(self.tick, 600 if self.active else 1200)

    def clear_invite(self):
        self.code_key = None
        self.qr.configure(image='')
        self.qr.photo = None
        for label in (self.address, self.digits, self.expiry):
            label.configure(text='')
        self.invite.pack_forget()

    def render(self, state, op):
        active = state['active']
        devices = state['devices']
        changed = active != self.active
        if changed:
            self.active = active
            self.w.area.canvas.yview_moveto(0)
            if active:
                if self.manual:
                    self.manual = False
                    self.input.pack_forget()
                    self.typed_ip.set('')
                    self.combo.pack(side='left', fill='x', expand=True, ipady=self.p(2))
                    self.manual_toggle.configure(text='手填 IP')
                    self.net_title.configure(text='选择电脑网络')
                self.setup.pack_forget()
                self.enable.pack_forget()
                self.live.pack(before=self.note, fill='x')
                self.stop.pack(side='right', padx=(0, self.p(9)))
                self.badge.configure(text='●  共享中', fg=MINT)
                self.secret.configure(text='返回后共享继续。10 分钟没有活跃设备将自动关闭。')
                self.note.configure(text='')
            else:
                self.live.pack_forget()
                self.stop.pack_forget()
                self.setup.pack(before=self.note, fill='x')
                self.enable.pack(side='right', padx=(0, self.p(9)))
                self.title.configure(text='连接手机或平板')
                self.intro.configure(text='电脑和移动设备连接同一个可信局域网。无需打开电脑仪表。')
                self.badge.configure(text='共享未开启', fg=ui.DIM)
                self.secret.configure(text='配对后默认只读，可查看位置和任务。HTTP 未加密，请勿开放公网端口。')
                self.clear_invite()
                self.show_devices([])
                if op == 'status': self.note.configure(text='共享已关闭。')
                if self.layout is not None:
                    ui.place(self.w, self.w.master, 660, 410, minimum=(510, 350))
                self.layout = None
        if not active:
            old = self.combo.current()
            ip = self.options[old]['ip'] if 0 <= old < len(self.options) else None
            self.network_note = state.get('networkNote', '')
            self.options = sorted(state['options'], key=lambda opt: opt['public'])
            self.combo.configure(values=[o['label'] for o in self.options])
            if self.options:
                self.combo.current(next((i for i,o in enumerate(self.options) if o['ip']==ip),0))
            else:
                self.combo.set('')
            self.selected()
            return
        pin = state['pin']
        self.title.configure(text='请用手机或平板扫码' if pin and state['qr'] else
                             '输入配对码连接' if pin else '管理已配对的设备' if devices else '配对码已失效')
        self.intro.configure(text='一次只能配对一台设备。请勿分享二维码或输入游戏连接代码。' if pin else
                             '新设备默认为只读。请核对设备地址，再允许操作。' if devices else
                             '配对码已使用或过期。生成新码即可再连接。')
        if pin:
            stamp = (pin, tuple(state['qr']))
            if stamp != self.code_key:
                self.code_key = stamp
                self.invite.pack(before=self.toolbar, fill='x')
                if state['qr']:
                    photo = ImageTk.PhotoImage(qr_image(state['qr'],self.p(190)), master=self.w)
                    self.qr.configure(image=photo)
                    self.qr.photo = photo
                else:
                    self.qr.configure(image='')
                    self.qr.photo = None
                self.how.configure(text='也可在浏览器打开' if state['qr'] else '在浏览器打开')
                self.address.configure(text=state['address'])
                self.digits.configure(text=pin[:3]+'  '+pin[3:])
            self.expiry.configure(text=f"剩余 {state['seconds']} 秒  ·  单次有效")
        elif self.code_key is not None:
            self.clear_invite()
        self.renew.configure(text='已满 6 台' if len(devices)>=6 else
                             '换一个配对码' if pin else '再配一台' if devices else '生成配对码')
        self.show_devices(devices)
        # Grow for the QR or a long device list, never on a countdown tick.
        layout = (bool(pin), len(devices))
        if layout != self.layout:
            self.layout = layout
            height = (544 if pin else 338) + 50*len(devices)
            ui.place(self.w, self.w.master, 660, max(364, height), minimum=(510, 350))

    def show_devices(self, clients):
        key = tuple((c['id'], c['ip'], c['online'], c['control']) for c in clients)
        if self.device_key == key: return
        self.device_key = key
        self.summary.configure(text=f'已配对  {len(key)} / 6')
        for child in self.devices.winfo_children(): child.destroy()
        self.actions = []
        for device in clients:
            row = tk.Frame(self.devices, bg=ui.PANEL,padx=self.p(6))
            row.pack(fill='x', pady=self.p(3))
            for title, op in [('断开', 'drop'), ('撤销操作','revoke') if device['control'] else ('允许操作','grant')]:
                button = ui.btn(row, title, lambda c=device,k=op:self.device_action(k,c),
                                'Danger' if op=='drop' else 'Normal')
                button.pack(side='right', padx=(self.p(6), 0))
                self.actions.append(button)
            status = '在线' if device['online'] else '未活跃'
            privilege = '可操作' if device['control'] else '只读'
            ui.label(row, f"●  {status}",color=MINT if device['online'] else ui.MUTED,
                     size=13).pack(side='left',padx=(self.p(5),self.p(10)))
            ui.label(row, device['ip'],size=14,bold=True).pack(side='left')
            ui.label(row,privilege,color=ui.AMBER if device['control'] else ui.DIM,
                     size=13).pack(side='left',padx=self.p(9))
