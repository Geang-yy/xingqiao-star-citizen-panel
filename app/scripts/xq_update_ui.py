"""Inline update status. Only the user can approve an exit and installation."""
from collections import deque
import queue
import threading
import tkinter as tk
from tkinter import messagebox
import webbrowser

import hub_style as ui
from xq_updates import Updater, UpdateError


class UpdatePanel:
    def __init__(self, parent, check, on_exit, base, user_dir, releases, version):
        self.root = parent.winfo_toplevel()
        self.check, self.on_exit = check, on_exit
        self.updater = Updater(base, user_dir)
        self.releases = releases
        self.version, self.base = version, base
        self.target = ''
        self.busy = self.automatic = self.postponed = False
        self.cancel = None
        self._poll = None
        self.panel = panel = tk.Frame(parent, bg=ui.BG)
        panel.pack(side='top', fill='x')
        panel.bind('<Destroy>', self._closed)
        # A permanent child lets Tk shrink the panel when the last message is hidden.
        ui.rule(panel).pack(fill='x', pady=(0, ui.px(panel, 8)))
        try:
            notice = self.updater.notice()
        except Exception:
            notice = '未能读取上次更新结果。'
        if notice:
            ui.flow(panel, notice, size=13, color=ui.AMBER).pack(fill='x', pady=(0, 4))
        self.tip = ui.flow(panel, size=13, color=ui.DIM)
        self.row = row = tk.Frame(panel, bg=ui.BG)
        buttons = tk.Frame(row, bg=ui.BG)
        buttons.pack(side='right')
        self.status = ui.flow(row, size=14, color=ui.BLUE)
        self.status.pack(side='left', fill='x', expand=True, padx=(0, ui.px(row, 8)))
        self.action = ui.btn(buttons, '', lambda: self._primary(), 'Secondary')
        self.extra = ui.btn(buttons, '', lambda: self._secondary(), 'Plain')
        self.full = ui.btn(buttons, '完整包下载页', self._open_releases, 'Plain', 'external')
        self.track = tk.Frame(panel, bg=ui.EDGE, height=ui.px(panel, 5))
        self.fill = tk.Frame(self.track, bg=ui.BLUE)
        self.ready = self._ready()
        self._idle()

    def _ready(self):
        try:
            tag = self.updater.ready()
            return tag if tag and self.version(tag) > self.version(self.base) else ''
        except Exception:
            return ''

    def hint(self, text):
        self.tip.configure(text=text)
        if text:
            self.tip.pack(fill='x', pady=(0, 4))
        else:
            self.tip.pack_forget()

    def _open_releases(self):
        try:
            if webbrowser.open(self.releases):
                return
        except Exception:
            pass
        self.hint('无法打开浏览器，请前往 GitHub 项目的 Releases 页面下载完整包。')

    def checking(self, pending):
        for button in (self.action, self.extra):
            button.configure(state='disabled' if pending else 'normal')

    def _draw(self, text, primary=None, secondary=None, color=ui.BLUE):
        if not text:
            self.row.pack_forget()
            return
        self.row.pack(fill='x', pady=(0, ui.px(self.panel, 6)))
        self.status.configure(text=text, fg=color)
        for button in (self.action, self.extra, self.full):
            button.pack_forget()
        if primary:
            title, self._primary = primary
            self.action.configure(text=title, state='normal')
            self.action.pack(side='left')
        if secondary:
            title, self._secondary = secondary
            self.extra.configure(text=title)
            self.extra.pack(side='left')
        if not self.busy:
            self.full.pack(side='left')

    def result(self, tag, manual, failed=False):
        self.target = tag
        if failed:
            self._idle('暂时无法检查更新，请稍后重试。')
        elif not tag and manual:
            self._idle('暂未发现更新的正式版。')
        else:
            self._idle()

    def _idle(self, note=''):
        if self.ready:
            text = self.ready + ' 已就绪'
            extra = None if self.postponed else ('稍后', self._later)
            if self.target and self.version(self.target) > self.version(self.ready):
                # Keep the existing package until the user explicitly chooses a newer one.
                text += '，另有新版 ' + self.target
                extra = ('下载新版', self.download)
            if note:
                text += '。' + note
            self._draw(text, ('退出并更新', self._install), extra, ui.AMBER)
        elif self.target:
            text = note or ('发现新版 ' + self.target + '。下载后由你决定何时安装。')
            self._draw(text, ('重新下载' if note else '下载更新', self.download),
                       color=ui.AMBER if note else ui.BLUE)
        else:
            self._draw(note, color=ui.DIM)

    def _later(self):
        self.postponed = True
        self._idle('可在方便时安装。')

    def _install(self):
        if self.busy or not self.ready or self.check.instate(['disabled']):
            return
        tag = self.ready
        if not self.on_exit:
            self.hint('当前无法退出星桥，请从发布页下载完整包。')
            return
        # A native confirmation dialog runs a nested Tk loop. Block startup checks
        # and repeated activation while the user is deciding.
        self.busy = True
        try:
            confirmed = messagebox.askyesno(
                '星桥 · 退出并更新',
                f'现在退出星桥并安装 {tag} 吗？\n\n控制中心和舰载仪表将暂时关闭。建议结束本次游戏后再更新。',
                default=messagebox.NO, parent=self.root,
            )
        finally:
            self.busy = False
        if not confirmed:
            self._later()
            return
        try:
            self.updater.install(tag)
        except UpdateError as exc:
            error = str(exc)
        except Exception:
            error = '无法启动更新，请从发布页下载完整包。'
        else:
            self.on_exit()
            return
        self.ready = self._ready()
        self._idle(error)

    def download_auto(self):
        if self.target and not self.ready:
            self.download(automatic=True)

    def cancel_auto(self):
        if self.automatic:
            self._cancel()

    def _closed(self, event):
        if self.cancel is not None:
            self.cancel.set()
        if self._poll:
            self.panel.after_cancel(self._poll)

    def _cancel(self):
        if self.cancel is None:
            return
        self.cancel.set()
        self.action.configure(state='disabled', text='正在取消')

    def download(self, automatic=False):
        if self.busy or not self.target or self.check.instate(['disabled']):
            return
        self.busy, self.automatic = True, automatic
        self.cancel = cancel = threading.Event()
        self.check.configure(state='disabled')
        self._draw('正在准备下载 ' + self.target + '…', ('取消下载', self._cancel))
        self.fill.place_forget()
        self.track.pack(fill='x', pady=(0, ui.px(self.panel, 6)))
        # Keep only the latest sample. No Tk calls or references to widgets on the worker.
        samples = deque(maxlen=1)
        result = queue.SimpleQueue()
        updater, tag = self.updater, self.target

        def transfer():
            try:
                updater.download(tag, lambda done, total: samples.append((done, total)), cancel)
            except UpdateError as exc:
                result.put(str(exc))
            except Exception:
                result.put('下载失败，请重试或前往发布页下载完整包。')
            else:
                result.put(None)

        def poll():
            try:
                error = result.get_nowait()
            except queue.Empty:
                if samples and not cancel.is_set():
                    self._progress(*samples.popleft())
                self._poll = self.panel.after(120, poll)
                return
            self._poll = None
            self.busy = self.automatic = False
            self.cancel = None
            self.track.pack_forget()
            self.check.configure(state='normal')
            self.postponed = False
            if error is None:
                self.ready = tag
                self._idle()
            else:
                self.ready = self._ready()
                self._idle('已取消下载。' if cancel.is_set() else error)

        try:
            threading.Thread(target=transfer, name='release-download', daemon=True).start()
        except RuntimeError:
            result.put('暂时无法开始下载，请稍后重试。')
        self._poll = self.panel.after(120, poll)

    def _progress(self, done, total):
        if total <= 0:
            return
        ratio = max(0, min(1, done / total))
        self.fill.place(x=0, y=0, relwidth=ratio, relheight=1)
        unit, size = ('MiB', 1024 ** 2) if total >= 1024 ** 2 else ('KiB', 1024)
        self.status.configure(text=f'正在下载 {self.target}　{int(100 * ratio)}%　'
                                   f'{done / size:.1f} / {total / size:.1f} {unit}')
