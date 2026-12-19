"""Windows notification area integrated with Tk's GUI thread. No extra message loop."""
import ctypes as C
from ctypes import wintypes as W
from io import BytesIO
from PIL import Image, ImageDraw
from connection_code import PORTABLE

U = C.WinDLL('user32', use_last_error=True)
S = C.WinDLL('shell32', use_last_error=True)
K = C.WinDLL('kernel32', use_last_error=True)
H, P, I, D, T = W.HANDLE, C.c_void_p, C.c_int, W.DWORD, W.LPCWSTR
RESULT = C.c_ssize_t
WP = C.c_size_t
PROC = C.WINFUNCTYPE(RESULT, H, D, WP, RESULT)
CLASS = 'XingQiao.Hub.Tray.1.' + ('Share' if PORTABLE else 'Local')
CLICK, OPEN = 0x8001, 0x8002
SHOW, QUIT, MFD = 101, 102, 103


class WindowClass(C.Structure):
    _fields_ = [('style', D), ('proc', PROC), ('cls', I), ('wnd', I),
                ('instance', H), ('icon', H), ('cursor', H), ('brush', H),
                ('menu', T), ('name', T)]


class Notify(C.Structure):
    _fields_ = [('size', D), ('hwnd', H), ('id', D), ('flags', D),
                ('callback', D), ('icon', H), ('tip', C.c_wchar*128),
                ('state', D), ('mask', D), ('info', C.c_wchar*256),
                ('version', D), ('title', C.c_wchar*64), ('infoflags', D),
                ('guid', C.c_byte*16), ('balloon', H)]


def api(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.argtypes, fn.restype = args, result
    return fn


module = api(K, 'GetModuleHandleW', H, T)
notify = api(S, 'Shell_NotifyIconW', I, D, C.POINTER(Notify))
register = api(U, 'RegisterClassW', W.WORD, C.POINTER(WindowClass))
unregister = api(U, 'UnregisterClassW', I, T, H)
create = api(U, 'CreateWindowExW', H, D, T, T, D, I, I, I, I, H, H, H, P)
destroy = api(U, 'DestroyWindow', I, H)
default = api(U, 'DefWindowProcW', RESULT, H, D, WP, RESULT)
find = api(U, 'FindWindowW', H, T, T)
post = api(U, 'PostMessageW', I, H, D, WP, RESULT)
foreground = api(U, 'SetForegroundWindow', I, H)
allow = api(U, 'AllowSetForegroundWindow', I, D)
pid_of = api(U, 'GetWindowThreadProcessId', D, H, C.POINTER(D))
register_msg = api(U, 'RegisterWindowMessageW', D, T)
new_icon = api(U, 'CreateIconFromResourceEx', H, P, D, I, D, I, I, D)
drop_icon = api(U, 'DestroyIcon', I, H)
new_menu = api(U, 'CreatePopupMenu', H)
add_item = api(U, 'AppendMenuW', I, H, D, WP, T)
drop_menu = api(U, 'DestroyMenu', I, H)
get_cursor = api(U, 'GetCursorPos', I, C.POINTER(W.POINT))
track = api(U, 'TrackPopupMenu', I, H, D, I, I, I, H, P)


def wake_existing(mfd=False):
    hwnd = find(CLASS, None)
    if not hwnd:
        return False
    pid = D()
    if pid_of(hwnd, C.byref(pid)) and pid.value:
        allow(pid.value)
    return bool(post(hwnd, OPEN, MFD if mfd else 0, 0))


def make_icon():
    im = Image.new('RGBA', (64, 64))
    pen = ImageDraw.Draw(im)
    pen.rounded_rectangle((1, 1, 62, 62), 15, '#0a2137', '#53ebcc', 4)
    pen.polygon([(32, 8), (53, 49), (32, 40), (11, 49)], fill='#68f6d3')
    pen.polygon([(32, 26), (42, 45), (32, 40), (22, 45)], fill='#0a2137')
    pen.ellipse((28, 46, 36, 54), fill='white')
    data = BytesIO()
    im.save(data, format='PNG')
    raw = data.getvalue()
    return new_icon(raw, len(raw), True, 0x30000, 32, 32, 0)


class Tray:
    def __init__(self):
        self.hwnd = self.icon = self.pending = None
        self.visible = self.registered = False
        self.instance = module(None)
        self.recreated = register_msg('TaskbarCreated')
        self.callback = PROC(self._message)
        try:
            wc = WindowClass(proc=self.callback, instance=self.instance, name=CLASS)
            self.registered = register(C.byref(wc))
            if not self.registered:
                raise C.WinError(C.get_last_error())
            self.hwnd = create(0, CLASS, '星桥', 0, 0, 0, 0, 0, None, None, self.instance, None)
            self.icon = make_icon()
            if not self.hwnd or not self.icon:
                raise OSError('无法创建托盘图标')
            self.data = Notify(C.sizeof(Notify), self.hwnd, 1, 7, CLICK, self.icon,
                               '星桥 · 双击打开控制中心，右键退出')
            self.install()
        except Exception:
            self.close()
            raise

    def install(self):
        self.visible = bool(notify(0, C.byref(self.data)) or notify(1, C.byref(self.data)))
        return self.visible

    def update(self, text):
        if text != self.data.tip and self.visible:
            self.data.tip = text[:120]
            self.visible = bool(notify(1, C.byref(self.data)))

    def _message(self, hwnd, msg, wp, lp):
        # Defer all Tk calls (including stop) until after the Win32 callback returns.
        if msg == OPEN or (msg == CLICK and lp in (0x203, 0x401)):
            self.pending = MFD if msg==OPEN and wp==MFD else SHOW
            return 0
        if msg == CLICK and lp == 0x205:
            menu = new_menu()
            if menu:
                try:
                    add_item(menu, 0, SHOW, '打开控制中心')
                    add_item(menu, 0, MFD, '打开舰载仪表 MFD')
                    add_item(menu, 0x800, 0, None)
                    add_item(menu, 0, QUIT, '彻底退出星桥')
                    point = W.POINT()
                    get_cursor(C.byref(point))
                    foreground(hwnd)
                    picked = track(menu, 0x102, point.x, point.y, 0, hwnd, None)
                    post(hwnd, 0, 0, 0)
                    if picked in (SHOW, QUIT, MFD):
                        self.pending = picked
                finally:
                    drop_menu(menu)
            return 0
        if self.recreated and msg == self.recreated:
            self.visible = False  # Explorer restarted. The next poll re-registers the icon.
            return 0
        if msg == 0x10:  # WM_CLOSE on the hidden window
            self.pending = QUIT
            return 0
        return default(hwnd, msg, wp, lp)

    def close(self):
        if self.hwnd:
            if hasattr(self, 'data'):
                notify(2, C.byref(self.data))
            destroy(self.hwnd)
            self.hwnd = None
        if self.registered:
            unregister(CLASS, self.instance)
            self.registered = False
        if self.icon:
            drop_icon(self.icon)
            self.icon = None
        self.visible = False
