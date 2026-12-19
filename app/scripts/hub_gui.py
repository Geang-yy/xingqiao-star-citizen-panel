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

STATUS_CN = {
    'CONNECTED': '已连接', 'CONNECTING': '连接中', 'NO_GAME': '未连接',
    'NEED_PASS': '请填写连接代码', 'BAD_PASS': '请更换连接代码', 'COOLDOWN': '限流中',
    'ERROR': '出错',
}
MODE_CN = {'scenes': '多场景', 'common': '单页常用'}
MODE_BACK = {v: k for k, v in MODE_CN.items()}


class HubApp:
    def __init__(self, root, center):
        self.root = root
        self.center = center
        self.cards = {}
        self._sig = None
        self._closed = False
        root.title('星桥 · 多屏中文控制中心    |    适用于《星际公民》 · 非官方工具')
        self.previews={}
        root.geometry(f"{min(980,root.winfo_screenwidth()-40)}x{min(785,root.winfo_screenheight()-96)}")
        root.minsize(min(810,root.winfo_screenwidth()-40),370)
        root.option_add('*TCombobox*Listbox.font', ('Microsoft YaHei UI',10))
        root.option_add('*TCombobox*Listbox.background','#f0f7ff')
        root.option_add('*TCombobox*Listbox.foreground','#0a2238')
        root.configure(bg='#0b1622')
        style = ttk.Style(root)
        try:
            style.theme_use('clam')
        except Exception:
            pass
        style.configure('TFrame', background='#0b1622')
        style.configure('TLabel', background='#0b1622', foreground='#e8f3ff', font=('Microsoft YaHei UI', 10))
        style.configure('TLabelframe', background='#0b1622', foreground='#8fd8ff')
        style.configure('TLabelframe.Label', background='#0b1622', foreground='#8fd8ff', font=('Microsoft YaHei UI', 10, 'bold'))
        style.configure('TButton', font=('Microsoft YaHei UI', 10))
        style.configure('TCheckbutton', background='#102235', foreground='#e8f3ff', font=('Microsoft YaHei UI', 9))
        style.map('TCheckbutton', background=[('active', '#102235')])
        style.configure('TEntry', fieldbackground='#102235', foreground='#f4faff')
        style.configure('TCombobox', fieldbackground='#102235', foreground='#f4faff')
        style.map('TCombobox',fieldbackground=[('readonly','#18334c'),('disabled','#162535')],foreground=[('disabled','#93a5b8'),('readonly','#f7fafc')],selectbackground=[('readonly','#18334c')],selectforeground=[('readonly','#f7fafc')])
        style.configure('TButton',background='#203951',foreground='#edf6ff',borderwidth=0,padding=(13,7))
        style.map('TButton',background=[('active','#306080')])
        style.configure('Preview.TButton',background='#67e5cd',foreground='#062437',font=('Microsoft YaHei UI',10,'bold'))
        style.map('Preview.TButton',background=[('active','#a4f2e2')])
        style.configure('TLabelframe',bordercolor='#29465e',relief='solid')
        style.configure('TEntry',insertcolor='#ebf8ff',bordercolor='#395770',padding=5)
        style.configure('TCombobox',bordercolor='#395770',padding=5,arrowcolor='#6dd8f4')
        top = ttk.Frame(root)
        top.pack(fill='x', padx=12, pady=(10, 4))
        self.status_var = tk.StringVar(value='正在启动…')
        self.unsup_var = tk.StringVar(value='')
        ttk.Label(top, textvariable=self.status_var, font=('Microsoft YaHei UI', 12, 'bold')).pack(side='left')
        ttk.Button(top, text='连接代码',style='Preview.TButton',command=lambda:CodeDialog(self.root,self.center.telemetry)).pack(side='right')
        ttk.Button(top, text='刷新设备', command=self._refresh).pack(side='right',padx=(6,6))
        ttk.Button(top, text='退出', command=self.on_close).pack(side='right', padx=(0, 6))
        ttk.Label(root, textvariable=self.unsup_var, foreground='#ffbf4a',
                  background='#0b1622', font=('Microsoft YaHei UI', 9)).pack(fill='x', padx=14)
        ttk.Label(root, text='每台设备可单独设置。更改自动保存。勾选「跟随场景」后，只有这一台会随游戏状态切换页面。',
                  background='#0b1622', foreground='#90a7bd', font=('Microsoft YaHei UI', 9)).pack(fill='x', padx=14, pady=(2, 4))
        wrap = ttk.Frame(root)
        wrap.pack(fill='both', expand=True, padx=12, pady=(0, 10))
        self.canvas = tk.Canvas(wrap, bg='#0b1622', highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.inner = ttk.Frame(self.canvas)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor='nw')
        self.inner.bind('<Configure>', self._on_inner_configure)
        self.canvas.bind('<Configure>', self._on_canvas_configure)
        self.canvas.bind_all('<MouseWheel>', self._on_mousewheel)
        self.poll()

    def _on_inner_configure(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox('all'))

    def _on_canvas_configure(self, event):
        self.canvas.itemconfigure(self._win, width=event.width)

    def _on_mousewheel(self, event):
        try:
            self.canvas.yview_scroll(int(-event.delta / 120), 'units')
        except Exception:
            pass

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
            age_s = max(0.0, time.monotonic() - t['last_frame'])
            age = f'   更新于 {age_s:.1f} 秒前'
            if not t['fresh']:
                shown = '数据过期'
        online = sum(1 for d in snap['devices'] if d.get('online'))
        self.status_var.set(f'游戏 · {shown}{age}     面板 {online}/{len(snap["devices"])}')
        if snap.get('unsupported'):
            self.unsup_var.set('已忽略的不支持设备：' + '、'.join(sorted(set(snap['unsupported']))))
        else:
            self.unsup_var.set('')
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
            ttk.Label(self.inner, text='未发现受支持的妙联宝设备。插上设备后点“刷新设备”；不支持型号不会打开、不会发按键。',
                      background='#0b1622', foreground='#ffbf4a',
                      font=('Microsoft YaHei UI', 11)).pack(padx=16, pady=24)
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
        self._closed = True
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
    args = ap.parse_args(argv)
    pids = existing_bridge_pids()
    if pids and PORTABLE:
        r=tk.Tk();r.withdraw()
        messagebox.showinfo('多屏控制中心','请先关闭旧的单设备面板，再启动多屏控制中心。',parent=r)
        r.destroy()
        return 0
    mutex = acquire()
    if mutex is None:
        msg = '星际公民面板/多屏控制中心已经在运行，不会重复启动。'
        print(msg, flush=True)
        try:
            r = tk.Tk(); r.withdraw()
            messagebox.showinfo('星际公民多屏中文控制中心', msg)
            r.destroy()
        except Exception:
            pass
        return 0
    center = None
    try:
        root = tk.Tk()
        center = ControlCenter()
        center.start()
        app = HubApp(root, center)
        root.protocol('WM_DELETE_WINDOW', app.on_close)
        root.mainloop()
    except KeyboardInterrupt:
        pass
    finally:
        if center is not None:
            try:
                center.stop()
            except Exception:
                pass
        release(mutex)
    return 0


if __name__ == '__main__':
    sys.exit(main())
